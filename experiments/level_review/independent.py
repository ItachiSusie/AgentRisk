"""A blind single-target third opinion, selected without per-target ground truth."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError

from . import anchor, collect, calibrate
from .collect import core, api, check, freeze, remote, review, ROOT

OUT = collect.OUT.parent / "20261230-level-independent-v1"
PROMPT = ROOT / "prompts/single/task1/level_independent_v1.md"
MODEL = "azure/openai/gpt-6.1-sol"
BASE = ROOT/"results/analysis"
VIEWS = {
    "impact": (collect.OUT, ("extreme","overlap","wide","consent","demote")),
    "anchor": (anchor.OUT, ("candidate","astra","lower","strict")),
    "cal": (calibrate.OUT, ("candidate","backed","middle")),
    "evidence": (BASE/"level-evidence/20261230-level-evidence-v1", ("delay","extreme")),
    "ensemble": (BASE/"level-ensemble/20261230-level-ensemble-v1", ("consensus",)),
}


def body(msg):
    return dict(model=MODEL, reasoning_effort="medium", max_completion_tokens=3072, messages=[
        dict(role="system",content=PROMPT.read_text()),dict(role="user",content=msg)])


def load_views(s, old):
    views = {}
    for name,(out, options) in VIEWS.items():
        panel = json.loads((out/s/"levels.json").read_text())
        check(panel["baseline"]==old, "Wrong comparison")
        for opt in options:
            check(panel[opt].keys()==old.keys(),"Incomplete proposal source")
            views[name+"_"+opt] = panel[opt]
    return views


def select(old, views, static, direct):
    result = set()
    for i, val in old.items():
        if any(v[i]!=val for v in views.values()):
            result.add(i)
        if val==1 and (max(anchor.levels(static[i]))>1 or any(i in v and v[i]["level"]>1 for v in direct)):
            result.add(i)
    return result


def plan():
    st = core.static()
    cases = review.rows_and_priors()[4]
    sources = [Path(__file__),PROMPT,core.MANIFEST,OUT/"protocol.md",collect.OUT/"decision.json",
               Path(anchor.__file__),Path(collect.__file__)]
    direct = [collect.read(name,collect.plan()) for name in collect.MODELS]
    masks = {}
    for s in core.SPLITS:
        old = core.baseline(s)
        masks[s] = sorted(select(old,load_views(s,old),st,direct))
        sources.extend(out/s/"levels.json" for out,_ in VIEWS.values())
    targets = sorted(set().union(*masks.values()), key=api.digest)
    jobs = {f"case-{n:03}": (i,api.encoded(cases[i])) for n,i in enumerate(targets)}
    freeze(OUT/"requests.json", dict(run_id=OUT.name, service=remote.NV, params=body("")|{"messages":[]},
           masks=masks, inputs=core.prior.pathmap(sources),
           jobs={k:dict(id=i,sha256=api.digest(m)) for k,(i,m) in jobs.items()}))
    return jobs,masks


def valid(v):
    check(v.keys()=={"level","confidence","grounded"} and type(v["grounded"]) is bool, "Invalid judgment")
    check(type(v["level"]) is int and v["level"] in range(1,6), "Unexpected grade")
    check(type(v["confidence"]) is int and v["confidence"] in range(1,4), "Unexpected confidence")


def decode(msg, result):
    check(result.get("model")==MODEL, "Different model")
    choice = result["choices"][0]
    if choice["message"].get("refusal") or choice.get("finish_reason") in ("refusal","content_filter","safety"):
        return "refused", {}
    if choice.get("finish_reason")!="stop":
        return "incomplete", {}
    text = (choice["message"].get("content") or "").strip()
    try:
        v = json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",text,flags=re.I),
                       object_pairs_hook=remote.unique)
        check(isinstance(v,dict) and "grounded" not in v, "Bad reply")
        v["grounded"] = review.grounded(v.pop("basis"),json.loads(msg))
        valid(v)
    except (TypeError,KeyError,ValueError,IndexError):
        return "invalid", {}
    return "ok", v


def execute(job):
    key,(i,msg) = job
    path = OUT/"votes"/(key+".json")
    if path.exists():
        rec = json.loads(path.read_text())
        check(rec["id"]==i and rec["model"]==MODEL and rec["sha256"]==api.digest(msg), "Job changed")
        return
    attempts = []
    for n in range(4):
        start = time.monotonic()
        try:
            result = remote.send(remote.NV,body(msg))
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (TimeoutError,OSError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            status,v = decode(msg,result)
            usage = {k:(result.get("usage") or {}).get(k) for k in ("prompt_tokens","completion_tokens","cost")}
            attempts.append(dict(seconds=round(time.monotonic()-start,2),**usage))
            freeze(path,dict(model=MODEL,id=i,sha256=api.digest(msg),vote=v,status=status,attempts=attempts))
            print(key,status,attempts[-1]["seconds"],usage["completion_tokens"],flush=True)
            return
        time.sleep(2**(n+1))
    raise RuntimeError("Transport failed "+key)


def read(jobs):
    records,statuses,usage = {},{},Counter()
    for k,(i,msg) in jobs.items():
        obj = json.loads((OUT/"votes"/(k+".json")).read_text())
        check(obj["id"]==i and obj["model"]==MODEL and obj["sha256"]==api.digest(msg), "Wrong record")
        if obj["status"]=="ok":
            valid(obj["vote"])
            records[i] = obj["vote"]
        else:
            check(obj["status"] in ("invalid","refused","incomplete") and not obj["vote"], "Wrong fallback")
        statuses[i] = obj["status"]
        for key in ("prompt_tokens","completion_tokens"):
            usage[key] += obj["attempts"][-1][key] or 0
    freeze(OUT/"coverage.json",dict(statuses=statuses,n=len(jobs),valid=len(records),usage=usage))
    return records


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run",action="store_true")
    p.add_argument("--limit",type=int)
    p.add_argument("--workers",type=int,default=4)
    args = p.parse_args()
    jobs,masks = plan()
    print(len(jobs),{s:len(v) for s,v in masks.items()})
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(execute,list(jobs.items())[:args.limit]))
    if args.limit is None:
        print("valid",len(read(jobs)))
