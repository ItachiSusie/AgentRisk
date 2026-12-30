"""Independent, label-blind comparison groups within each partition."""
from collections import defaultdict,Counter
from concurrent.futures import ThreadPoolExecutor
import argparse
from pathlib import Path
from . import harm
from .harm import ROOT,client,review,core,check

OUT = ROOT/"results/analysis/upgrade-review/20261230-upgrade-rank-v1"
PROMPT = ROOT/"prompts/single/task1/upgrade_rank_v1.md"
MODELS = ("kimi","sol")
SEEDS = ("one","two","three")


def batches(ids,groups,seed):
    digest = client.api.digest
    key = lambda i:digest(seed+"|"+i)
    scenarios = defaultdict(list)
    for i in sorted(ids,key=key):
        scenarios[groups[i]["scenario_group"]].append(i)
    n = max((len(ids)+5)//6,max(map(len,scenarios.values())))
    result = [[] for _ in range(n)]
    for label,items in sorted(scenarios.items(),key=lambda t:(-len(t[1]),key(t[0]))):
        order = sorted(range(n),key=lambda j:(len(result[j]),key(str(j)+label)))
        for i,j in zip(items,order):
            result[j].append(i)
    for row in result:
        check(0<len(row)<=6 and len({groups[i]["scenario_group"] for i in row})==len(row),
              "Overlapping scenarios")
        yield sorted(row,key=key)


def plan():
    core.verify()
    _,groups,folds,_,rows,_ = review.rows_and_priors()
    scopes = harm.masks()
    ids = sorted(set().union(*scopes.values()))
    by_fold = defaultdict(list)
    for i in ids:
        by_fold[folds.get(i,-1)].append(i)
    jobs = {}
    for seed in SEEDS:
        table = {}
        for f,targets in sorted(by_fold.items()):
            for n,batch in enumerate(batches(targets,groups,seed)):
                msg = client.api.encoded({f"case{idx}":rows[i] for idx,i in enumerate(batch)})
                table[f"{seed}-{f}-{n}"] = batch,msg
        check(sorted(i for b,_ in table.values() for i in b)==ids,"Target coverage")
        jobs[seed] = table
    paths = [Path(__file__),Path(harm.__file__),core.MANIFEST,Path(client.__file__),
             OUT/"protocol.md",PROMPT,Path(review.__file__)]
    core.freeze(OUT/"requests.json",dict(run_id=OUT.name,masks=scopes,
         models={m:client.MODELS[m] for m in MODELS},sources=core.prior.pathmap(paths),
         jobs={s:{k:dict(ids=b,sha256=client.api.digest(msg)) for k,(b,msg) in table.items()}
               for s,table in jobs.items()}))
    return jobs


def validate(v):
    check(set(v)=={"first","high","clear","grounded"} and all(type(x) is bool for x in v.values()),
          "Bad relative response")


def read():
    jobs = plan()
    result = {m:defaultdict(list) for m in MODELS}
    for seed,table in jobs.items():
        for m in MODELS:
            records = client.read(OUT/seed,m,table,validate)
            for batch,msg in table.values():
                if len(batch)<2 or not all(i in records for i in batch):
                    continue
                if sum(records[i]["first"] for i in batch)!=1:
                    continue
                for i in batch:
                    if records[i]["grounded"]:
                        result[m][i].append(records[i])
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run",choices=MODELS)
    parser.add_argument("--workers",type=int,default=6)
    args = parser.parse_args()
    if args.run:
        tasks = [(s,k,v) for s,j in plan().items() for k,v in j.items()]
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda t:client.execute(OUT/t[0],PROMPT,validate,args.run,t[1],t[2]),tasks))
    else:
        print({m:Counter(map(len,v.values())) for m,v in read().items()})
