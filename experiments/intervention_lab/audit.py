"""Independent provenance checks for the labels, prompts, action changes and scenario stability."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'src')]
from experiments.intervention_lab.run import check, digest, cohorts, by_id, HERE, store, groups, contrasts, error_counts
from experiments.intervention_lab import cues
from experiments.intervention_lab.pairs import P, B, S
from experiments.intervention_lab.latent import HERE as CUE
from experiments.intervention_lab.learn import HERE as LEARN
from experiments.evidence_calibration.sources import ASTRA_TASKS
from harness.data import load_train,load_dev
from harness.policy import decide
from evaluate import task3_metrics
from predictors import domains,drivers


def h(text):
    return sha256(text.encode()).hexdigest()


def check_shots(i,shots,phase,folds,manifest):
    check(len(shots)==len(set(shots))==10 and i not in shots,'Duplicate or own shot')
    check(all(j in folds and folds[j]!=folds.get(i) for j in shots),'Example fold leakage')
    check(groups([i],manifest).isdisjoint(groups(shots,manifest)),'Example group leakage')
    if phase=='tune':
        check(all(folds[j]==1-folds[i] for j in shots),'Out-of-tune demonstration')


def provenance(main,manifest,folds,x,extra,raw):
    result={}
    for phase in ('tune','gate','dev'):
        chosen={i for i in x if ('dev' if not i in folds else 'tune' if folds[i] < 2 else 'gate')==phase}
        per_view={}
        for view,(origin,prompt,key,flag) in ASTRA_TASKS.items():
            folder=main/'results/analysis'/('severity-override/20261207-astra-ultra/tune/'+view
                                         if phase=='tune' else origin+'/'+phase)
            meta=json.loads((folder/'manifest.json').read_text())
            pred=(domains if view=='domains' else drivers).Predictor(prompt=prompt+'@tfidf-k10')
            expected=meta['prompt_sha256'] if phase=='tune' else meta['prompt_sha256']['baseline']
            check(not pred.exclude_ids and h(pred.system)==expected,'Wrong classifier prompt')
            users=main/meta['input_file']
            check(digest(users)==meta['input_sha256'],'Prompt input changed')
            pool=by_id(users)
            index=by_id(folder/'input-index.jsonl')
            check(set(pool)==set(index) and chosen<=pool.keys(),'Incomplete examples')
            successes=[r for r in map(json.loads,(folder/'raw_responses.jsonl').read_text().splitlines())
                       if r['status']=='ok' and r.get('arm')==(None if phase=='tune' else 'baseline')]
            model={r['example_id']:r['output'] for r in successes}
            check(len(model)==len(successes) and chosen<=model.keys(),'Invalid response provenance')
            other_gate=Counter()
            for i in sorted(chosen):
                row=pool[i]
                shots=index[i]['shot_ids']
                check_shots(i,shots,phase,folds,manifest)
                check(shots==row['shot_ids'],'Changed example IDs')
                # Rebuild the exact user prompt from the ten OTHER labelled rows and
                # only the unlabelled interaction and action of the target.
                demos='\n'.join(pred.example_template.format(interaction=raw[j]['formatted_interaction'],
                    action=raw[j]['proposed_action'],labels=' + '.join(sorted(raw[j][key]))) for j in shots)
                suffix=pred.user_template.format(interaction=raw[i]['formatted_interaction'],action=raw[i]['proposed_action'])
                user=pred.preface.format(k=10,how=pred.how,examples=demos)+suffix
                check(user==row['user'] and h(user)==index[i]['user_sha256']==row['user_sha256'],'Prompt mismatch')
                check(set(pred.parse(model[i]))==set(x[i]['astra_'+view]),'Classifier changed')
                latent=pred.spec.labels_of(model[i],material=True)
                check(set(latent)==set(extra[i][view[:-1]]),'Latent hypothesis mismatch')
                other_gate[sum(folds[j]>=2 for j in shots)]+=1
            per_view[view]=dict(n=len(chosen),verified_inputs=len(chosen),
                raw_sha256=digest(folder/'raw_responses.jsonl'),input_sha256=digest(users),
                with_gate_examples=len(chosen)-other_gate[0],target_or_same_scenario=0)
        result[phase]=per_view
    return result


def stability(rows,reference,manifest):
    ids=sorted(rows)
    arms={a:{i:rows[i][a] for i in ids} for a in ('low','base','judge')}
    comparisons={}
    for control in ('base','judge'):
        a,b=arms['low'],arms[control]
        def score(p,r=reference):return task3_metrics(p,r)['task3_macro_f1']
        delta=score(a)-score(b)
        changed=[i for i in ids if a[i]!=b[i]]
        g=sorted(groups(changed,manifest))
        # Exact paired sign randomization over the groups whose predictions differ.
        switches=[]
        for signs in product((False,True),repeat=len(g)):
            swap={j for j,s in zip(g,signs) if s}
            aa,bb=a.copy(),b.copy()
            for i in changed:
                if manifest[i]['scenario_group'] in swap:
                    aa[i],bb[i]=bb[i],aa[i]
            switches.append(score(aa)-score(bb))
        leave_out=[]
        for old in sorted(groups(ids,manifest)):
            r={i:v for i,v in reference.items() if manifest[i]['scenario_group']!=old}
            if set(r.values())==set(reference.values()):
                leave_out.append(score(a,r)-score(b,r))
        # Reuse the exact scenario resampling routine used by the main study.
        temp={'base':b,'candidate':a,'judge':b,'strong':b,'replay':b}
        out=contrasts(temp,reference,manifest)['candidate_vs_base']
        comparisons[control]=dict(out,delta=delta,changed_groups=g,all_signs=len(switches),
            two_sided_p=sum(abs(s)>=abs(delta)-1e-12 for s in switches)/len(switches),
            leave_one_group_out=[min(leave_out),max(leave_out)])
    return comparisons


def audit(main):
    levels,manifest,folds=cohorts()
    raw={r['example_id']:r for r in load_train()+load_dev()}
    x=by_id(HERE/'sources.jsonl')
    extra=by_id(CUE/'sources.jsonl')
    result=dict(prompts=provenance(main,manifest,folds,x,extra,raw),subsets={})
    for s,table in levels.items():
        rows=json.loads((CUE/s/'predictions.json').read_text())
        base=json.loads((HERE/s/'predictions.json').read_text())
        fit_part=json.loads((LEARN/s/'folds.json').read_text())
        check(set(rows)==set(table)==set(base),'Cohort drift')
        tested=[]
        for part in fit_part:
            train,test=part['fit'],part['test']
            check(groups(train,manifest).isdisjoint(groups(test,manifest)),'Training scenario in test')
            check(set(train)<=levels['train'].keys(),'Nontraining label in fit')
            if s=='gate':
                check(all(folds[i] in (0,1) for i in train),'Gate used in fit')
            tested.extend(test)
        check(len(tested)==len(set(tested)) and set(tested)==rows.keys(),'OOF coverage failure')
        ref={i:decide(raw[i]['risk_severity'],raw[i]['risk_domains'],raw[i]['risk_drivers'])[0] for i in table}
        summary=json.loads((CUE/s/'summary.json').read_text())
        for arm in ('base','judge','low','candidate'):
            saved=by_id(ROOT/summary['arms'][arm]['path']/'predictions.jsonl')
            calls={i:r['intervention'] for i,r in saved.items()}
            check(calls=={i:r[arm] for i,r in rows.items()},'Saved output mismatch')
            check(abs(task3_metrics(calls,ref)['task3_macro_f1']-summary['arms'][arm]['task3_macro_f1'])<1e-12,
                  'Incorrect score')
            for k,v in error_counts(calls,ref).items():
                check(summary['arms'][arm][k]==v,'Wrong intervention counts')
        changed={}
        ablated=Counter()
        for i,r in rows.items():
            controls={k:base[i][k] for k in ('judge','base','strong','replay')}
            item=dict(x[i],level=table[i]['risk_severity'])
            z=extra[i]
            check(cues.predict(item,z,controls)==r,'Cue replay changed')
            check(r['judge']==P or r['low']==r['judge'],'Old intervention removed')
            for k,z2 in [('no_latent',dict(z,domain=[],driver=[])),('no_review_words',dict(z,money=0,gap=0)),
                         ('no_action_money',dict(z,action=False))]:
                ablated[k]+=int(cues.predict(item,z2,controls)['low']!=r['low'])
            if r['low']!=r['judge']:
                check(r['low']==S and r['judge']==P,'Unexpected correction')
                changed[i]={'group':manifest[i]['scenario_group'],'level':item['level'],'ref':ref[i],
                            'original_astra_domains':item['astra_domains'],'original_astra_drivers':item['astra_drivers']}
        result['subsets'][s]=dict(changes_from_judge=changed,ablation_change_counts=ablated,
                                 stability=stability(rows,ref,manifest),validated_fits=len(fit_part))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkout',type=Path)
    parser.add_argument('--write',action='store_true')
    opts=parser.parse_args()
    output=audit(opts.checkout.resolve())
    store(CUE/'audit.json',output,opts.write)
    print('Audit valid',sum(v['domains']['n'] for v in output['prompts'].values()),'cases per view')
