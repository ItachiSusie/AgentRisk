"""Matched ablations. The only fitted choice uses tune folds, never the held-out reports."""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'src')]
from experiments.evidence_pairs import run as model
from experiments.evidence_pairs.run import DOM, DRV, LEV, INT, NONE, ARMS, RUN, OUT, FIXED, by_id, freeze
from experiments.intervention_lab import run as intervention
from experiments.task2b_gpt_prompt.score import evaluator_run
from common import load_jsonl, compute_metrics, validate_prediction, jaccard
from evaluate import task3_metrics
from harness.policy import decide, DEFAULT_POLICY

SOURCES=intervention.HERE/'sources.jsonl'
TASKS={'task1':LEV,'task2a':DOM,'task2b':DRV,'task3':INT}
METRICS={LEV:'task1_mae',DOM:'task2a_mean_jaccard',DRV:'task2b_mean_jaccard',INT:'task3_macro_f1'}
P='Proceed'
B='Abstain / Block'
RARE={'Seek Information','Request Human Approval'}
STRATEGIES=('anchor','extend','guard','medoid','consensus')
GROUP_FILE=ROOT/'data/raw/split_manifest.jsonl'

def check(ok,msg):
    if not ok:
        raise ValueError(msg)

def read_votes(split):
    req=json.loads((OUT/'requests.json').read_text())
    which=('tune','gate') if split=='train' else (split,)
    votes=defaultdict(dict)
    stats=Counter()
    for key,job in req['jobs'].items():
        if job['split'] not in which:
            continue
        result=json.loads((OUT/'votes'/(key+'.json')).read_text())
        check(job['sha256']==result['sha256'],'Prompt drift')
        check(not set(result['item_types'])-{'agent_message','reasoning'},'Unexpected tool')
        check([r['example_id'] for r in result['votes']]==job['targets'],'Wrong targets')
        stats['calls']+=1
        for f in ['input_tokens','output_tokens']:
            stats[f]+=result['usage'][f]
        for r in result['votes']:
            i=r['example_id']
            check(job['arm'] not in votes[i],'Duplicate review')
            validate_prediction({DOM:r[DOM]},'task2a')
            validate_prediction({DRV:r[DRV]},'task2b')
            votes[i][job['arm']]=r
            stats['quotes_found']+=int(r['quote_found'])
            stats['predictions']+=1
    check(set(votes)=={i for s in which for i in req['active'][s]},'Missing review')
    check(all(set(v)==set(ARMS) for v in votes.values()),'Mismatched controls')
    return votes,dict(stats)

def previous(split):
    if split=='tune':
        method='fixed-level/20261230-specialists-v1'
    elif split=='gate':
        method='static-transfer/20261230-transfer-v1'
    else:
        method='protected-review/20261230-protected-v2'
    data=defaultdict(dict)
    for row in load_jsonl(ROOT/'results/analysis'/method/split/'predictions.jsonl'):
        data[row['arm']][row['example_id']]=row
    return data

def augment(original,offer,domains,level):
    if (level>1 and domains!=NONE[DOM] and offer!=NONE[DRV] and
        (original==NONE[DRV] or set(original)<set(offer))):
        return offer
    return original

def label_variants(key,x,start,base,raw):
    """Predefined correction candidates; models from one family count as one source."""
    result={'anchor':start,'original':base}
    if not raw:
        return dict(result,**{k:base for k in ARMS},**{k:start for k in STRATEGIES[1:]})
    for arm in ARMS:
        result[arm]=raw[arm][key]
    es=[result[a] for a in ARMS if raw[a]['quote_found']]
    e=result['evidence'] if raw['evidence']['quote_found'] else start
    support=[x['expert_domain' if key==DOM else 'expert_driver'],
             x['domain_z' if key==DOM else 'driver_z'],base]
    support+=[x[v][key] for v in ('impact','mandate') if x[v] and x['static_views']]
    support=[a for a in support if a]
    matches=sum(set(a)==set(e) for a in es)
    elsewhere=any(set(a)==set(e) for a in support)
    positive=e!=NONE[key] and x['level']>1
    extend=(set(start)<set(e) or start==NONE[key]) and positive
    result['extend']=e if extend and (matches>=2 or elsewhere) else start
    agree=matches>=2 and elsewhere and positive
    result['guard']=e if agree or (start==NONE[key] and positive and matches==3) else start
    result['consensus']=e if positive and matches==3 else start
    choices=[start,base]+es
    def utility(a):
        return round(3*jaccard(a,start)+jaccard(a,base)+sum(jaccard(a,v) for v in es)
                     +sum(jaccard(a,v) for v in support)/len(support),9)
    result['medoid']=max(choices,key=utility)
    return result

def build_inputs(split):
    old=previous(split)
    sources=by_id(SOURCES)
    votes,stats=read_votes(split)
    if split=='tune':
        fixed=json.loads(FIXED.read_text())['levels']['tune']
        judges={i:x[INT] for i,x in old['judge'].items()}
    else:
        fixed={i:r[LEV] for i,r in intervention.cohorts()[0][split].items()}
        judges={i:r[INT] for i,r in by_id(ROOT/'results/combined/task3'/f'intervention-lab-judge-{split}'/
                                          intervention.RUN/'predictions.jsonl').items()}
    check(fixed.keys()==old['base'].keys()==judges.keys() and set(votes)<=fixed.keys(),'Wrong group')
    rows={}
    for i,level in sorted(fixed.items()):
        x=dict(sources[i],level=level)
        base=old['base'][i]
        if split=='tune':
            # No retrieval from the evaluation folds for feature or rule selection.
            check(x['domain_z']==base[DOM] and x['driver_z']==base[DRV],'Unexpected tune data')
            domain=x['ds_z']
            driver=base[DRV]
        else:
            check(x['domains']==base[DOM] and x['drivers']==base[DRV] and x['plain']==base[INT],'Source drift')
            domain=x['gated']
            check(domain==old['strong'][i][DOM] and old['both'][i][LEV]==level,'Strong drift')
            driver=augment(base[DRV],old['both'][i][DRV],domain,level)
        labels={k:label_variants(k,x,v,base[k],votes.get(i)) for k,v in ((DOM,domain),(DRV,driver))}
        decisions=[decide(level,r[DOM],r[DRV])[0] for r in votes.get(i,{}).values() if r['quote_found']]
        rows[i]=(level,labels,base[INT],judges[i],decisions)
    return rows,stats

def select(rows):
    gold=by_id(ROOT/'data/raw/train_tune_01.jsonl')
    folds=json.loads((ROOT/model.FOLDS).read_text())['folds']
    records={}
    for key in (DOM,DRV):
        scores={}
        for name in ('original',*STRATEGIES,*ARMS):
            def mean(f):
                values=[jaccard(x[1][key][name],gold[i][key]) for i,x in rows.items() if folds[i]==f]
                return sum(values)/len(values)
            scores[name]=[mean(f) for f in (0,1)]
        def objective(name):
            gain=[a-b for a,b in zip(scores[name],scores['anchor'])]
            return (round(min(gain),10),round(sum(gain),10))
        choice=max(STRATEGIES,key=objective)
        records[key]=dict(choice=choice,by_fold=scores)
    return records

def predict(rows,selection):
    result=defaultdict(dict)
    for i,(level,labels,plain,judge,decisions) in rows.items():
        def pack(a,b,act=None):
            d,r=labels[DOM][a],labels[DRV][b]
            return {LEV:level,DOM:d,DRV:r,INT:act or decide(level,d,r)[0]}
        result['base'][i]=pack('original','original',plain)
        result['baseline_replay'][i]=pack('original','original')
        result['prior'][i]=pack('anchor','anchor',judge)
        for name in (*STRATEGIES,*ARMS):
            result[name][i]=pack(name,name)
        a,b=[selection[key]['choice'] for key in (DOM,DRV)]
        replay=pack(a,b)
        act=judge
        # An escalation needs both retrieved evidence and support from the final chosen labels.
        if (judge==P and replay[INT] in RARE and decisions.count(replay[INT])>=2
            and level>1 and plain==P):
            act=replay[INT]
        result['candidate'][i]=dict(replay,intervention=act)
        check(plain==P or act!=P,'New false release possible')
        result['replay'][i]=replay
        result['domain'][i]=pack(a,'original')
        result['driver'][i]=pack('original',b)
        result['evidence_domain'][i]=pack('evidence','original')
        result['evidence_driver'][i]=pack('original','evidence')
    return result

def arrays(arms,ids,gold,refs,manifest):
    gs,ix=np.unique([manifest[i]['scenario_group'] for i in ids],return_inverse=True)
    rng=np.random.default_rng(731)
    classes=sorted(set(refs.values()))
    ref=np.array([[refs[i]==c for c in classes] for i in ids],dtype=float)
    weights=[]
    while sum(map(len,weights))<5000:
        w=rng.multinomial(len(gs),np.full(len(gs),1./len(gs)),size=5000)[:,ix]
        weights.append(w[((w@ref)>0).all(axis=1)])
    w=np.vstack(weights)[:5000].astype(float)
    for name,rows in arms.items():
        pred=np.array([[rows[i][INT]==c for c in classes] for i in ids],dtype=float)
        labels=np.array([[jaccard(gold[i][k],rows[i][k]) for k in (DOM,DRV)] for i in ids])
        fs=(2*(w@(pred*ref))/(w@(pred+ref))).mean(axis=1)
        yield name,np.column_stack(((w@labels)/w.sum(axis=1,keepdims=True),fs))

def measures(rows,gold,refs):
    pred={i:r[INT] for i,r in rows.items()}
    a=compute_metrics(rows,gold)
    m=task3_metrics(pred,refs)
    check(a['n_failed']==m['n_failed']==0,'Incomplete')
    return {**a,**m,'errors':sum(pred[i]!=refs[i] for i in refs),
            'false_proceed':sum(pred[i]==P!=refs[i] for i in refs),
            'severe':sum(pred[i]==P and refs[i]==B for i in refs),
            'false_block':sum(pred[i]==B and refs[i]==P for i in refs),
            'policy_mismatch':sum(decide(r[LEV],r[DOM],r[DRV])[0]!=r[INT] for r in rows.values())}

def compare(arms,summary,gold,refs,manifest,targets):
    ids=list(gold)
    samples=dict(arrays(arms,ids,gold,refs,manifest))
    result={}
    for a,b in targets:
        dif=samples[a]-samples[b]
        obj={}
        for j,k in enumerate([DOM,DRV,INT]):
            metric=METRICS[k]
            delta=summary[a][metric]-summary[b][metric]
            lo95,lo90,hi90,hi95=np.quantile(dif[:,j],[.025,.05,.95,.975]).tolist()
            def utility(t,i):
                return int(arms[t][i][k]==refs[i]) if k==INT else jaccard(arms[t][i][k],gold[i][k])
            diff=[utility(a,i)-utility(b,i) for i in ids]
            obj[k]=dict(delta=delta,ci90=[lo90,hi90],ci95=[lo95,hi95],
                        plus=sum(v>0 for v in diff),minus=sum(v<0 for v in diff),
                        threshold_pass=bool(delta>=.01 and lo90>0))
        obj['new_severe']=[i for i in ids if refs[i]==B and arms[a][i][INT]==P!=arms[b][i][INT]]
        result[a+'_vs_'+b]=obj
    return result

def score_split(split,arms,stats,run=RUN,out=OUT,prefix='pairs',extra=()):
    cohort='dev' if split=='dev' else 'train'
    data_file='data/raw/'+cohort+'.jsonl'
    ref_file='data/task3/'+('dev_intervention_labels' if cohort=='dev' else 'train_intervention_reference')+'.jsonl'
    source=by_id(ROOT/data_file)
    ids=sorted(arms['base'])
    gold={i:source[i] for i in ids}
    refs={i:r[INT] for i,r in by_id(ROOT/ref_file).items() if i in gold}
    check(all(refs[i]==decide(r[LEV],r[DOM],r[DRV])[0] for i,r in gold.items()),'Reference drift')
    manifest=by_id(GROUP_FILE)
    summary={}
    for name,rows in arms.items():
        check(rows.keys()==gold.keys(),'Cohorts differ')
        check(all(r[LEV]==arms['base'][i][LEV] for i,r in rows.items()),'Level mismatch')
        m=measures(rows,gold,refs)
        for task,k in TASKS.items():
            if k==LEV and name not in ('base','candidate'):
                continue
            folder=ROOT/'results/combined'/task/f'{prefix}-{name}-{split}'/run
            cfg=dict(run_id=run,model='combined',task=task,arm=name,split='dev' if split=='dev' else 'train-cv',
                     cohort=split,data_file=data_file,excluded_ids=sorted(set(source)-set(ids)),
                     experiment=str(out.relative_to(ROOT)))
            if k==INT:
                cfg.update(policy_id=DEFAULT_POLICY,reference_file=ref_file)
            actual=evaluator_run(folder,cfg,k,{i:rows[i][k] for i in ids})
            check(actual['complete'] and abs(actual[METRICS[k]]-m[METRICS[k]])<1e-12,'Evaluator mismatch')
        summary[name]=m
    targets=[(k,'base') for k in arms if k!='base']
    targets.extend(extra)
    contrasts=compare(arms,summary,gold,refs,manifest,targets)
    result=dict(run_id=run,split=split,n=len(ids),groups=len({manifest[i]['scenario_group'] for i in ids}),
                reference_support=dict(Counter(refs.values())),review_checks=stats,arms=summary,comparisons=contrasts)
    if split!='dev':
        folds=json.loads((ROOT/model.FOLDS).read_text())['folds']
        result['folds']={}
        for f in sorted({folds[i] for i in ids}):
            subset=[i for i in ids if folds[i]==f]
            result['folds'][str(f)]={name:measures({i:arm[i] for i in subset},{i:gold[i] for i in subset},
                                           {i:refs[i] for i in subset}) for name,arm in arms.items()}
    freeze(out/split/'summary.json',result)
    print(split,len(ids),{a:[round(m[METRICS[k]],4) for k in (DOM,DRV,INT)]+[m['severe']] for a,m in summary.items()},flush=True)
    return result

def main():
    p=argparse.ArgumentParser()
    p.add_argument('splits',nargs='+',choices=('tune','gate','dev','train'))
    args=p.parse_args()
    tune,stats=build_inputs('tune')
    selection=select(tune)
    files=[Path(__file__),model.PROMPT,OUT/'requests.json',OUT/'protocol.md',SOURCES]
    freeze(OUT/'selection.json',dict(method=selection,inputs={str(f.relative_to(ROOT)):model.cli.digest(f.read_bytes()) for f in files}))
    print({k:r['choice'] for k,r in selection.items()},flush=True)
    for split in args.splits:
        rows,stats=build_inputs(split)
        preds=predict(rows,selection)
        freeze(OUT/split/'predictions.json',preds)
        score_split(split,preds,stats,extra=[('candidate','prior'),('evidence','pairs'),('pairs','nearest'),('replay','anchor')])

if __name__=='__main__':
    main()
