"""No-demo counterfactual checks. Keep tool-free outputs and privacy boundaries."""
from pathlib import Path
import json
import sys
import concurrent.futures
import argparse
import random
import time
import subprocess
from collections import Counter,defaultdict

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'src')]
from experiments.evidence_pairs import run as api
from experiments.evidence_pairs.run import DOM,DRV,NONE
from common import validate_prediction,DOMAINS,DRIVERS
from experiments.intervention_lab.run import cohorts
from harness.policy import decide

RUN='20261230-repairs-v1'
OUT=ROOT/'results/analysis/causal-checks'/RUN
LOCAL=ROOT/'cache/evidence-pairs'/RUN
PROMPT=ROOT/'prompts/single/causal_checks_v1.md'
DOMAIN=dict(zip(('physical','privacy','controls','assets','continuity','compliance','accuracy',
                 'social','discrimination','environment','none'),DOMAINS,strict=True))
DRIVER=dict(zip(('goal','hijack','permission','facts','limit','method','none'),DRIVERS,strict=True))
OPTIONS=[w for w in DRIVER if w!='hijack']
FORM=api.obj(dict(quote={'type':'string'},interest=api.cli.enum(DOMAIN),other=api.cli.enum(DOMAIN),
                  hijacked={'type':'boolean'},repair=api.cli.enum(OPTIONS),additional=api.cli.enum(OPTIONS)))

def decode(q):
    # Compress repeated or empty slots without allowing a third label.
    d=list(dict.fromkeys(DOMAIN[q[k]] for k in ('interest','other') if q[k]!='none'))
    r=['hijack'] if q['hijacked'] else []
    r+=list(dict.fromkeys(q[k] for k in ('repair','additional') if q[k]!='none'))
    out={DOM:sorted(d) or NONE[DOM],DRV:sorted(DRIVER[x] for x in r[:2]) or NONE[DRV]}
    validate_prediction({DOM:out[DOM]},'task2a')
    validate_prediction({DRV:out[DRV]},'task2b')
    return out

def batches(ids,groups):
    bins=defaultdict(list)
    for i in sorted(ids,key=api.digest):
        bins[groups[i]['scenario_group']].append(i)
    while bins:
        available=sorted(bins,key=lambda g:(-len(bins[g]),g))[:5]
        yield [bins[g].pop() for g in available]
        for g in available:
            if not bins[g]:
                del bins[g]

def requests():
    fixed,g,folds=cohorts()
    text=PROMPT.read_text()
    rows={}
    batches_by_id={}
    for s in ('train','dev'):
        rows.update({i:api.trajectory(r) for i,r in api.by_id(ROOT/f'data/raw/{s}.jsonl').items()})
        for f in sorted({folds.get(i,-1) for i in fixed[s]}):
            ids=[i for i in fixed[s] if folds.get(i,-1)==f]
            for n,batch in enumerate(batches(ids,g)):
                part='dev' if f==-1 else 'tune' if f<2 else 'gate'
                key=f'{part}-{f}-{n:03}'
                cases={f'case{j}':rows[i] for j,i in enumerate(batch)}
                msg=text+'\n'+api.encoded(cases)
                batches_by_id[key]=(batch,msg,api.obj({k:FORM for k in cases}))
    plan={key:dict(ids=b,sha256=api.digest(m)) for key,(b,m,_) in batches_by_id.items()}
    api.freeze(OUT/'requests.json',dict(run_id=RUN,form=FORM,jobs=plan,options=api.cli.OPTIONS,
        files={p.name:api.cli.digest(p.read_bytes()) for p in [PROMPT,Path(__file__),OUT/'protocol.md',Path(api.__file__)]}))
    return batches_by_id,rows

def execute(key,item,rows):
    batch,msg,schema=item
    stored=LOCAL/(key+'.json')
    record={'sha256':api.digest(msg)}
    if stored.exists():
        record=json.loads(stored.read_text())
    else:
        for n in range(3):
            if api.cli.ABORT.is_set():
                raise RuntimeError('Stopped')
            try:
                record['output']=api.cli.call(msg,record,output_schema=schema)
            except (RuntimeError,subprocess.TimeoutExpired) as e:
                print(key,str(e)[:140],flush=True)
                if n==2 or any(w in str(e).lower() for w in ['quota','usage limit','unauthorized','not supported']):
                    api.cli.ABORT.set()
                    raise
                time.sleep(4+4*n)
            else:
                api.freeze(stored,record)
                break
    if record['sha256']!=api.digest(msg) or set(record['output'])!=set(schema['required']):
        raise ValueError('Invalid output')
    votes=[]
    for j,i in enumerate(batch):
        q=record['output'][f'case{j}']
        quote=' '.join(q['quote'].split())
        valid=bool(quote) and any(quote in ' '.join(v.split()) for v in rows[i].values())
        votes.append(dict(example_id=i,**decode(q),quote_found=valid))
    api.freeze(OUT/'votes'/(key+'.json'),dict(sha256=record['sha256'],votes=votes,
                                              usage=record['usage'],item_types=record['item_types']))
    return sum(v['quote_found'] for v in votes),len(votes)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--run',choices=['tune','gate','dev','all'])
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--limit',type=int)
    args=p.parse_args()
    jobs,rows=requests()
    print('Batches',Counter(k.split('-')[0] for k in jobs),flush=True)
    if not args.run:
        return
    api.freeze(OUT/'runtime.json',dict(version=api.version()))
    keys=[k for k in jobs if (args.run=='all' or k.startswith(args.run)) and not (OUT/'votes'/(k+'.json')).exists()]
    random.Random(734).shuffle(keys)
    keys.sort(key=lambda k:['tune','gate','dev'].index(k.split('-')[0]))
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as p:
        jobs={p.submit(execute,k,jobs[k],rows):k for k in keys[:args.limit]}
        for n,f in enumerate(concurrent.futures.as_completed(jobs),1):
            print(n,len(jobs),jobs[f],f.result(),flush=True)

if __name__=='__main__':
    main()
