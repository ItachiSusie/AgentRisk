"""Compare against a no-retrieval baseline and limit all diagnostic examples to tune."""
from pathlib import Path
import sys
import json
from collections import defaultdict

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'src')]
from experiments.evidence_pairs import score,repair_score
from experiments.evidence_pairs.score import DOM,DRV,LEV,INT,by_id,check,freeze,NONE,P
from experiments.fixed_level.routing import route_action
from harness.policy import decide
from experiments.intervention_lab import pairs,cues
from experiments.intervention_lab.pairs import F,G,S,B,R
RUN='20261230-isolated-v1'
OUT=ROOT/'results/analysis/cross-task'/RUN

def static(x,level):
    """Whitelist. Never expose old retrieval-derived fields as a candidate, even on fallbacks."""
    row={k:x[k] for k in ['plain','expert_domain','expert_driver','expert_intervention']}
    for k in ('impact','mandate'):
        row[k]=x[k] if x['static_views'] else None
    row.update(level=level,domains=x['domain_z'],drivers=x['driver_z'],deepseek=x['ds_z'])
    return row

def apply(x,model,alt,action):
    level=x['level']
    v=alt if alt and alt['quote_found'] else {DOM:NONE[DOM],DRV:NONE[DRV]}
    x=dict(x,astra_domains=v[DOM],astra_drivers=v[DRV])
    d,r=model
    start=route_action(x,d,r)
    # Independently confirm the two facts. Never let an affirmative action keyword stand alone.
    notices=[(d,r),(v[DOM],v[DRV]),(x['domains'],x['drivers']),(x['expert_domain'],x['expert_driver'])]
    notices.extend((x[k][DOM],x[k][DRV]) for k in ('impact','mandate') if x[k])
    evidence=any(a and b and F in a and G in b for a,b in notices)
    detected=bool(evidence and cues.FINANCE.search(action) and not cues.PAUSE.search(action))
    if detected:
        d=[F] if d==NONE[DOM] else d
        r=[G] if r==NONE[DRV] else r
    replay=decide(level,d,r)[0]
    final=S if start==P and detected and replay==S else start
    return {LEV:level,DOM:d,DRV:r,INT:final},start,replay

def predict(split):
    cols=by_id(score.SOURCES)
    fixed=score.intervention.cohorts()[0][split]
    raw,_=repair_score.votes(split)
    retrieval,_=score.read_votes(split)
    records=by_id(ROOT/'data/raw'/('dev.jsonl' if split=='dev' else 'train.jsonl'))
    def field(task,prefix,run):
        pred=by_id(ROOT/'results/combined'/task/f'{prefix}-{split}'/run/'predictions.jsonl')
        check(pred.keys()==fixed.keys(),'Prediction coverage mismatch')
        return pred
    domain=field('task2a','domain-lab-static','20261230-domain-lab-v1')
    driver=field('task2b','driver-boundary-static-candidate','20261230-boundary-v3')
    arms=defaultdict(dict)
    for i,r in sorted(fixed.items()):
        level=r[LEV]
        x=static(cols[i],level)
        action=records[i]['proposed_action']
        arms['base'][i]={LEV:level,DOM:x['domains'],DRV:x['drivers'],INT:x['plain']}
        aux=(domain[i][DOM],driver[i][DRV])
        arms['static'][i]={LEV:level,DOM:aux[0],DRV:aux[1],INT:x['plain']}
        main,start,replay=apply(x,aux,raw[i],action)
        check(main[INT]!=P or x['plain']==P,'Released an old intervention')
        arms['candidate'][i]=main
        arms['no_finance'][i]={**arms['static'][i],INT:start}
        arms['replay'][i]={**main,INT:replay}
        for k in score.ARMS:
            arms[k][i]=apply(x,aux,retrieval.get(i,{}).get(k),action)[0]
    return arms

if __name__=='__main__':
    trials={s:predict(s) for s in ('gate','train','dev')}
    for s,t in trials.items():
        freeze(OUT/s/'predictions.json',t)
    for s,t in trials.items():
        score.score_split(s,t,{},run=RUN,out=OUT,prefix='isolated-evidence',
                          extra=[('candidate','no_finance'),('evidence','pairs')])
