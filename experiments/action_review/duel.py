"""Present two options in opposite order, without revealing the origin of either."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
from . import run, anchors, collect
from .collect import client,core,remote,review,check,freeze,ROOT

OUT = ROOT/"results/analysis/action-duel/20261230-action-duel-v1"
PROMPT = ROOT/"prompts/single/task3/action_duel_v1.md"
api = client.api


def alternatives(old,item):
    counts = Counter(item["ballots"].values())
    sources = Counter(item["labels"])
    signals = {k:counts[k]+sources[k]/2 for k in collect.LABEL.values() if k!=old}
    best = max(signals,key=signals.get)
    if (counts[best]>=2 or sources[best]>=2 or
        (old in (core.H,core.S) and signals[best]>=1) or
        (old==core.P and best in (core.H,core.S) and counts[best])):
        return sorted([anchors.CODE[old],anchors.CODE[best]])


def plan():
    rows = review.rows_and_priors()[4]
    keys,masks = {},{}
    sources = [core.MANIFEST,Path(__file__),PROMPT,OUT/"protocol.md",Path(client.__file__),
               Path(run.__file__),Path(review.__file__),run.OUT/"sources.json"]
    for s in core.SPLITS:
        path = run.OUT/s/"panel.json"
        sources.append(path)
        panel = json.loads(path.read_text())
        masks[s] = {}
        for i,row in core.load(s).items():
            pair = alternatives(row[core.INT],panel[i])
            if pair:
                key = api.digest(i+"".join(pair))[:18]
                check(key not in keys or keys[key]==(i,pair),"Repeated key")
                keys[key] = i,pair
                masks[s][i] = key
    jobs = {m:{} for m in client.MODELS}
    for key,(i,pair) in sorted(keys.items()):
        for m in jobs:
            reversed_order = (int(key[0],16)%2==1) ^ (m=="nv")
            options = pair[::-1] if reversed_order else pair
            jobs[m][key] = [i],api.encoded(dict(case0=dict(target=rows[i],options=options)))
    freeze(OUT/"requests.json",dict(run_id=OUT.name,masks=masks,models=client.MODELS,
           params={m:client.body(m,"",PROMPT)|{"messages":[]} for m in jobs},
           jobs={m:{k:dict(id=b[0],sha256=api.digest(t),options=json.loads(t)["case0"]["options"])
               for k,(b,t) in table.items()} for m,table in jobs.items()},files=core.prior.pathmap(sources)))
    return jobs,masks


def validate(v,opts):
    check(set(v)==set("chosen decision level certainty grounded".split()),"Bad response")
    check(v["decision"] in collect.LABEL and type(v["grounded"]) is bool,"Unknown action")
    expected = dict(zip(opts,("first","second"))).get(v["decision"],"neither")
    check(v["chosen"]==expected,"Inconsistent option")
    for k,n in (("level",5),("certainty",3)):
        check(type(v[k]) is int and 1<=v[k]<=n,"Bad scale")


def decode(batch,msg,text):
    x = json.loads(msg)["case0"]
    parsed = json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",text.strip(),flags=re.I),
                        object_pairs_hook=remote.unique)
    check(len(batch)==1 and type(parsed) is dict and set(parsed)=={"case0"},"Bad batch")
    v = parsed["case0"]
    check(type(v) is dict and "basis" in v and "grounded" not in v,"Missing basis")
    v["grounded"] = review.grounded(v.pop("basis"),x["target"])
    validate(v,x["options"])
    return {batch[0]:v}


def read():
    jobs,masks = plan()
    data = {}
    for m,table in jobs.items():
        votes,stats = {},Counter()
        for k,(batch,msg) in table.items():
            item = json.loads((OUT/m/"votes"/(k+".json")).read_text())
            check(item["model"]==client.MODELS[m][1] and item["sha256"]==api.digest(msg),"Changed request")
            check(item["status"] in ("refused","ok","incomplete","invalid"),"Invalid status")
            stats[item["status"]] += 1
            check(item["votes"].keys()==(set(batch) if item["status"]=="ok" else set()),"Missing response")
            if item["votes"]:
                v = item["votes"][batch[0]]
                validate(v,json.loads(msg)["case0"]["options"])
                votes[k] = v
        freeze(OUT/m/"coverage.json",dict(n=len(table),status=stats))
        data[m] = votes
    return {s:{i:{m:table.get(k) for m,table in data.items()} for i,k in ks.items()} for s,ks in masks.items()}


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run",choices=client.MODELS)
    p.add_argument("--workers",type=int,default=6)
    args = p.parse_args()
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            table = plan()[0][args.run]
            list(pool.map(lambda kv:client.execute(args.run,*kv,OUT,PROMPT,decode),table.items()))
    else:
        print({s:len(v) for s,v in read().items()})
