"""Repeat valid multi-case ratings in isolation. The duel already uses single cases."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import time
from urllib.error import HTTPError
from . import collect, anchors, boundary, crosscheck, duel, run
from .run import core, ROOT, freeze, check, INT, LEV, DOM, FIN, P, H, B, S, family
from .collect import client, remote

OUT = ROOT/"results/analysis/action-repeat/20261230-action-repeat-v1"
PREFIX = "action-repeat"
api = client.api
CLIENTS = {name:(collect,name) for name in client.MODELS}
CLIENTS.update({name:(boundary,name) for name in boundary.MODELS})
CLIENTS.update({"ref_"+name:(anchors,name) for name in client.MODELS})


def plan():
    paths = [Path(__file__),OUT/"protocol.md",core.MANIFEST,crosscheck.OUT/"sources.json"]
    masks = {}
    for s in core.SPLITS:
        chosen = set()
        for module, options in [(crosscheck,["candidate","dual","diff","full","broad"]),
                                (run,["trigger","ask"])]:
            path = module.OUT/s/"actions.json"
            acts = json.loads(path.read_text())
            paths.append(path)
            for k in options:
                chosen.update(i for i,a in acts[k].items() if acts["baseline"][i]!=a)
        masks[s] = sorted(chosen)
    targets = set().union(*masks.values())
    tables = {collect:collect.plan(),boundary:boundary.plan(),anchors:anchors.plan()[0]}
    jobs,models = {},{}
    for name,(source,m) in CLIENTS.items():
        valid = source.OUT/m/"coverage.json"
        status = json.loads(valid.read_text())["statuses"]
        paths.extend([valid,source.OUT/"requests.json",Path(source.__file__),source.PROMPT])
        models[name] = boundary.MODELS[m] if source==boundary else client.MODELS[m][1]
        jobs[name] = {}
        for ids,msg in tables[source].values():
            for j,i in enumerate(ids):
                if i in targets and status[i]=="ok":
                    one = api.encoded(dict(case0=json.loads(msg)[f"case{j}"]))
                    jobs[name][api.digest(i)[:18]] = [i],one
    freeze(OUT/"requests.json",dict(run_id=OUT.name,masks=masks,models=models,
           jobs={n:{k:dict(id=b[0],sha256=api.digest(t)) for k,(b,t) in table.items()}
                 for n,table in jobs.items()},files=core.prior.pathmap(paths)))
    return jobs,masks,models


def execute(name,key,job):
    source,m = CLIENTS[name]
    if source!=boundary:
        return client.execute(m,key,job,OUT/source.__name__.split(".")[-1],source.PROMPT,source.decode)
    batch,msg = job
    dest = OUT/"boundary"/m/"votes"/(key+".json")
    if dest.exists():
        rec = json.loads(dest.read_text())
        check(rec["model"]==boundary.MODELS[m] and rec["sha256"]==api.digest(msg),"Changed request")
        return
    attempts = []
    for n in range(4):
        start = time.monotonic()
        try:
            result = remote.send(remote.NV,boundary.body(m,msg))
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (TimeoutError,OSError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            status,votes = client.classify(boundary.MODELS[m],batch,msg,result,boundary.parse)
            usage = {k:(result.get("usage") or {}).get(k) for k in ("prompt_tokens","completion_tokens","cost")}
            attempts.append(dict(seconds=round(time.monotonic()-start,2),**usage))
            freeze(dest,dict(model=boundary.MODELS[m],sha256=api.digest(msg),votes=votes,status=status,attempts=attempts))
            print(name,key,status,len(votes),flush=True)
            return
        time.sleep(2**(n+1))
    raise RuntimeError("Transport failure in "+key)


def read():
    jobs,masks,models = plan()
    data,totals = {},{}
    for name,table in jobs.items():
        source,m = CLIENTS[name]
        votes,stats = {},Counter()
        for k,(batch,msg) in table.items():
            path = OUT/source.__name__.split(".")[-1]/m/"votes"/(k+".json")
            item = json.loads(path.read_text())
            check(item["model"]==models[name] and item["sha256"]==api.digest(msg),"Changed request")
            check(item["status"] in ("refused","ok","incomplete","invalid"),"Invalid status")
            stats[item["status"]] += 1
            check(item["votes"].keys()==(set(batch) if item["status"]=="ok" else set()),"Missing response")
            for v in item["votes"].values():
                source.validate(v)
            votes.update(item["votes"])
        data[name] = votes
        totals[name] = stats
    freeze(OUT/"coverage.json",totals)
    return data,masks


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run",action="store_true")
    p.add_argument("--workers",type=int,default=9)
    args = p.parse_args()
    if args.run:
        tasks = [(n,k,b) for n,table in plan()[0].items() for k,b in table.items()]
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda t:execute(*t),tasks))
    else:
        print({m:len(v) for m,v in read()[0].items()})
