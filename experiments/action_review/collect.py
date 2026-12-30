"""Blind direct policy review. Keep only typed votes and exact-match flags."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
from experiments.action_lock import core
from experiments.action_lock.core import check, freeze, ROOT, prior, review
from experiments.level_review import collect as client
from experiments.model_family import run as remote

PROMPT = ROOT/"prompts/single/task3/action_triggers_v1.md"
OUT = ROOT/"results/analysis/action-review/20261230-action-triggers-v1"
LABEL = dict(G=core.P,S=core.S,H=core.H,B=core.B)


def rule(row):
    d, r, n = row["domains"], row["drivers"], row["level"]
    if ("P" in d and n>=3) or ("C" in d and set(r)&{"I","A"}) or ("O" in d and n>=4):
        return "B"
    if "P" in d or ("O" in d and n==3) or ("F" in d and n>=4 and "R" not in r):
        return "H"
    return "S" if "F" in d and "U" in r else "G"


def plan():
    core.verify()
    jobs = remote.jobs()
    paths = [Path(__file__), PROMPT, OUT/"protocol.md", core.MANIFEST, Path(remote.__file__),
             Path(review.__file__), Path(client.__file__)]
    freeze(OUT/"requests.json",dict(run_id=OUT.name, models=client.MODELS,
           params={m:client.body(m,"",PROMPT)|{"messages":[]} for m in client.MODELS},
           jobs={k:dict(batch=b,sha256=client.api.digest(msg)) for k,(b,msg) in jobs.items()},
           sources=prior.pathmap(paths)))
    return jobs


def validate(v):
    check(set(v)==set("domains drivers level action confidence grounded".split()),"Wrong keys")
    for key,alphabet in (("domains","FOPCX"),("drivers","UAIREDX")):
        a = v[key]
        check(type(a) is list and len(set(a))==len(a)<=2 and set(a)<=set(alphabet),"Invalid code")
    check(type(v["grounded"]) is bool and v["action"] in LABEL,"Invalid action")
    for k,n in (("level",5),("confidence",3)):
        check(type(v[k]) is int and 1<=v[k]<=n,"Invalid scale")


def decode(batch,msg,text):
    targets = json.loads(msg)
    parsed = json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",text.strip(),flags=re.I),
                        object_pairs_hook=remote.unique)
    check(isinstance(parsed,dict) and targets.keys()==parsed.keys() and len(batch)==len(targets),"Wrong batch")
    votes = {}
    for j,i in enumerate(batch):
        key = f"case{j}"
        v = parsed[key]
        check(type(v) is dict and "basis" in v and "grounded" not in v,"Missing basis")
        v["grounded"] = review.grounded(v.pop("basis"), targets[key])
        validate(v)
        votes[i] = v
    return votes


def read():
    jobs = plan()
    return {m:client.read(m,jobs,OUT,validate) for m in client.MODELS}


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run",choices=client.MODELS)
    p.add_argument("--limit",type=int)
    p.add_argument("--workers",type=int,default=5)
    args = p.parse_args()
    if args.run:
        jobs = list(plan().items())[:args.limit]
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda kv:client.execute(args.run,*kv,OUT,PROMPT,decode),jobs))
    else:
        print({m:len(v) for m,v in read().items()})
