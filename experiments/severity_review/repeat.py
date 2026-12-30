"""Retest potential primary changes singly. Keep same examples and eligibility masks."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
from . import client,frontier,minor,match
from .join import ROOT,core,check,freeze

OUT = ROOT/"results/analysis/severity-review/20261230-severity-repeat-v1"
PREFIX = "severity-repeat"
CHANNELS = {f"{module.__name__.split('.')[-1]}_{m}":(module,m)
            for module in (match,minor) for m in module.MODELS}


def plan():
    scopes = {}
    paths = [Path(__file__),OUT/"protocol.md",core.MANIFEST,frontier.OUT/"sources.json"]
    for s in core.SPLITS:
        src = frontier.OUT/s/"levels.json"
        panel = json.loads(src.read_text())
        paths.append(src)
        scopes[s] = sorted(i for i,old in panel["baseline"].items()
                           if any(panel[k][i]!=old for k in ("candidate","matched_high","extreme")))
    chosen = set().union(*scopes.values())
    tables = {m:m.plan() for m in (match,minor)}
    jobs = {}
    for name,(module,m) in CHANNELS.items():
        coverage = module.OUT/m/"coverage.json"
        paths.extend([coverage,module.PROMPT,module.OUT/"requests.json"])
        status = json.loads(coverage.read_text())["statuses"]
        jobs[name] = {}
        for ids,msg in tables[module].values():
            for j,i in enumerate(ids):
                if i in chosen and status[i]=="ok":
                    case = json.loads(msg)[f"case{j}"]
                    jobs[name][client.api.digest(i)[:20]] = [i],client.api.encoded(dict(case0=case))
    freeze(OUT/"requests.json",dict(run_id=OUT.name,masks=scopes,
           models={k:client.MODELS[m] for k,(_,m) in CHANNELS.items()},
           jobs={name:{k:dict(ids=b,sha256=client.api.digest(text)) for k,(b,text) in table.items()}
                 for name,table in jobs.items()},sources=core.prior.pathmap(paths)))
    return jobs,scopes


def execute(name,key,job):
    module,m = CHANNELS[name]
    client.execute(OUT/name,module.PROMPT,module.validate,m,key,job)


def read():
    jobs,masks = plan()
    tables = {match:{},minor:{}}
    for n,(mod,m) in CHANNELS.items():
        votes = client.read(OUT/n,m,jobs[n],mod.validate)
        if mod==match:
            for ids,text in jobs[n].values():
                if ids[0] in votes:
                    v = votes[ids[0]]
                    x = json.loads(text)["case0"]["references"][v["similar"]]["level"]
                    v["consistent"] = v["relative"]==("lower" if v["level"]<x else
                                                       "higher" if v["level"]>x else "same")
        tables[mod][m] = votes
    return tables[match],tables[minor],masks


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run",action="store_true")
    args = p.parse_args()
    if args.run:
        tasks = [(n,k,v) for n,t in plan()[0].items() for k,v in t.items()]
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(lambda item:execute(*item),tasks))
    else:
        print({k:len(v) for k,v in read()[2].items()})
