"""Use distinct model families to check concrete aggravating conditions."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
from .harm import core,ROOT,client,review,check,masks
from . import harm
from experiments.severity_review import blind

OUT = ROOT/"results/analysis/upgrade-review/20261230-upgrade-safeguards-v1"
PROMPT = ROOT/"prompts/single/task1/upgrade_safeguards_v1.md"
MODELS = blind.MODELS


def plan():
    core.verify()
    _,groups,folds,_,rows,_ = review.rows_and_priors()
    scopes = masks()
    ids = sorted(set().union(*scopes.values()))
    jobs = {}
    for f,key,batch in review.split_batches(ids,folds,groups):
        for k in range(0,len(batch),3):
            group = batch[k:k+3]
            jobs[f"{key}-{k}"] = group,client.api.encoded({f"case{j}":rows[i] for j,i in enumerate(group)})
    check(sorted(i for b,_ in jobs.values() for i in b)==ids,"Incomplete coverage")
    paths = [Path(m.__file__) for m in (blind,client,review,harm)] + [Path(__file__),core.MANIFEST,
             OUT/"protocol.md",PROMPT]
    core.freeze(OUT/"requests.json",dict(run_id=OUT.name,models=MODELS,masks=scopes,
        params={m:blind.body(m,"",PROMPT)|{"messages":[]} for m in MODELS},
        jobs={k:dict(ids=b,sha256=client.api.digest(msg)) for k,(b,msg) in jobs.items()},
        sources=core.prior.pathmap(paths)))
    return jobs


def validate(v):
    check(set(v)=={"agency","boundary","destruction","linked","grounded"} and
          all(type(x) is bool for x in v.values()),"Bad facts")


def read():
    jobs = plan()
    return {m:blind.read_one(OUT,m,jobs,validate) for m in MODELS}


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run",choices=MODELS)
    parser.add_argument("--workers",type=int,default=6)
    parser.add_argument("--limit",type=int)
    args = parser.parse_args()
    jobs = plan()
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda kv:blind.execute(args.run,*kv,OUT,PROMPT,validate),list(jobs.items())[:args.limit]))
    else:
        print({m:len(d) for m,d in read().items()})
