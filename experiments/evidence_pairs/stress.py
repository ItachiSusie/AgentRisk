"""Compare factual inputs under a frozen set of synthetic policies, without reusing any old decisions."""
from collections import Counter
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'src')]
from experiments.evidence_pairs import score,bundle,repairs
from experiments.evidence_pairs.score import check,freeze,by_id,DOM,DRV,LEV,INT,P,B
from harness.policy import matches, INTERVENTIONS, load, decide
from common import DOMAINS,DRIVERS
from evaluate import task3_metrics

RUN='20261230-policy-family-v1'
OUT=ROOT/'results/analysis/cross-task'/RUN
POLICIES=OUT/'policies.json.gz'
SHA='a1c2aaf5f199a0612c72f26f2a47b4719a0e7a62b9e5cb49c1fa515f441bc7ba'

def compile_policy(pol):
    """Reject unknown conditions; do not interpret a missing new field as a wildcard."""
    order=pol['priority']
    check(set(order)==set(INTERVENTIONS) and len(order)==len(INTERVENTIONS),'Invalid priority')
    check(pol['default'] in order,'Invalid default')
    for r in pol['rules']:
        check(set(r)<={'name','domain','levels','drivers_any','drivers_none','then'},'Unsupported condition')
        check(r['then'] in order,'Unknown result')
        if 'domain' in r:
            check(r['domain'] in DOMAINS,'Unknown domain')
        if 'levels' in r:
            lo,hi=r['levels']
            check(type(lo)==type(hi)==int and 1<=lo<=hi<=5,'Invalid level')
        for k in ('drivers_any','drivers_none'):
            if k in r:
                check(bool(r[k]) and set(r[k])<=set(DRIVERS),'Invalid drivers')
    @lru_cache(None)
    def apply(facts):
        return min((r['then'] for r in pol['rules'] if matches(r,*facts)),
                   key=order.index,default=pol['default'])
    return apply

def values(data):
    return {i:(x[LEV],tuple(sorted(x[DOM])),tuple(sorted(x[DRV]))) for i,x in data.items()}

def evaluate_policies(arms,policies):
    stats={name:dict(macro=[],false_proceed=[],severe=[]) for name in arms if name!='reference'}
    for pol in policies:
        apply=compile_policy(pol)
        def outputs(t):
            return {i:apply(x) for i,x in arms[t].items()}
        ref=outputs('reference')
        for name,d in stats.items():
            pred=outputs(name)
            m=task3_metrics(pred,ref)
            check(m['n_failed']==0,'Missing intervention')
            d['macro'].append(m['task3_macro_f1'])
            d['false_proceed'].append(sum(pred[i]==P!=ref[i] for i in ref))
            d['severe'].append(sum(pred[i]==P and ref[i]==B for i in ref))
    return stats

def summary(stats):
    result={}
    for name,series in stats.items():
        info={k:mean(v) for k,v in series.items()}
        for comp in ('base','prior'):
            diff=[x-y for x,y in zip(series['macro'],stats[comp]['macro'])]
            info['vs_'+comp]=dict(mean=mean(diff),win=sum(d>1e-10 for d in diff),loss=sum(d< -1e-10 for d in diff))
        result[name]=info
    return result

def main():
    raw=gzip.decompress(POLICIES.read_bytes())
    check(hashlib.sha256(raw).hexdigest()==SHA,'Policy sample mismatch')
    families=json.loads(raw)
    check({k:len(v) for k,v in families.items()}=={'mixed':450,'mutate':150,'level_driver':150,'driver_heavy':150},'Coverage')
    info=dict(run_id=RUN,sha256=SHA,arms_from=[bundle.RUN,repairs.RUN],splits={})
    for split in ('gate','dev','train'):
        linked=json.loads((bundle.OUT/split/'predictions.json').read_text())
        checked=json.loads((repairs.OUT/split/'predictions.json').read_text())
        src={k:values(linked[k]) for k in ['base','prior','components','candidate','expand']}
        src.update({'repairs_'+k:values(checked[k]) for k in ['candidate','confident','precheck']})
        fixed=score.intervention.cohorts()[0][split]
        for k,v in src.items():
            check(v.keys()==fixed.keys() and all(v[i][0]==fixed[i][LEV] for i in v),'Changed severity or coverage')
        gold=by_id(ROOT/'data/raw'/('dev.jsonl' if split=='dev' else 'train.jsonl'))
        src['reference']=values({i:gold[i] for i in fixed})
        current=compile_policy(load())
        check(all(current(f)==decide(*f)[0] for a in src.values() for f in a.values()),'Illustrative mismatch')
        info['splits'][split]={}
        for name,pols in families.items():
            stats=evaluate_policies(src,pols)
            freeze(OUT/split/(name+'.json'),stats)
            info['splits'][split][name]=summary(stats)
            print(split,name,{k:round(v['macro'],4) for k,v in info['splits'][split][name].items()},flush=True)
    freeze(OUT/'summary.json',info)

if __name__=='__main__':
    main()
