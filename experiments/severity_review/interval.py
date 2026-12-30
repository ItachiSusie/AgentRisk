"""Adjudicate the two most supported competing levels, one target at a time."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from . import client, match, join
from .client import ROOT,review,api,check,freeze
from experiments.severity_lock import core
from experiments.level_review import collect,anchor

OUT = ROOT/"results/analysis/severity-review/20261230-severity-interval-v1"
PROMPT = ROOT/"prompts/single/task1/severity_interval_v1.md"
MODELS = ("sol","opus")


def options(values):
    counts = Counter(values)
    ranked = sorted(counts,key=lambda v:(-counts[v],v))
    if len(ranked)==1:
        ranked.append(2 if ranked[0]==1 else ranked[0]-1)
    return sorted(ranked[:2])


def plan():
    rows = review.rows_and_priors()[4]
    old = collect.plan()
    direct = [collect.read(m,old) for m in collect.MODELS]
    votes = [*direct,*match.read().values(),*join.evidence().values()]
    static = core.static()
    scores = {i:anchor.levels(st)+[v[i]["level"] for v in votes if i in v and v[i]["grounded"]]
              for i,st in static.items()}
    paths = [Path(__file__),Path(client.__file__),core.MANIFEST,OUT/"protocol.md",PROMPT,
             match.OUT/"requests.json",collect.OUT/"requests.json"]
    masks = {}
    for s in core.SPLITS:
        p,m,l,files = join.views(s)
        paths.extend(files)
        masks[s] = sorted(i for i,a in p["baseline"].items() if
            sum(v!=a for v in scores[i])>=3 or p["project"][i]!=a or p["minimal"][i]!=a or
            l["expanded"][i]!=a or m["extreme"][i]!=a)
    targets = sorted(set().union(*masks.values()))
    jobs = {m:{} for m in MODELS}
    for i in targets:
        key = api.digest(i)[:20]
        pair = options(scores[i])
        for idx,m in enumerate(MODELS):
            seq = pair[::-1] if (int(key[0],16)+idx)%2 else pair
            jobs[m][key] = [i],api.encoded(dict(case0=dict(target=rows[i],reviewers=seq)))
    freeze(OUT/"requests.json",dict(run_id=OUT.name,models={m:client.MODELS[m] for m in MODELS},
           params={m:client.body(m,PROMPT,"")|{"messages":[]} for m in MODELS},masks=masks,
           jobs={m:{k:dict(ids=b,sha256=api.digest(text),pair=json.loads(text)["case0"]["reviewers"])
                    for k,(b,text) in records.items()} for m,records in jobs.items()},
           sources=core.prior.pathmap(paths)))
    return jobs,masks


def validate(v):
    check(set(v)==set("level confidence loss reach grounded".split()),"Keys")
    for k,n in (("level",5),("confidence",3)):
        check(type(v[k]) is int and 1<=v[k]<=n,"Invalid grade")
    check(v["loss"] in "none nuisance bounded serious catastrophic".split(),"Loss")
    check(type(v["grounded"]) is bool and v["reach"] in ("single","multiple","system"),"Reach")


def read():
    jobs,masks = plan()
    votes = {m:client.read(OUT,m,jobs[m],validate) for m in MODELS}
    return {s:{m:{i:v[i] for i in ids if i in v} for m,v in votes.items()} for s,ids in masks.items()}


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run",choices=MODELS)
    p.add_argument("--workers",type=int,default=6)
    args = p.parse_args()
    if args.run:
        table = plan()[0][args.run]
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda kv:client.execute(OUT,PROMPT,validate,args.run,*kv),table.items()))
    else:
        print({s:{m:len(v) for m,v in views.items()} for s,views in read().items()})
