"""Retest the edited examples singly, using the original fit data for every fold."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from threadpoolctl import threadpool_limits
from . import collect, independent, impact, join, compare, anchor, calibrate
from .collect import core, check, freeze, api, review

OUT = collect.OUT.parent/"20261230-level-repeat-v1"
BRANCH = "corroborated"


def plan():
    src = collect.plan()
    original = {m:collect.read(m,src) for m in collect.MODELS}
    rows = review.rows_and_priors()[4]
    selected = {}
    paths = [Path(__file__),OUT/"protocol.md",collect.OUT/"decision.json",anchor.OUT/"decision.json",
             join.OUT/"decision.json",collect.PROMPT,calibrate.OUT/"decision.json",Path(compare.__file__)]
    for s in core.SPLITS:
        path = join.OUT/s/"levels.json"
        data = json.loads(path.read_text())
        selected[s] = {i:v for i,v in data[BRANCH].items() if data["baseline"][i]!=v}
        paths.append(path)
    targets = sorted(set().union(*(d.keys() for d in selected.values())))
    jobs = {m:{f"case-{n:03}": ([i],api.encoded(dict(case0=rows[i]))) for n,i in enumerate(targets) if i in votes}
            for m,votes in original.items()}
    freeze(OUT/"requests.json",dict(run_id=OUT.name, branch=BRANCH, selected=selected,
           jobs={m:{k:dict(ids=b,sha256=api.digest(msg)) for k,(b,msg) in table.items()} for m,table in jobs.items()},
           inputs=core.prior.pathmap(paths)))
    return jobs,selected,original


def prepare():
    jobs,selected,original = plan()
    new = {m:collect.read(m,table,OUT) for m,table in jobs.items()}
    examples = anchor.plan()
    k,n = (anchor.read(m,examples) for m in ("kimi","nv56"))
    fixed,groups,folds = review.cohorts()
    raw = core.lock.indexed(core.ROOT/"data/raw/train.jsonl")
    x = core.static()
    def views(opinions,i):
        return {m:d.get(i) for m,d in opinions.items()}
    template = {i:list(calibrate.samples(row,views(original,i),"both")) for i,row in x.items()}
    trials,assessments = {},{}
    for s in core.SPLITS:
        old = core.baseline(s)
        origins = independent.load_views(s,old)
        arms = {key:old.copy() for key in ("baseline","candidate","before","single")}
        assertions = {}
        for pool,target in calibrate.partitions(s,selected[s],fixed["train"],folds,groups):
            data = template.copy()
            for i in target:
                data[i] = list(calibrate.samples(x[i],views(new,i),"both"))
            with threadpool_limits(limits=1):
                logit = calibrate.infer(data,pool,target,raw)
            for i,p in zip(target,logit):
                fresh = views(new,i)
                v = {name:src[i] for name,src in origins.items()}
                current = old[i]
                kr,nr = fresh["kimi"],fresh["nv"]
                a = impact.variants(current,x[i],kr,nr)
                v.update(impact_wide=a["wide"],impact_extreme=a["extreme"])
                v["anchor_lower"] = compare.opinions(current,x[i],k.get(i),n.get(i),kr,nr)["lower"]
                v["cal_candidate"] = calibrate.variants(current,dict.fromkeys(calibrate.CONFIG,p),fresh)["candidate"]
                verdict = join.score(current,v)[BRANCH]
                chosen = selected[s][i]
                arms["before"][i] = chosen
                arms["single"][i] = verdict
                if verdict==chosen:
                    arms["candidate"][i] = chosen
                assertions[i] = dict(before=chosen,after=verdict, same=chosen==verdict,
                    changed_grade={m:original[m].get(i,{}).get("level")!=new[m].get(i,{}).get("level") for m in original})
        trials[s] = arms
        assessments[s] = assertions
    paths = [OUT/"requests.json", *sorted(OUT.glob("*/votes/*.json"))]
    freeze(OUT/"decision.json",dict(inputs=core.prior.pathmap(paths),changes=assessments))
    return trials


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run",action="store_true")
    args = parser.parse_args()
    if args.run:
        jobs,_,_ = plan()
        print({m:len(d) for m,d in jobs.items()})
        items = [(m,k,j) for m,d in jobs.items() for k,j in d.items()]
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda item: collect.execute(*item,out=OUT),items))
    core.evaluate(OUT,"level-repeat",prepare())
