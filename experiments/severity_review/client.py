"""Typed model opinions over blinded trajectories. Store no raw messages or quotes."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from pathlib import Path
from urllib.error import HTTPError
import json
import re
import time
from experiments.model_family import run as remote
from experiments.level_review import collect
from experiments.severity_lock.core import ROOT,review,check,freeze,prior

api = remote.api
MODELS = dict(neon="gcp/google/gemini-4-neon",terra="azure/openai/gpt-6.1-terra",
              deep="nvidia/deepseek-ai/deepseek-v4-pro",kimi=review.MODEL,
              opus=collect.MODELS["nv"][1],sol="azure/openai/gpt-6.1-sol")


def body(name,prompt,msg):
    if name=="kimi":
        return review.body(prompt,msg)
    opts = dict(max_tokens=4096)
    if name in ("terra","sol"):
        opts = dict(reasoning_effort="medium",max_completion_tokens=6144)
    elif name=="deep":
        opts.update(temperature=0,chat_template_kwargs={"enable_thinking":False})
    return dict(model=MODELS[name],messages=[dict(role="system",content=prompt.read_text()),
                dict(role="user",content=msg)],**opts)


def plan(out,prompt,models,jobs,paths,**meta):
    files = [Path(__file__),Path(remote.__file__),Path(review.__file__),Path(collect.__file__),
             prompt,out/"protocol.md",*paths]
    freeze(out/"requests.json",dict(run_id=out.name,models={m:MODELS[m] for m in models},
           params={m:body(m,prompt,"")|{"messages":[]} for m in models},
           jobs={k:dict(ids=batch,sha256=api.digest(msg)) for k,(batch,msg) in jobs.items()},
           sources=prior.pathmap(files),**meta))
    return jobs


def parse(batch,msg,text,validate):
    cases = json.loads(msg)
    data = json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",text.strip(),flags=re.I),
                      object_pairs_hook=remote.unique)
    check(isinstance(data,dict) and len(batch)==len(cases) and data.keys()==cases.keys(),"Bad cases")
    result = {}
    for j,i in enumerate(batch):
        key = f"case{j}"
        v = data[key]
        check(type(v) is dict and "basis" in v and "grounded" not in v,"Bad response")
        target = cases[key].get("target",cases[key])
        v["grounded"] = review.grounded(v.pop("basis"),target)
        validate(v)
        result[i] = v
    return result


def execute(out,prompt,validate,name,key,job):
    batch,msg = job
    dest = out/name/"votes"/(key+".json")
    if dest.exists():
        obj = json.loads(dest.read_text())
        check(obj["model"]==MODELS[name] and obj["sha256"]==api.digest(msg),"Stale record")
        return
    attempts = []
    for t in range(4):
        start = time.monotonic()
        try:
            r = remote.send(remote.OR if name=="kimi" else remote.NV,body(name,prompt,msg))
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (TimeoutError,OSError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            status,votes = collect.classify(MODELS[name],batch,msg,r,lambda b,m,t:parse(b,m,t,validate))
            usage = {k:(r.get("usage") or {}).get(k) for k in ("prompt_tokens","completion_tokens","cost")}
            attempts.append(dict(seconds=round(time.monotonic()-start,2),**usage))
            freeze(dest,dict(model=MODELS[name],sha256=api.digest(msg),votes=votes,status=status,attempts=attempts))
            print(name,key,status,len(votes),attempts[-1]["seconds"],flush=True)
            return
        time.sleep(2**(t+1))
    raise RuntimeError("Transport failure in "+key)


def read(out,name,jobs,validate):
    data,status,usage = {},{},Counter()
    for k,(ids,msg) in jobs.items():
        obj = json.loads((out/name/"votes"/(k+".json")).read_text())
        check(obj["model"]==MODELS[name] and obj["sha256"]==api.digest(msg),"Wrong source")
        check(obj["status"] in ("ok","incomplete","refused","invalid"),"Bad status")
        check(obj["votes"].keys()==(set(ids) if obj["status"]=="ok" else set()),"Incomplete response")
        check(set(ids).isdisjoint(status),"Repeated target")
        for v in obj["votes"].values():
            validate(v)
        data.update(obj["votes"])
        status.update(dict.fromkeys(ids,obj["status"]))
        for k in ("prompt_tokens","completion_tokens"):
            usage[k] += obj["attempts"][-1].get(k) or 0
    freeze(out/name/"coverage.json",dict(n=len(status),valid=len(data),statuses=status,batches=len(jobs),usage=usage))
    return data


def cli(module):
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--run",choices=module.MODELS)
    p.add_argument("--limit",type=int)
    p.add_argument("--workers",type=int,default=5)
    args = p.parse_args()
    jobs = module.plan()
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda kv:execute(module.OUT,module.PROMPT,module.validate,args.run,*kv),
                          list(jobs.items())[:args.limit]))
    else:
        print({m:len(read(module.OUT,m,jobs,module.validate)) for m in module.MODELS})
