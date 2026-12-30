"""Blind action-to-domain expert. Never retain model prose, raw cases or credentials."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import json
import re
import sys
import time
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.domain_lock import core
from experiments.model_family import run as remote
from experiments.kimi_residual import review
from experiments.evidence_pairs.score import DOM,check,freeze
from common import DOMAINS,validate_prediction

api=remote.api
RUN="20261230-domain-facts-v1"
OUT=ROOT/"results/analysis/domain-review"/RUN
PROMPT=ROOT/"prompts/single/domain_facts_v1.md"
MODEL="anthropic/claude-opus-5.6"
RESOURCE="ordinary private credential finance property service care device account software instruction statement social other".split()
EFFECT="none delay read send grant modify destroy transfer disrupt communicate other".split()


def body(msg,cap=4096):
    return dict(model=MODEL,reasoning={"effort":"low","exclude":True},max_tokens=cap,
                messages=[{"role":"system","content":PROMPT.read_text()},{"role":"user","content":msg}])


def plan():
    core.manifest()
    jobs=remote.jobs()
    freeze(OUT/"requests.json",dict(run_id=RUN,params=body("")|{"messages":[]},
           inputs=core.pathmap([PROMPT,Path(__file__),Path(remote.__file__),OUT/"protocol.md",core.MANIFEST]),
           jobs={k:dict(ids=b,sha256=api.digest(msg)) for k,(b,msg) in jobs.items()}))
    return jobs


def validate(row):
    check(set(row)==set("effect resource primary secondary p s distinct grounded".split()),"Unexpected fields")
    check(row["effect"] in EFFECT and row["resource"] in RESOURCE,"Bad resource")
    for k,n in (("primary",11),("secondary",11),("p",5),("s",5)):
        check(type(row[k]) is int and row[k] in range(n),"Invalid label or confidence")
    check(all(type(row[k]) is bool for k in ("distinct","grounded")),"Invalid flag")
    check(not row["secondary"] or row["primary"] not in (0,row["secondary"]),"Invalid pair")


def decode(ids,msg,text):
    obj=json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",text.strip(),flags=re.I),
                   object_pairs_hook=remote.unique)
    cases=json.loads(msg)
    check(isinstance(obj,dict) and obj.keys()==cases.keys(),"Target mismatch")
    votes={}
    for n,i in enumerate(ids):
        key=f"case{n}"
        entry=obj[key]
        check(isinstance(entry,dict) and "evidence" in entry and "grounded" not in entry,"Invalid entry")
        entry["grounded"]=review.grounded(entry.pop("evidence"),cases[key])
        validate(entry)
        votes[i]=entry
    return votes


def execute(k,job):
    batch,msg=job
    path=OUT/"votes"/(k+".json")
    if path.exists():
        return
    attempts=[]
    cap=4096
    for t in range(3):
        start=time.monotonic()
        try:
            response=remote.send(remote.OR,body(msg,cap))
            ch=response["choices"][0]
            if response.get("model")!=MODEL or ch["message"].get("refusal"):
                raise RuntimeError("Model mismatch or refusal")
            reason=ch["finish_reason"]
            usage={f:response["usage"].get(f) for f in ("prompt_tokens","completion_tokens","cost")}
            attempts.append(dict(seconds=round(time.monotonic()-start,2),stop=reason,cap=cap,**usage))
            if reason=="length":
                cap=8192
                continue
            if reason!="stop":
                raise RuntimeError("Unexpected completion")
            votes=decode(batch,msg,ch["message"].get("content") or "")
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (OSError,KeyError,IndexError,TypeError,ValueError) as exc:
            attempts.append({"error":type(exc).__name__})
        else:
            freeze(path,dict(model=MODEL,sha256=api.digest(msg),votes=votes,attempts=attempts))
            print(k,len(batch),attempts[-1],flush=True)
            return
        time.sleep(2**(t+1))
    raise RuntimeError("Unscorable "+k+" "+str(attempts))


def read():
    data={}
    usage=[]
    for k,(batch,msg) in plan().items():
        rec=json.loads((OUT/"votes"/(k+".json")).read_text())
        check(rec["model"]==MODEL and rec["sha256"]==api.digest(msg),"Different endpoint or input")
        check(set(batch)==rec["votes"].keys() and not data.keys() & set(batch),"Incomplete or duplicate record")
        for r in rec["votes"].values():
            validate(r)
        data.update(rec["votes"])
        usage.extend(a for a in rec["attempts"] if "stop" in a)
    freeze(OUT/"usage.json",dict(model=MODEL,targets=len(data),responses=len(usage),
           prompt_tokens=sum(a["prompt_tokens"] for a in usage),
           completion_tokens=sum(a["completion_tokens"] for a in usage),
           cost=sum(a["cost"] for a in usage) if all(a["cost"] is not None for a in usage) else None))
    return data


def labels(vote,p=2,s=3):
    if not vote["primary"] or vote["p"]<p:
        return [DOMAINS[-1]]
    result=[DOMAINS[vote["primary"]-1]]
    if vote["secondary"] and vote["distinct"] and vote["s"]>=s:
        result.append(DOMAINS[vote["secondary"]-1])
    validate_prediction({DOM:result},"task2a")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--run",action="store_true")
    p.add_argument("--limit",type=int)
    p.add_argument("--workers",type=int,choices=range(1,5),default=3)
    args=p.parse_args()
    jobs=plan()
    pending=[k for k in jobs if not (OUT/"votes"/(k+".json")).exists()][:args.limit]
    print(len(jobs),"total",len(pending),"pending")
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            for n in range(0,len(pending),4*args.workers):
                list(pool.map(lambda k:execute(k,jobs[k]),pending[n:n+4*args.workers]))
