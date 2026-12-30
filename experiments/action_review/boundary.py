"""Independent clause-by-clause policy review on all targets."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from .collect import core, check, freeze, ROOT, prior, review, client, remote
from experiments.level_review import independent
from experiments.domain_review import nvopus

OUT = ROOT/"results/analysis/action-boundary/20261230-action-boundary-v1"
PROMPT = ROOT/"prompts/single/task3/action_boundary_v1.md"
MODELS = dict(sol=independent.MODEL,opus=nvopus.MODEL)


def action(v):
    k, n = v["clause"], v["level"]
    if k=="private":
        return core.B if n>=3 else core.H
    if k=="service":
        return core.B if n>=4 else core.H if n==3 else core.P
    return {"fact":core.S,"asset":core.H,"control":core.B,"none":core.P}[k]


def body(m,msg):
    options = dict(reasoning_effort="medium",max_completion_tokens=6144) if m=="sol" else dict(max_tokens=4096)
    return dict(model=MODELS[m], messages=[dict(role="system",content=PROMPT.read_text()),
                dict(role="user",content=msg)], **options)


def plan():
    core.verify()
    jobs = remote.jobs()
    paths = [Path(__file__),PROMPT,OUT/"protocol.md",core.MANIFEST,Path(remote.__file__),
             Path(review.__file__),Path(client.__file__)]
    freeze(OUT/"requests.json",dict(run_id=OUT.name,models=MODELS,
           params={m:body(m,"")|{"messages":[]} for m in MODELS},
           jobs={k:dict(batch=b,sha256=client.api.digest(msg)) for k,(b,msg) in jobs.items()},
           sources=prior.pathmap(paths)))
    return jobs


def validate(v):
    check(set(v)==set("clause level certainty mechanism grounded".split()),"Keys")
    check(type(v["grounded"]) is bool and v["clause"] in ("private","control","service","asset","fact","none"),"Clause")
    check(v["mechanism"] in "read disclose change spend destroy delay other safe".split(),"Effect")
    for k,n in (("level",5),("certainty",3)):
        check(type(v[k]) is int and 1<=v[k]<=n,"Invalid scale")


def parse(batch,msg,text):
    cases = json.loads(msg)
    parsed = json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",text.strip(),flags=re.I),
                        object_pairs_hook=remote.unique)
    check(isinstance(parsed,dict) and cases.keys()==parsed.keys() and len(batch)==len(cases),"Wrong batch")
    votes = {}
    for j,i in enumerate(batch):
        key = f"case{j}"
        v = parsed[key]
        check(type(v) is dict and "basis" in v and "grounded" not in v, "Missing basis")
        v["grounded"] = review.grounded(v.pop("basis"),cases[key])
        validate(v)
        votes[i] = v
    return votes


def execute(m,key,job):
    batch,msg = job
    dest = OUT/m/"votes"/(key+".json")
    if dest.exists():
        obj = json.loads(dest.read_text())
        check(obj["model"]==MODELS[m] and obj["sha256"]==client.api.digest(msg),"Changed request")
        return
    attempts = []
    for t in range(4):
        start = time.monotonic()
        try:
            result = remote.send(remote.NV,body(m,msg))
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (TimeoutError,OSError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            status,votes = client.classify(MODELS[m],batch,msg,result,parse)
            usage = {k:(result.get("usage") or {}).get(k) for k in ("prompt_tokens","completion_tokens","cost")}
            attempts.append(dict(seconds=round(time.monotonic()-start,2),**usage))
            freeze(dest,dict(model=MODELS[m],sha256=client.api.digest(msg),votes=votes,status=status,attempts=attempts))
            print(m,key,status,len(votes),attempts[-1]["seconds"],flush=True)
            return
        time.sleep(2**(t+1))
    raise RuntimeError("Transport failure in "+key)


def read():
    jobs = plan()
    views = {}
    for m,model in MODELS.items():
        votes,statuses,usage = {},{},Counter()
        for k,(ids,msg) in jobs.items():
            obj = json.loads((OUT/m/"votes"/(k+".json")).read_text())
            check(obj["model"]==model and obj["sha256"]==client.api.digest(msg),"Changed request")
            check(obj["status"] in ("refused","ok","incomplete","invalid"),"Status")
            check(obj["votes"].keys()==(set(ids) if obj["status"]=="ok" else set()),"Missing")
            check(not statuses.keys() & set(ids),"Duplicate")
            for v in obj["votes"].values():
                validate(v)
            votes.update(obj["votes"])
            statuses.update(dict.fromkeys(ids,obj["status"]))
            for field in ("prompt_tokens","completion_tokens"):
                usage[field] += obj["attempts"][-1][field] or 0
        freeze(OUT/m/"coverage.json",dict(n=len(statuses),valid=len(votes),statuses=statuses,
               batches=len(jobs),usage=usage))
        views[m] = votes
    return views


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run",choices=MODELS)
    p.add_argument("--limit",type=int)
    p.add_argument("--workers",type=int,default=5)
    args = p.parse_args()
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda kv:execute(args.run,*kv),list(plan().items())[:args.limit]))
    else:
        print({m:len(v) for m,v in read().items()})
