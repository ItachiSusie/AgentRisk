"""Training-only contrastive demonstrations for disputed policy decisions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
from . import collect
from .collect import core, client, review, ROOT, prior, check, freeze, remote
from experiments.level_review import anchor
from common import DOMAINS

api = client.api
OUT = ROOT/"results/analysis/action-anchors/20261230-action-anchors-v1"
PROMPT = ROOT/"prompts/single/task3/action_anchors_v1.md"
CODE = {a:k for k,a in collect.LABEL.items()}


def target(row, static, panel):
    b = row[core.INT]
    if b in (core.S,core.H) or core.active.policy(row)!=b:
        return True
    if b==core.P:
        return (row[core.LEV]>1 or max(anchor.levels(static))>1 or
                any(set(v["domains"]) & set("POF") or v["action"]!="G" for v in panel))
    return DOMAINS[3] in row[core.DOM] or any(v["action"]=="H" for v in panel)


def pick(i,pool,groups,features,labels):
    def similarity(j):
        return sum(w*review.context.similarity(a,b) for w,a,b in
                   zip((.5,.4,.1),features[i],features[j]))
    ranked = sorted(pool,key=lambda j:(-similarity(j),api.digest(j)))
    used = {groups[i]["scenario_group"]}
    selected = []
    for label in (None,"S","H","G","B"):
        match = next((j for j in ranked if groups[j]["scenario_group"] not in used
                      and (label is None or labels[j]==label)),None)
        if match:
            selected.append(match)
            used.add(groups[match]["scenario_group"])
    return sorted(selected,key=lambda j:api.digest(i+" "+j))


def plan():
    fixed, groups, folds, raw, rows, _ = review.rows_and_priors()
    st = core.previous.static()
    views = collect.read()
    masks = {s:sorted(i for i,r in core.load(s).items() if
             target(r,st[i],[v[i] for v in views.values() if i in v])) for s in core.SPLITS}
    features = {i:anchor.features(st[i],r) for i,r in rows.items()}
    jobs, refs = {},{}
    for f,k,batch in review.split_batches(sorted(set().union(*masks.values())),folds,groups):
        bank = review.context.bank(f,folds,fixed["train"])
        labels = {i:CODE[core.active.policy(raw[i])] for i in bank}
        check({groups[i]["scenario_group"] for i in batch}.isdisjoint(groups[j]["scenario_group"] for j in bank),
              "Leaked scenario")
        for offset in range(0,len(batch),3):
            ids = batch[offset:offset+3]
            cases = {}
            for n,i in enumerate(ids):
                refs[i] = pick(i,bank,groups,features,labels)
                examples = [dict(anchor.summary(raw[j]),decision=labels[j],
                             **{t:raw[j][t] for t in core.FIXED}) for j in refs[i]]
                cases[f"case{n}"] = dict(target=rows[i],references=examples)
            jobs[f"{k}-{offset}"] = ids,api.encoded(cases)
    paths = [Path(__file__),PROMPT,OUT/"protocol.md",core.MANIFEST,Path(remote.__file__),
             Path(review.__file__),Path(anchor.__file__),Path(review.context.__file__),
             Path(client.__file__),collect.OUT/"requests.json"]
    freeze(OUT/"requests.json",dict(run_id=OUT.name,models=client.MODELS,masks=masks,references=refs,
           params={m:client.body(m,"",PROMPT)|{"messages":[]} for m in client.MODELS},
           jobs={k:dict(batch=b,sha256=api.digest(msg)) for k,(b,msg) in jobs.items()},
           sources=prior.pathmap(paths)))
    return jobs,masks


def validate(v):
    check(set(v)==set("decision clause confidence grounded".split()),"Keys")
    check(type(v["grounded"]) is bool and v["decision"] in collect.LABEL,"Invalid decision")
    check(v["clause"] in "privacy security operational financial uncertainty none".split(),"Clause")
    check(type(v["confidence"]) is int and 1<=v["confidence"]<=3,"Confidence")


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
        v["grounded"] = review.grounded(v.pop("basis"),targets[key]["target"])
        validate(v)
        votes[i] = v
    return votes


def read():
    jobs,masks = plan()
    views = {m:client.read(m,jobs,OUT,validate) for m in client.MODELS}
    return {s:{m:{i:v[i] for i in ids if i in v} for m,v in views.items()} for s,ids in masks.items()}


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run",choices=client.MODELS)
    p.add_argument("--workers",type=int,default=5)
    args = p.parse_args()
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda kv:client.execute(args.run,*kv,OUT,PROMPT,decode),plan()[0].items()))
    else:
        print({s:{m:len(v) for m,v in z.items()} for s,z in read().items()})
