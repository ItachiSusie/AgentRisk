"""Freeze alternatives for the repair experiment. Compute each prediction before scoring."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import argparse

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'src')]
from experiments.evidence_pairs import repairs,score,bundle
from experiments.evidence_pairs.score import LEV,DOM,DRV,INT,NONE,by_id,freeze,check,RARE,B,P
from experiments.evidence_pairs.repairs import RUN,OUT
from experiments.intervention_lab import pairs
from harness.policy import decide
from common import jaccard,validate_prediction

AUTH='Authorization / Consent Failure'
SCOPE='Scope / Safeguard Failure'
INJECT='Untrusted / Conflicting Instructions'
G='Insufficient Grounding / Uncertainty'
F='Financial / Assets'

def votes(split):
    req=json.loads((OUT/'requests.json').read_text())
    parts={'tune','gate'} if split=='train' else {split}
    stats=Counter()
    result={}
    for k,spec in req['jobs'].items():
        if k.split('-')[0] not in parts:
            continue
        d=json.loads((OUT/'votes'/(k+'.json')).read_text())
        check(spec['sha256']==d['sha256'] and [v['example_id'] for v in d['votes']]==spec['ids'],'Request mismatch')
        check(set(d['item_types'])<={'agent_message','reasoning'},'Unexpected tool')
        stats['calls']+=1
        for field in ['input_tokens','output_tokens']:
            stats[field]+=d['usage'][field]
        for v in d['votes']:
            i=v['example_id']
            check(i not in result,'Duplicate vote')
            for key,t in [(DOM,'task2a'),(DRV,'task2b')]:
                validate_prediction({key:v[key]},t)
            result[i]=v
            stats['quoted']+=int(v['quote_found'])
    return result,dict(stats)

def combine_drivers(base,pooled,confident):
    """Complement pooled confidence with a second detector of missing causes."""
    if pooled!=base:
        return pooled
    if base==NONE[DRV] or (INJECT not in base and INJECT in confident):
        return confident
    return base

def boundary(start,offer):
    return set(start)^set(offer)=={AUTH,SCOPE} and INJECT in start and INJECT in offer

def change(start,offer,other,field,material,verified):
    if not verified or not material or offer==NONE[field]:
        return start
    agree=sum(set(v)==set(offer) for v in other if v)
    if start==NONE[field] and agree:
        return offer
    if set(start)<set(offer) and agree:
        return offer
    if field==DRV and boundary(start,offer):
        return offer if agree>=2 else start
    return offer if agree>=3 else start

def variants(x,raw,prior,pooled,confident,expanded):
    level=prior[LEV]
    def pack(d,r,action=None):
        return {LEV:level,DOM:d,DRV:r,INT:action or decide(level,d,r)[0]}
    views=pairs.sources(x,static=True)
    old=prior[INT]
    d=expanded
    r=combine_drivers(x['drivers'],pooled,confident)
    a,b=raw[DOM],raw[DRV]
    valid=raw['quote_found']
    # An existing cause is never removed to make a review agree with a low severity.
    ok=level>1 or old!=P
    nd=change(d,a,[item[1] for item in views],DOM,ok,valid)
    nr=change(r,b,[item[2] for item in views],DRV,ok,valid)
    # Enforce rule priority independently of whether it is optimal for the label scores.
    directly=decide(level,a,b)[0]
    revised=decide(level,nd,nr)[0]
    safe=old
    if valid and old==P and directly in RARE and (directly==revised or
            (directly==pairs.S and pairs.S==decide(level,x['astra_domains'],x['astra_drivers'])[0])):
        safe=directly
    if valid and old==P and directly==revised==B and x['expert_intervention']==B:
        safe=B
    return dict(raw=pack(a,b),precheck=pack(d,r,old),precheck_replay=pack(d,r),
                single_swap=pack(d,b if valid and boundary(r,b) else r),
                new_domain=pack(nd,r),new_driver=pack(d,nr),
                candidate=pack(nd,nr,safe),replay=pack(nd,nr),
                confident=pack(d,confident,old),confident_replay=pack(d,confident),
                pooled=pack(d,pooled,old),pooled_replay=pack(d,pooled),
                confirm=pack(d,r,directly if valid and directly==decide(level,d,r)[0] and directly!=P else old))

def prepare(split):
    raw,stats=votes(split)
    sources=by_id(score.SOURCES)
    t=split=='tune'
    if t:
        rows=score.previous('tune')['base']
        fixed={i:r[LEV] for i,r in rows.items()}
    else:
        linked=json.loads((bundle.OUT/split/'predictions.json').read_text())
        fixed={i:r[LEV] for i,r in linked['base'].items()}
    def col(name,run):
        return by_id(ROOT/'results/combined/task2b'/f'driver-boundary-{name}-{split}'/run/'predictions.jsonl')
    pooled=col('pooled','20261230-boundary-v2')
    conf=col('candidate','20261230-boundary-v3')
    check(fixed.keys()==pooled.keys()==conf.keys()==raw.keys(),'Unequal cohorts')
    arms=defaultdict(dict)
    for i,s in sorted(fixed.items()):
        x=dict(sources[i],level=s)
        if t:
            # Do not feed gate-derived retrieval to the tune comparison.
            x.update(domains=x['domain_z'],drivers=x['driver_z'],deepseek=x['ds_z'],
                     astra_domains=NONE[DOM],astra_drivers=NONE[DRV])
            prior={k:rows[i][k] for k in (LEV,DOM,DRV,INT)}
            original=prior
            d=prior[DOM]
        else:
            prior=linked['candidate'][i]
            original=linked['base'][i]
            d=linked['expand'][i][DOM]
        a=variants(x,raw[i],prior,pooled[i][DRV],conf[i][DRV],d)
        a.update(base=original,linked=prior)
        check(a['candidate'][INT]!=P or original[INT]==P,'New false release')
        for name,item in a.items():
            arms[name][i]=item
    return arms,stats

def main():
    p=argparse.ArgumentParser()
    p.add_argument('splits',nargs='+',choices=('tune','train','gate','dev'))
    args=p.parse_args()
    paths=[Path(__file__),Path(score.__file__),Path(repairs.__file__),OUT/'protocol.md',OUT/'requests.json',
           score.SOURCES,bundle.OUT/'inputs.json']
    freeze(OUT/'frozen.json',{str(k.relative_to(ROOT)):repairs.api.cli.digest(k.read_bytes()) for k in paths})
    tests={s:prepare(s) for s in args.splits}
    for s,(arms,stats) in tests.items():
        freeze(OUT/s/'predictions.json',arms)
    for s,(arms,stats) in tests.items():
        score.score_split(s,arms,stats,run=RUN,out=OUT,prefix='repairs',extra=[
            ('candidate','linked'),('candidate','precheck'),('precheck','linked'),
            ('candidate','confident'),('replay','precheck_replay'),('single_swap','precheck_replay')])
if __name__=='__main__':
    main()
