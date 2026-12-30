"""Exact-model collection with explicit abstentions, preserving the original prompt."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import sys
import time
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.domain_review import run
from experiments.domain_review.run import api,check,freeze,remote,core,MODEL

RUN="20261230-domain-facts-v2"
OUT=run.OUT.parent/RUN


def plan():
    table=run.plan()
    originals=sorted((run.OUT/"votes").glob("*.json"))
    freeze(OUT/"requests.json",dict(run_id=RUN,model=MODEL,source=run.RUN,imported=[p.stem for p in originals],
           files=core.pathmap([Path(__file__),OUT/"protocol.md",run.OUT/"requests.json",*originals])))
    return table


def classify(batch,msg,res):
    if res.get("model")!=MODEL:
        return "model_mismatch", {}
    choice=res["choices"][0]
    if choice["message"].get("refusal") or choice.get("finish_reason") in ("content_filter","safety"):
        return "refused",{}
    if choice.get("finish_reason")!="stop":
        return "incomplete",{}
    try:
        return "ok",run.decode(batch,msg,choice["message"].get("content") or "")
    except (ValueError,TypeError,IndexError,KeyError):
        return "invalid", {}


def execute(k,item):
    batch,msg=item
    path=OUT/"votes"/(k+".json")
    if path.exists():
        return
    original=run.OUT/"votes"/path.name
    if original.exists():
        obj=json.loads(original.read_text())
        check(obj["model"]==MODEL and obj["sha256"]==api.digest(msg),"Changed source")
        freeze(path,dict(obj,status="ok",imported=True))
        return
    attempts=[]
    for t in range(3):
        start=time.monotonic()
        try:
            res=remote.send(remote.OR,run.body(msg))
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (TimeoutError, OSError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            usage={key:(res.get("usage") or {}).get(key) for key in ("prompt_tokens","completion_tokens","cost")}
            status,votes=classify(batch,msg,res)
            attempts.append(dict(seconds=round(time.monotonic()-start,2),status=status,**usage))
            freeze(path,dict(sha256=api.digest(msg),model=res.get("model"),status=status,
                             imported=False,votes=votes,attempts=attempts))
            print(k,status,res.get("model"),attempts[-1]["seconds"],flush=True)
            return
        time.sleep(2**(t+1))
    raise RuntimeError("Transport failure in "+k)


def read():
    data={}
    statuses={}
    amounts=[]
    for k,(batch,msg) in plan().items():
        obj=json.loads((OUT/"votes"/(k+".json")).read_text())
        check(obj["sha256"]==api.digest(msg),"Wrong request")
        if obj["status"]=="ok":
            check(obj["model"]==MODEL and obj["votes"].keys()==set(batch),"Wrong model or coverage")
            for value in obj["votes"].values():
                run.validate(value)
        else:
            check(not obj["votes"],"Invalid abstention")
        check(not statuses.keys() & set(batch),"Duplicate target")
        statuses.update({i:obj["status"] for i in batch})
        data.update(obj["votes"])
        amounts.extend(a for a in obj["attempts"] if "prompt_tokens" in a)
    freeze(OUT/"coverage.json",dict(statuses=statuses,scored=len(data),responses=len(amounts),
           prompt_tokens=sum(a["prompt_tokens"] or 0 for a in amounts),
           completion_tokens=sum(a["completion_tokens"] or 0 for a in amounts),
           cost=sum(a["cost"] for a in amounts) if all(a["cost"] is not None for a in amounts) else None))
    return data


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--run",action="store_true")
    args=p.parse_args()
    table=plan()
    pending=[k for k in table if not (OUT/"votes"/(k+".json")).exists()]
    if args.run:
        with ThreadPoolExecutor(4) as pool:
            for n in range(0,len(pending),16):
                keys=pending[n:n+16]
                list(pool.map(lambda k:execute(k,table[k]),keys))
                if all(json.loads((OUT/"votes"/(k+".json")).read_text())["status"]!="ok" for k in keys) and len(keys)>=4:
                    raise RuntimeError("No valid responses, inspect endpoint")
    print(len(read()),"valid rows")
