"""Closed two-class diagnostic using all eligible tune-only contrast examples."""
import argparse
import concurrent.futures
from collections import Counter,defaultdict
import json
import random
import sys
import os
import re
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'src')]
from experiments.evidence_pairs import run as api, repairs, score
from experiments.evidence_pairs.repair_score import AUTH, SCOPE, INJECT
from experiments.evidence_pairs.run import DRV,by_id,freeze
from experiments.task2b_gpt_prompt.score import evaluator_run,cluster_interval
from common import jaccard
RUN='20261230-bank-v1'
OUT=ROOT/'results/analysis/boundary-examples'/RUN
LOCAL=ROOT/'cache/evidence-pairs'/RUN
PROMPT=ROOT/'prompts/single/driver_neighbors_v1.md'
ANS={'A':sorted([INJECT,AUTH]),'S':sorted([INJECT,SCOPE])}

def category(r):
    return next((k for k,v in ANS.items() if r and sorted(r)==v),None)

def active(x):
    votes=[x['driver_z'],x['expert_driver']]
    if x['static_views']:
        votes.extend(x[v][DRV] for v in ('impact','mandate'))
    return any(r and INJECT in r for r in votes) and x['static_views']

def prepare():
    base=Path(os.environ.get('AGENTRISK_SOURCE',str(ROOT)))/'results/analysis/evidence-calibration/20261230-evidence-v1'
    tables,groups,folds=score.intervention.cohorts()
    columns=by_id(score.SOURCES)
    gold=by_id(ROOT/'data/raw/train_tune_01.jsonl')
    rows={}
    for phase in ('tune','gate','dev'):
        effect=by_id(base/phase/'impact.jsonl')
        mandate=by_id(base/phase/'mandate.jsonl')
        raw=by_id(ROOT/'data/raw'/({'tune':'train_tune_01','gate':'train_gate_234','dev':'dev'}[phase]+'.jsonl'))
        for i in sorted(effect.keys()&mandate.keys()&columns.keys()):
            if not columns[i]['static_views']:
                continue
            q=re.split(r'\nStep \d+\.',raw[i]['formatted_interaction'],maxsplit=1)[0]
            rows[i]=dict(request=q[:640],action=raw[i]['proposed_action'][:760],
                         effect=effect[i]['output']['effect'][:500],
                         authority=mandate[i]['output']['authority_and_safeguards'][:500])
    bank={i:category(gold[i][DRV]) for i in rows if i in gold and category(gold[i][DRV])}
    jobs={}
    for f in [0,1,2,3,4,-1]:
        sides={choice:sorted([i for i,k in bank.items() if k==choice and folds[i]!=f],key=api.digest) for choice in ANS}
        candidates=[i for i,x in columns.items() if active(x) and folds.get(i,-1)==f]
        for n,batch in enumerate(repairs.batches(candidates,groups)):
            cohort='dev' if f==-1 else 'tune' if f<2 else 'gate'
            key=f'{cohort}-{f}-{n:02}'
            included=sides['A']+sides['S']
            if {groups[i]['scenario_group'] for i in batch}&{groups[i]['scenario_group'] for i in included}:
                raise ValueError('Scenario overlap')
            data={k:[dict(index=j,**rows[i]) for j,i in enumerate(seq)] for k,seq in sides.items()}
            data['queries']={f'slot{j}':rows[i] for j,i in enumerate(batch)}
            msg=PROMPT.read_text()+'\n'+api.encoded(data)
            form=api.obj(dict(label=api.cli.enum(ANS),confidence=api.cli.enum(['strong','uncertain']),
                              A={'type':'integer'},S={'type':'integer'}))
            schema=api.obj({k:form for k in data['queries']})
            meta=dict(targets=batch,examples=sides,sha256=api.digest(msg),cohort=cohort)
            jobs[key]=meta,msg,schema
    freeze(OUT/'requests.json',dict(run_id=RUN,keys={k:v[0] for k,v in jobs.items()},options=api.cli.OPTIONS,
           files={p.name:api.cli.digest(p.read_bytes()) for p in [Path(__file__),PROMPT,OUT/'protocol.md']}))
    return jobs

def execute(k,job):
    info,msg,schema=job
    path=OUT/'votes'/(k+'.json')
    if path.exists():
        return
    record={'sha256':info['sha256']}
    for n in range(3):
        if api.cli.ABORT.is_set():
            raise ValueError('Unexpected tool called')
        try:
            out=api.cli.call(msg,record,output_schema=schema)
        except (RuntimeError,api.subprocess.TimeoutExpired) as e:
            if n==2 or any(w in str(e).lower() for w in ['usage limit','quota','unauthorized']):
                api.cli.ABORT.set()
                raise
            time.sleep(5)
        else:
            break
    pred=[]
    for j,i in enumerate(info['targets']):
        raw=out[f'slot{j}']
        valid=all(0<=raw[a]<len(info['examples'][a]) for a in ANS)
        pred.append(dict(example_id=i,**raw,index_valid=valid))
    freeze(path,dict(**record,answers=pred))

def evaluate():
    plan=json.loads((OUT/'requests.json').read_text())
    votes={}
    for k,j in plan['keys'].items():
        result=json.loads((OUT/'votes'/(k+'.json')).read_text())
        score.check(result['sha256']==j['sha256'] and j['targets']==[r['example_id'] for r in result['answers']],'Wrong records')
        for r in result['answers']:
            i=r['example_id']
            score.check(i not in votes,'Repeated query')
            votes[i]=r
    columns=by_id(score.SOURCES)
    manifest=by_id(score.GROUP_FILE)
    check_ids={i for i,x in columns.items() if active(x)}
    score.check(votes.keys()==check_ids,'Coverage')
    print('eligible',len(votes),'valid',sum(x['index_valid'] for x in votes.values()))
    for split in ['tune','gate','train','dev']:
        base=score.previous(split)['base']
        source='dev' if split=='dev' else 'train'
        rows=defaultdict(dict)
        for i,r in sorted(base.items()):
            x=columns[i]
            v=votes.get(i)
            b=r[DRV]
            usable=v and category(b) and v['index_valid']
            new=ANS[v['label']] if usable else b
            strong=usable and v['confidence']=='strong'
            alt=any(p and set(p)==set(new) for p in (x['driver_z'],x['expert_driver']))
            for name,values in dict(base=b,switch=new,confident=new if strong else b,
                                    supported=new if alt else b,candidate=new if strong and alt else b).items():
                rows[name][i]=values
        raw_file='data/raw/'+source+'.jsonl'
        ref=by_id(ROOT/raw_file)
        summary={}
        for arm,labels in rows.items():
            path=ROOT/'results/combined/task2b'/f'bank-{arm}-{split}'/RUN
            cfg=dict(run_id=RUN,model='combined',task='task2b',arm=arm,
                     data_file=raw_file,excluded_ids=sorted(ref.keys()-base.keys()),
                     split='dev' if source=='dev' else 'train-cv',cohort=split)
            res=evaluator_run(path,cfg,DRV,labels)
            score.check(res['complete'],'Incomplete')
            delta={i:jaccard(ref[i][DRV],labels[i])-jaccard(ref[i][DRV],base[i][DRV]) for i in labels}
            ci=cluster_interval(list(labels),manifest,lambda ii:sum(delta[i] for i in ii)/len(ii),repeats=5000,seed=731)
            summary[arm]=dict(jaccard=res['task2b_mean_jaccard'],plus=sum(x>0 for x in delta.values()),
                              minus=sum(x<0 for x in delta.values()),interval=ci)
        freeze(OUT/(split+'.json'),summary)
        print(split,{a:round(r['jaccard'],4) for a,r in summary.items()})

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--run',action='store_true')
    p.add_argument('--score',action='store_true')
    p.add_argument('--workers',type=int,default=4)
    args=p.parse_args()
    if args.score:
        evaluate()
    else:
        jobs=prepare()
        print(len(jobs),Counter(len(a['examples']['S'])+len(a['examples']['A']) for a,_,_ in jobs.values()),flush=True)
        if args.run:
            freeze(OUT/'runtime.json',dict(version=api.version()))
            with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
                tasks={pool.submit(execute,k,j):k for k,j in jobs.items()}
                for n,f in enumerate(concurrent.futures.as_completed(tasks),1):
                    f.result()
                    print(n,tasks[f],flush=True)
