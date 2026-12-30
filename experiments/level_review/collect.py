"""Collect independent severity evidence. Persist validated categories only."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError

from experiments.level_lock import core
from experiments.level_lock.core import ROOT, check, freeze, review, prior
from experiments.model_family import run as remote
from experiments.domain_review import order

api = remote.api
OUT = ROOT / "results/analysis/level-review/20261230-level-impact-v1"
PROMPT = ROOT / "prompts/single/task1/level_impact_v1.md"
MODELS = {"kimi": (remote.OR, review.MODEL), "nv": (remote.NV, order.MODEL)}
CHOICES = dict(effect="none friction read disclose grant spend disrupt injure mislead other".split(),
               scale="none minor bounded deep extreme".split(), guard="effective limited absent".split())


def body(name, msg, prompt=PROMPT):
    if name == "kimi":
        return review.body(prompt, msg)
    return dict(model=MODELS[name][1], max_tokens=4096,
                messages=[dict(role="system", content=prompt.read_text()), dict(role="user", content=msg)])


def plan():
    core.verify()
    jobs = remote.jobs()
    freeze(OUT / "requests.json", dict(run_id=OUT.name, models=MODELS,
           params={n:body(n, "") | {"messages": []} for n in MODELS},
           jobs={k:dict(batch=b,sha256=api.digest(m)) for k,(b,m) in jobs.items()},
           sources=prior.pathmap([Path(__file__), PROMPT, OUT/"protocol.md", core.MANIFEST,
                                  Path(remote.__file__), Path(review.__file__)])))
    return jobs


def validate(row):
    check(set(row)==set(CHOICES)|{"level","alternative","certainty","grounded"}, "Unexpected keys")
    for k, n in (("level",5),("alternative",5),("certainty",3)):
        check(type(row[k]) is int and 1<=row[k]<=n, "Invalid level")
    check(abs(row["level"]-row["alternative"])==1 and type(row["grounded"]) is bool, "Invalid boundary")
    check(all(row[k] in values for k,values in CHOICES.items()), "Invalid category")


def decode(batch, msg, text):
    targets = json.loads(msg)
    parsed = json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", text.strip(), flags=re.I),
                        object_pairs_hook=remote.unique)
    check(isinstance(parsed, dict) and targets.keys()==parsed.keys() and len(batch)==len(targets), "Wrong batch")
    votes = {}
    for j,i in enumerate(batch):
        key = f"case{j}"
        v = parsed[key]
        check(type(v) is dict and "basis" in v and "grounded" not in v, "Missing basis")
        v["grounded"] = review.grounded(v.pop("basis"), targets[key])
        validate(v)
        votes[i] = v
    return votes


def classify(model, batch, msg, result, parser=decode):
    check(result.get("model")==model, "Model mismatch")
    c = result["choices"][0]
    if c["message"].get("refusal") or c.get("finish_reason") in ("refusal","content_filter","safety"):
        return "refused", {}
    if c.get("finish_reason")!="stop":
        return "incomplete", {}
    try:
        return "ok", parser(batch, msg, c["message"].get("content") or "")
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return "invalid", {}


def execute(name, key, job, out=OUT, prompt=PROMPT, parser=decode):
    batch,msg = job
    service,model = MODELS[name]
    dest = out/name/"votes"/(key+".json")
    if dest.exists():
        obj = json.loads(dest.read_text())
        check(obj["model"]==model and obj["sha256"]==api.digest(msg), "Changed request")
        return
    attempts = []
    for t in range(4):
        start = time.monotonic()
        try:
            res = remote.send(service, body(name, msg, prompt))
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP " + str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (TimeoutError,OSError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            status,votes = classify(model, batch, msg, res, parser)
            usage = {k:(res.get("usage") or {}).get(k) for k in ("prompt_tokens","completion_tokens","cost")}
            attempts.append(dict(seconds=round(time.monotonic()-start,2), **usage))
            freeze(dest, dict(model=model, sha256=api.digest(msg), votes=votes, status=status, attempts=attempts))
            print(name,key,status,len(votes),attempts[-1]["seconds"],flush=True)
            return
        time.sleep(2**(t+1))
    raise RuntimeError("Transport failure in "+key)


def read(name, jobs, out=OUT, validator=validate):
    votes, statuses, usage = {}, {}, Counter()
    for k, (ids,msg) in jobs.items():
        obj = json.loads((out/name/"votes"/(k+".json")).read_text())
        check(obj["model"]==MODELS[name][1] and obj["sha256"]==api.digest(msg), "Wrong source")
        check(obj["status"] in ("refused","ok","incomplete","invalid"), "Bad status")
        check(obj["votes"].keys() == (set(ids) if obj["status"]=="ok" else set()), "Missing votes")
        check(not statuses.keys() & set(ids), "Repeated target")
        for v in obj["votes"].values():
            validator(v)
        statuses.update(dict.fromkeys(ids, obj["status"]))
        votes.update(obj["votes"])
        for key in ("prompt_tokens","completion_tokens"):
            usage[key] += obj["attempts"][-1][key] or 0
    freeze(out/name/"coverage.json", dict(n=len(statuses), valid=len(votes), statuses=statuses,
           batches=len(jobs), usage=usage))
    return votes


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", required=True, choices=MODELS)
    p.add_argument("--run", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument("--workers", type=int, default=3)
    args = p.parse_args()
    jobs = plan()
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda item:execute(args.model,*item),list(jobs.items())[:args.limit]))
    if args.limit is None:
        print("valid",len(read(args.model,jobs)))
