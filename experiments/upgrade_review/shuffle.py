"""Position sensitivity of the final group-rank short list, with no labels in the requests."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import rank,ranked
from .harm import core,ROOT,check,client
from experiments.severity_review.release import read

OUT = ROOT/"results/analysis/upgrade-review/20261230-upgrade-shuffle-v1"
PROMPT = rank.PROMPT
MODELS = rank.MODELS


def plan():
    original = rank.plan()
    paths = [core.MANIFEST,Path(__file__),Path(rank.__file__),PROMPT,OUT/"protocol.md",
             rank.OUT/"sources.json",rank.OUT/"requests.json",Path(client.__file__)]
    masks = {}
    for s in core.SPLITS:
        path = ranked.OUT/s/"levels.json"
        paths.append(path)
        table = read(path)
        masks[s] = sorted(i for i,v in table["baseline"].items() if table["candidate"][i]!=v)
    selected = set().union(*masks.values())
    jobs = {}
    rows = core.review.rows_and_priors()[4]
    for seed,group in original.items():
        table = {}
        for k,(ids,_) in group.items():
            if selected.intersection(ids):
                order = ids[::-1]
                table[k] = order,client.api.encoded({f"case{j}":rows[i] for j,i in enumerate(order)})
        check(selected<={i for batch,msg in table.values() for i in batch},"Missing target")
        jobs[seed] = table
    core.freeze(OUT/"requests.json",dict(run_id=OUT.name,masks=masks,
        models={m:client.MODELS[m] for m in MODELS},sources=core.prior.pathmap(paths),
        jobs={s:{k:dict(ids=b,sha256=client.api.digest(msg)) for k,(b,msg) in table.items()}
              for s,table in jobs.items()}))
    return jobs


def read_votes():
    jobs = plan()
    votes = {m:defaultdict(list) for m in MODELS}
    for seed,table in jobs.items():
        for m in MODELS:
            records = client.read(OUT/seed,m,table,rank.validate)
            for ids,_ in table.values():
                if len(ids)<2 or not all(i in records for i in ids):
                    continue
                if sum(records[i]["first"] for i in ids)!=1:
                    continue
                for i in ids:
                    if records[i]["grounded"]:
                        votes[m][i].append(records[i])
    return votes


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run",choices=MODELS)
    parser.add_argument("--workers",type=int,default=5)
    args = parser.parse_args()
    if args.run:
        tasks = [(s,k,v) for s,table in plan().items() for k,v in table.items()]
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda t:client.execute(OUT/t[0],PROMPT,rank.validate,args.run,t[1],t[2]),tasks))
    else:
        print({m:len(t) for m,t in read_votes().items()})
