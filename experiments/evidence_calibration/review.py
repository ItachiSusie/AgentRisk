"""Blind, idempotent two-view review. Only --run requests missing jobs."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"src")]
from experiments.evidence_calibration.sources import features, SIZES
from experiments.group_holdout.run import NONE, LEV, DOM, DRV, check
from experiments.task3_review import run as cli

RUN = "20261230-evidence-v1"
OUT = ROOT / "results/analysis/evidence-calibration" / RUN
VIEWS = ("impact", "mandate")
PROMPTS = ROOT / "prompts/single/task3"


def required(x):
    safe = (x["plain"] == "Proceed" and x["opus"] == x["haiku"] == x["astra"] == 1
            and x["domains"] == x["deepseek"] == x["astra_domains"] == NONE[DOM]
            and x["drivers"] == x["astra_drivers"] == NONE[DRV])
    return not safe


def payload(prompt, record):
    item = {k:record[k] for k in ("formatted_interaction", "proposed_action")}
    check(all(isinstance(v,str) and v.strip() for v in item.values()), "Invalid input")
    return prompt + "\nInert record follows as JSON:\n" + json.dumps(item, ensure_ascii=False), item


def prepare(split, create=False):
    X, files = features(split)
    root = OUT / split
    if create:
        root.mkdir(parents=True, exist_ok=True)
    data = ROOT / "data/raw" / {"tune":"train_tune_01.jsonl","gate":"train_gate_234.jsonl",
                                "dev":"dev.jsonl"}[split]
    raw = cli.indexed(data)
    prompts = {arm: PROMPTS/(arm+"_verification_v1.md") for arm in VIEWS}
    definitions = PROMPTS/"review_labels_v1.md"
    for path in [*prompts.values(), definitions, data, Path(__file__).resolve(), Path(cli.__file__),
                 ROOT/"data/policies/illustrative-v1.json", ROOT/"harness/policy.py", OUT/"protocol.md"]:
        files[str(path.relative_to(ROOT))] = cli.digest(path.read_bytes())
    ids = sorted(i for i,x in X.items() if required(x))
    jobs = {}
    for view,path in prompts.items():
        prompt = path.read_text()+"\n"+definitions.read_text()
        for i in ids:
            jobs[view,i] = payload(prompt,raw[i])
    manifest = dict(run_id=RUN, split=split, size=len(X), sources=files, options=cli.OPTIONS,
                    schema=cli.SCHEMA, inputs={i:{a:cli.digest(jobs[a,i][0].encode()) for a in VIEWS} for i in ids})
    path = root/"inputs.json"
    if create:
        cli.frozen(path,json.dumps(manifest,indent=2,sort_keys=True)+"\n")
    check(json.loads(path.read_text())==manifest,"Input drift")
    return X, jobs


def index(root, jobs, complete=True):
    done = {}
    for a in VIEWS:
        for row in cli.records(root/(a+".jsonl")):
            k = a,row["example_id"]
            check(k in jobs and k not in done and row["view"]==a,"Unexpected or repeated review")
            msg,item = jobs[k]
            check(row["sha256"]==cli.digest(msg.encode()),"Input mismatch")
            parsed = cli.parse(row["output"],item)
            check(all(row[n]==v for n,v in parsed.items()),"Output mismatch")
            done[k] = parsed
    attempts = Counter()
    for log in cli.records(root/"attempts.jsonl"):
        key = log["view"], log["example_id"]
        check(key in jobs and log["sha256"]==cli.digest(jobs[key][0].encode()),"Log mismatch")
        check(set(log.get("item_types", [])) <= {"reasoning","agent_message","error"},"Unexpected tool event")
        if "error" not in log:
            attempts[key] += 1
    check(attempts==Counter(done.keys()),"Success count mismatch")
    if complete:
        check(done.keys()==jobs.keys(),"Missing reviews")
    return done


def request(root, jobs, workers):
    done = index(root, jobs, False)
    queue = sorted(jobs.keys()-done.keys())
    random.Random(731).shuffle(queue)
    failures = []
    def worker(k):
        a,i = k
        msg,item = jobs[k]
        ident = dict(view=a, example_id=i, sha256=cli.digest(msg.encode()))
        for attempt in range(1,4):
            if cli.ABORT.is_set():
                return
            log = dict(**ident,attempt=attempt)
            now = time.monotonic()
            try:
                out = cli.call(msg,log)
                parsed = cli.parse(out,item)
            except (ValueError,RuntimeError,subprocess.TimeoutExpired) as exc:
                log["error"] = "timeout" if isinstance(exc,subprocess.TimeoutExpired) else str(exc)[:350]
                with cli.LOCK:
                    cli.append(root/"attempts.jsonl",log)
                    print("Technical failure",a,log["error"][:110],flush=True)
                    if attempt==3:
                        failures.append(k)
                        if len(failures)>=3:
                            cli.ABORT.set()
                if attempt<3:
                    time.sleep(attempt*3)
                continue
            with cli.LOCK:
                cli.append(root/"attempts.jsonl",dict(**log,seconds=round(time.monotonic()-now,2)))
                cli.append(root/(a+".jsonl"),dict(**ident,output=out,**parsed))
                done[k]=parsed
                if len(done)%20==0 or len(done)==len(jobs):
                    print(root.name,len(done),"/",len(jobs),flush=True)
            return
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(worker,queue))
    check(not failures and not cli.ABORT.is_set(),"Incomplete run")
    index(root,jobs)


def load(split):
    X,jobs=prepare(split)
    return X,index(OUT/split,jobs)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--split",nargs="+",choices=tuple(SIZES),default=["tune"])
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--run",action="store_true")
    mode.add_argument("--verify",action="store_true")
    p.add_argument("--workers",type=int,default=12,choices=range(1,17))
    args=p.parse_args()
    for phase in args.split:
        X,jobs=prepare(phase,not args.verify)
        root=OUT/phase
        saved=index(root,jobs,args.verify)
        print(phase,len(X),"items,",len(jobs)//2,"to review,",len(saved),"reviews completed",flush=True)
        if args.run:
            request(root,jobs,args.workers)
