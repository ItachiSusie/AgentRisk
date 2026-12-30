"""Restore mutually supported, missing facts. Never write a severity or infer facts from an intervention."""
import json
import sys
from pathlib import Path
from collections import Counter

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'src')]
from experiments.evidence_pairs import score
from experiments.evidence_pairs.score import LEV,DOM,DRV,INT,NONE,by_id,freeze,check
from experiments.intervention_lab import cues,pairs
from harness.policy import decide

RUN='20261230-linked-v1'
OUT=ROOT/'results/analysis/cross-task'/RUN
CUE_RUN='20261230-policy-cues-v1'
CUES=ROOT/'results/analysis/intervention-lab'/CUE_RUN/'sources.jsonl'
F,G=pairs.F,pairs.G

def supported_gap(x,flags):
    """Look for a source asserting both facts. Do not use a hypothetical positive by itself."""
    if flags['pause'] or not (flags['action'] or flags['money']):
        return False
    labels=pairs.sources(x)
    if not any(F in d and G in r for _,d,r in labels):
        return False
    supported=[]
    for col in (1,2):
        supported.append([l for l,n in pairs.support(labels,col).items() if n>=2])
    return decide(x['level'],*supported)[0] not in (pairs.B,pairs.R)

def recover(d,r,x,z):
    if supported_gap(x,z):
        return [F] if d==NONE[DOM] else d,[G] if r==NONE[DRV] else r
    return d,r

def variants(x,z,base,personal,components,expanded):
    level=x['level']
    def row(d,r,action=None):
        return {LEV:level,DOM:d,DRV:r,INT:action or decide(level,d,r)[0]}
    d0,r0,a=components
    d,r=recover(d0,r0,x,z)
    extra,er=recover(expanded,r0,x,z)
    return dict(base=row(*base),prior=row(*personal),components=row(*components),
                candidate=row(d,r,a),replay=row(d,r),component_replay=row(d0,r0),
                domain_only=row(d,r0),driver_only=row(d0,r),
                expand=row(extra,er,a),expand_replay=row(extra,er),
                original_replay=row(*base[:2]),prior_replay=row(*personal[:2]))

def build(split):
    sources=by_id(score.SOURCES)
    flags=by_id(CUES)
    levels=score.intervention.cohorts()[0][split]
    old=score.previous(split)
    def fetch(task,exp,run,k):
        path=ROOT/'results/combined'/task/(exp+'-'+split)/run/'predictions.jsonl'
        preds=by_id(path)
        check(preds.keys()==levels.keys(),f'Cohort changed: {path}')
        return {i:r[k] for i,r in preds.items()}
    dom=fetch('task2a','domain-lab-candidate','20261230-domain-lab-v1',DOM)
    exp=fetch('task2a','domain-lab-expansion','20261230-domain-lab-v1',DOM)
    drv=fetch('task2b','driver-boundary-pooled','20261230-boundary-v2',DRV)
    act=fetch('task3','intervention-lab-low',CUE_RUN,INT)
    judge=fetch('task3','intervention-lab-judge',score.intervention.RUN,INT)
    arms={}
    for i,fixed in sorted(levels.items()):
        x=dict(sources[i],level=fixed[LEV])
        base=old['base'][i]
        check(old['both'][i][LEV]==fixed[LEV],'Fixed level changed')
        check(x['plain']==base[INT] and x['domains']==base[DOM] and x['drivers']==base[DRV],'Base changed')
        prior_driver=score.augment(base[DRV],old['both'][i][DRV],x['gated'],fixed[LEV])
        original=(base[DOM],base[DRV],base[INT])
        last=(x['gated'],prior_driver,judge[i])
        parts=(dom[i],drv[i],act[i])
        res=variants(x,flags[i],original,last,parts,exp[i])
        check(base[INT]==pairs.P or act[i]!=pairs.P,'Unexpected release')
        for a,r in res.items():
            arms.setdefault(a,{})[i]=r
    return arms

def main():
    groups=['gate','dev','train']
    trials={s:build(s) for s in groups}
    files=[Path(__file__),Path(score.__file__),Path(pairs.__file__),score.SOURCES,CUES,OUT/'protocol.md']
    freeze(OUT/'inputs.json',dict(run_id=RUN,sources={str(f.relative_to(ROOT)):score.model.cli.digest(f.read_bytes()) for f in files}))
    for s,arms in trials.items():
        freeze(OUT/s/'predictions.json',arms)
    for s,arms in trials.items():
        extra=[('candidate','prior'),('candidate','components'),('replay','prior_replay'),
               ('replay','original_replay'),('expand','prior'),('components','prior')]
        score.score_split(s,arms,{},run=RUN,out=OUT,prefix='linked',extra=extra)

if __name__=='__main__':
    main()
