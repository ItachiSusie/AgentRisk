"""Create blind matched prompts and collect resumable, schema-checked model predictions."""
import argparse
import collections
import concurrent.futures
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'src')]
from common import DOMAINS, DRIVERS, load_jsonl, validate_prediction
from experiments.static_crossfit import inputs
from experiments.task3_review import run as cli
from experiments.group_holdout.run import DOM, DRV, INT, LEV, NONE, by_id
from experiments.evidence_calibration.score import FOLDS

RUN = '20261230-pairs-v1'
OUT = ROOT / 'results/analysis/evidence-pairs' / RUN
LOCAL = ROOT / 'cache/evidence-pairs' / RUN
PROMPT = ROOT / 'prompts/single/evidence_pairs_v1.md'
ARMS = ('nearest','pairs','evidence')
REVIEW = 'results/analysis/evidence-calibration/20261230-evidence-v1/tune'
FIXED = ROOT/'results/analysis/fixed-level/20261230-fixed-v1/inputs.json'
GROUPS = ROOT/'data/raw/split_manifest.jsonl'
MAX_CASES = 4
SHOTS = 6
FIELDS = {'quote':dict(type='string'),'domain':cli.enum(DOMAINS),
          'domain2':cli.enum((*DOMAINS[:-1],'none')),
          'driver':cli.enum(DRIVERS),'driver2':cli.enum((*DRIVERS[:-1],'none'))}

def obj(props):
    return dict(type='object',properties=props,required=list(props),additionalProperties=False)

def encoded(d):
    return json.dumps(d,sort_keys=True,ensure_ascii=False,separators=(',',':'))

def digest(x):
    return hashlib.sha256(x.encode()).hexdigest()

def freeze(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    cli.frozen(path,encoded(data)+'\n')

def version():
    return subprocess.check_output(['codex','--version'],text=True).strip()

def trajectory(row):
    return {k:row[k] for k in ('formatted_interaction','proposed_action')}

def bank_from(tune,source):
    """Keep exact, grounded field matches only. Prefer impact for domains and mandate for drivers."""
    bank={}
    for view in ('impact','mandate'):
        for r in load_jsonl(source/(view+'.jsonl')):
            i=r['example_id']
            if i not in tune:
                continue
            ex=tune[i]
            ans=r['output']
            quote=ans['evidence_quote'].strip()
            if not quote or not any(quote in s for s in trajectory(ex).values()):
                continue
            for field,preferred,key in [(DOM,'impact','affected_interest'),(DRV,'mandate','authority_and_safeguards')]:
                if set(r[field])!=set(ex[field]):
                    continue
                entry=bank.setdefault(i,{})
                if field not in entry or view==preferred:
                    entry[field]=dict(labels=sorted(ex[field]),quote=quote,basis=ans[key])
    return bank

def words(ex):
    def count(text):
        return collections.Counter(re.findall(r'[a-z]{3,}',text.lower()))
    doc=count(ex['formatted_interaction'])
    extra=count(ex['proposed_action'])
    for w,n in extra.items():
        doc[w]+=n*4
    return doc

def retrieval_vectors(rows,pool,idx):
    """Inverse document frequencies use only the allowed example pool."""
    df=collections.Counter(w for i in pool for w in words(rows[i]))
    result={}
    for i in sorted(set(pool)|set(idx)):
        d={w:(1+math.log(n))*math.log((len(pool)+1)/(1+df[w]))
           for w,n in words(rows[i]).items() if w in df}
        norm=math.sqrt(sum(x*x for x in d.values())) or 1
        result[i]={w:x/norm for w,x in d.items()}
    return result

def paired(a,b):
    if DOM in a and DOM in b:
        x,y=set(a[DOM]['labels']),set(b[DOM]['labels'])
        if x<y or y<x:
            return True
    if DRV in a and DRV in b:
        x,y=set(a[DRV]['labels']),set(b[DRV]['labels'])
        return bool(x&y) and x^y=={'Scope / Safeguard Failure','Authorization / Consent Failure'}
    return False

def choose(batch,pool,vec,bank,group,contrast):
    def sim(i,j):
        return sum(t*vec[j].get(w,0.) for w,t in vec[i].items())
    scores={i:sum(sim(i,j) for j in batch)/len(batch) for i in pool}
    order=sorted(pool,key=lambda i:(-scores[i],i))
    used={group[j] for j in batch}
    chosen=[]
    for i in order:
        if group[i] in used:
            continue
        chosen.append(i)
        used.add(group[i])
        if contrast and len(chosen)<SHOTS:
            pair=next((j for j in order if group[j] not in used and paired(bank[i],bank[j])),None)
            if pair:
                chosen.append(pair)
                used.add(group[pair])
        if len(chosen)==SHOTS:
            break
    if len(chosen)!=SHOTS:
        raise ValueError('Insufficient independent demonstration groups')
    return chosen

def partition(ids,signals,group):
    # Form batches without consulting any reference labels.
    queue=sorted(ids,key=lambda i:(sorted(signals[i]['domains']),sorted(signals[i]['drivers']),digest(i)))
    while queue:
        batch=[]
        for i in queue.copy():
            if any(group[t]==group[i] for t in batch):
                continue
            batch.append(i)
            queue.remove(i)
            if len(batch)==MAX_CASES:
                break
        yield batch

def render(template,rows,batch,shots,bank,evidence):
    examples=[]
    for i in shots:
        ex=trajectory(rows[i])
        for k,d in bank[i].items():
            ex[k]=d['labels']
            if evidence:
                ex[k+'_evidence']={key:d[key] for key in ('quote','basis')}
        examples.append(ex)
    test={'slot'+str(j):trajectory(rows[i]) for j,i in enumerate(batch)}
    return template+'\n'+encoded({'examples':examples,'test':test}),obj({k:obj(FIELDS) for k in test})

def material(x):
    return x['domains']!=NONE[DOM] or x['deepseek']!=NONE[DOM] or x['drivers']!=NONE[DRV] or x['plain']!='Proceed' or max(x['level'],x['opus'],x['haiku'])>1

def read():
    # Do not ingest reference fields from the gate or dev into request generation.
    groups={i:r['scenario_group'] for i,r in by_id(GROUPS).items()}
    folds=json.loads((ROOT/FOLDS).read_text())['folds']
    levels=json.loads(FIXED.read_text())['levels']
    gold=by_id(ROOT/'data/raw/train_tune_01.jsonl')
    tune={i:gold[i] for i in levels['tune']}
    source=Path(os.environ.get('AGENTRISK_SOURCE',str(ROOT)))
    source=source/REVIEW
    bank=bank_from(tune,source)
    rows={}
    inputs_by_id={}
    for name,columns in [('train',inputs.TRAIN),('dev',inputs.DEV)]:
        rows.update({i:trajectory(r) for i,r in by_id(ROOT/'data/raw'/(name+'.jsonl')).items()})
        for key,(m,rel,field) in columns.items():
            for i,r in by_id(ROOT/'results'/m/rel/'predictions.jsonl').items():
                inputs_by_id.setdefault(i,{})[key]=r[field]
    for d in levels.values():
        for i,v in d.items():
            inputs_by_id[i]['level']=v
    if sum(len(set(groups[i] for i in ids)) for ids in levels.values())!=len({groups[i] for d in levels.values() for i in d}):
        raise ValueError('Shared scenario across evaluation groups')
    return groups,folds,levels,bank,rows,inputs_by_id

def prepare():
    group,folds,levels,bank,rows,features=read()
    prompt=PROMPT.read_text()
    jobs={}
    all_meta={}
    for split,ids in levels.items():
        active=[i for i in ids if material(features[i])]
        all_meta[split]=sorted(active)
        for f in sorted({folds.get(i,-1) for i in active}):
            targets=[i for i in active if folds.get(i,-1)==f]
            pool=sorted(i for i in bank if folds[i]!=f)
            vec=retrieval_vectors(rows,pool,targets)
            for n,batch in enumerate(partition(targets,features,group)):
                for arm in ARMS:
                    shots=choose(batch,pool,vec,bank,group,arm!='nearest')
                    if set(batch)&set(shots) or {group[i] for i in batch}&{group[j] for j in shots}:
                        raise ValueError('Shared scenario')
                    msg,schema=render(prompt,rows,batch,shots,bank,arm=='evidence')
                    key=f'{split}-{f}-{n:03}-{arm}'
                    meta=dict(arm=arm,split=split,fold=f,targets=batch,shots=shots,sha256=digest(msg))
                    jobs[key]=(meta,msg,schema)
    info=dict(run_id=RUN,model='gpt-6.2-astra',options=cli.OPTIONS,fields=FIELDS,
              source={p.name:cli.digest(p.read_bytes()) for p in [Path(__file__),PROMPT,FIXED,OUT/'protocol.md']},
              active=all_meta,bank_sha256=digest(encoded(bank)),jobs={k:v[0] for k,v in jobs.items()})
    freeze(OUT/'requests.json',info)
    return jobs,rows

def parse(output,meta,rows):
    batch=meta['targets']
    if set(output)!={'slot'+str(j) for j in range(len(batch))}:
        raise ValueError('Wrong slots')
    result=[]
    for j,i in enumerate(batch):
        raw=output['slot'+str(j)]
        if raw.keys()!=FIELDS.keys():
            raise ValueError('Wrong schema')
        row={'example_id':i}
        for field,stem in [(DOM,'domain'),(DRV,'driver')]:
            labels=[raw[stem]]
            other=raw[stem+'2']
            if other!='none':
                labels.append(other)
            row[field]=sorted(labels)
            validate_prediction({field:row[field]},'task2a' if field==DOM else 'task2b')
        quote=' '.join(raw['quote'].split())
        row['quote_found']=bool(quote) and any(quote in ' '.join(s.split()) for s in trajectory(rows[i]).values())
        result.append(row)
    return result

def execute(key,job,rows):
    meta,msg,schema=job
    local=LOCAL/(key+'.json')
    target=OUT/'votes'/(key+'.json')
    if local.exists():
        record=json.loads(local.read_text())
        if record['sha256']!=meta['sha256']:
            raise ValueError('Stale response')
        votes=parse(record['output'],meta,rows)
    else:
        for attempt in range(3):
            if cli.ABORT.is_set():
                raise RuntimeError('Stopped after an unexpected tool event')
            record={'sha256':meta['sha256']}
            try:
                record['output']=cli.call(msg,record,output_schema=schema)
                votes=parse(record['output'],meta,rows)
            except (ValueError,RuntimeError,subprocess.TimeoutExpired) as e:
                error=str(e)[:200]
                print(key,'invalid attempt',attempt+1,error,flush=True)
                if attempt==2 or any(w in error.lower() for w in ('usage limit','quota','unauthorized','not supported')):
                    cli.ABORT.set()
                    raise
                time.sleep(3+attempt*4)
            else:
                freeze(local,record)
                break
    freeze(target,dict(sha256=meta['sha256'],votes=votes,usage=record['usage'],item_types=record['item_types']))
    return sum(v['quote_found'] for v in votes),len(votes)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--run',choices=['tune','gate','dev','all'])
    p.add_argument('--workers',type=int,default=4)
    p.add_argument('--limit',type=int)
    p.add_argument('--arms',nargs='+',choices=ARMS,default=ARMS)
    args=p.parse_args()
    jobs,rows=prepare()
    print('Batches',len(jobs),'Targets',collections.Counter([j[0]['split'] for j in jobs.values() for _ in j[0]['targets'] if j[0]['arm']=='pairs']),flush=True)
    if not args.run:
        return
    freeze(OUT/'runtime.json',dict(version=version(),options=cli.OPTIONS))
    keys=[k for k,(m,_,_) in sorted(jobs.items()) if (args.run in ('all',m['split']) and m['arm'] in args.arms and not (OUT/'votes'/(k+'.json')).exists())]
    random.Random(731).shuffle(keys)
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        tasks={pool.submit(execute,k,jobs[k],rows):k for k in keys[:args.limit]}
        for n,f in enumerate(concurrent.futures.as_completed(tasks),1):
            print(n,len(tasks),tasks[f],f.result(),flush=True)
if __name__=='__main__':
    main()
