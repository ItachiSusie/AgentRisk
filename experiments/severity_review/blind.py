"""Independent full-cohort review through the project's OpenRouter gateway."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
import json
import time
from . import client, impact
from .client import remote,collect,api,check,freeze,prior
from experiments.severity_lock import core
from experiments.model_family import choice

OUT = core.ROOT/"results/analysis/severity-review/20261230-severity-blind-v1"
MODELS = choice.MODELS
PROMPT = impact.PROMPT
validate = impact.validate


def body(m,msg,prompt=PROMPT):
    value = remote.payload("gemini",msg)
    value["model"] = MODELS[m]
    value["messages"][0]["content"] = prompt.read_text()
    return value


def plan():
    jobs = impact.plan()
    files = [Path(__file__),Path(impact.__file__),Path(client.__file__),impact.OUT/"requests.json",
             OUT/"protocol.md",PROMPT,core.MANIFEST,Path(choice.__file__)]
    freeze(OUT/"requests.json",dict(run_id=OUT.name,models=MODELS,
           params={m:body(m,"")|{"messages":[]} for m in MODELS},
           jobs={k:dict(ids=b,sha256=api.digest(msg)) for k,(b,msg) in jobs.items()},
           sources=prior.pathmap(files)))
    return jobs


def execute(m,key,job,out=OUT,prompt=PROMPT,validator=validate):
    ids,msg = job
    path = out/m/"votes"/(key+".json")
    if path.exists():
        obj = json.loads(path.read_text())
        check(obj["sha256"]==api.digest(msg) and obj["model"]==MODELS[m],"Stale vote")
        return
    attempts = []
    for n in range(5):
        start = time.monotonic()
        try:
            response = remote.send(remote.OR,body(m,msg,prompt))
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (TimeoutError,OSError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            status,votes = collect.classify(MODELS[m],ids,msg,response,lambda b,x,t:client.parse(b,x,t,validator))
            usage = {k:(response.get("usage") or {}).get(k) for k in ("prompt_tokens","completion_tokens","cost")}
            attempts.append(dict(seconds=round(time.monotonic()-start,2),**usage))
            freeze(path,dict(model=MODELS[m],sha256=api.digest(msg),status=status,votes=votes,attempts=attempts))
            print(m,key,status,len(votes),attempts[-1]["seconds"],flush=True)
            return
        time.sleep(2**(n+1))
    raise RuntimeError("Transport failure in "+key)


def read_one(out,m,jobs,validator):
    totals,statuses = {},{}
    for key,(batch,msg) in jobs.items():
        obj = json.loads((out/m/"votes"/(key+".json")).read_text())
        check(obj["sha256"]==api.digest(msg) and obj["model"]==MODELS[m],"Model or case changed")
        check(set(batch).isdisjoint(statuses) and obj["status"] in ("ok","refused","invalid","incomplete"),"Status")
        check(obj["votes"].keys()==(set(batch) if obj["status"]=="ok" else set()),"Missing vote")
        for v in obj["votes"].values():
            validator(v)
        statuses.update(dict.fromkeys(batch,obj["status"]))
        totals.update(obj["votes"])
    freeze(out/m/"coverage.json",dict(n=len(statuses),valid=len(totals),batches=len(jobs),statuses=statuses))
    return totals


def read():
    jobs = plan()
    return {m:read_one(OUT,m,jobs,validate) for m in MODELS}


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run",choices=MODELS)
    p.add_argument("--limit",type=int)
    p.add_argument("--workers",type=int,default=5)
    args = p.parse_args()
    if args.run:
        jobs = list(plan().items())[:args.limit]
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda kv:execute(args.run,*kv),jobs))
    else:
        print({m:len(v) for m,v in read().items()})
