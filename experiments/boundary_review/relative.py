"""Calibrate in pairs with hidden labels. Decode the chosen side only after inference."""
from pathlib import Path
import json
import sys

from .effect import core, ROOT, check, review, client, masks
from . import effect
from experiments.level_review import anchor

OUT = ROOT/"results/analysis/boundary-review/20261230-boundary-relative-v1"
PROMPT = ROOT/"prompts/single/task1/boundary_relative_v1.md"
MODELS = ("kimi","sol")


def choose(i,pool,groups,rows,labels,features):
    def rank(j):
        sim = review.context.similarity
        value = sum(w*sim(a,b) for w,a,b in zip((.50,.35,.15),features[i],features[j]))
        return (-value,client.api.digest(i+"|"+j))
    used = {groups[i]["scenario_group"]}
    result = []
    for grade in (3,4):
        valid = [j for j in pool if labels[j]==grade and groups[j]["scenario_group"] not in used]
        chosen = min(valid,key=rank)
        used.add(groups[chosen]["scenario_group"])
        result.append(chosen)
    if int(client.api.digest("order"+i)[0],16)%2:
        result.reverse()
    return result


def plan():
    core.verify()
    fixed,groups,folds,raw,rows,_ = review.rows_and_priors()
    st = core.static()
    features = {i:anchor.features(st[i],r) for i,r in rows.items()}
    scopes = masks()
    targets = sorted(set().union(*scopes.values()))
    refs,jobs = {},{}
    for f,key,batch in review.split_batches(targets,folds,groups):
        pool = review.context.bank(f,folds,fixed["train"])
        check({groups[i]["scenario_group"] for i in batch}.isdisjoint(
              groups[i]["scenario_group"] for i in pool),"Target in reference scenario")
        labels = {i:raw[i][core.LEV] for i in pool}
        for n in range(0,len(batch),2):
            ids = batch[n:n+2]
            payload = {}
            for index,i in enumerate(ids):
                a,b = choose(i,pool,groups,rows,labels,features)
                refs[i] = [a,b]
                check({labels[a],labels[b]}=={3,4},"Bad pair")
                payload[f"case{index}"] = dict(A=rows[a],B=rows[b],target=rows[i])
            jobs[f"{key}-{n}"] = ids,client.api.encoded(payload)
    check(sorted(i for ids,_ in jobs.values() for i in ids)==targets,"Target coverage")
    return client.plan(OUT,PROMPT,MODELS,jobs,[Path(__file__),Path(effect.__file__),core.MANIFEST,
        Path(anchor.__file__),Path(review.context.__file__)],references=refs,masks=scopes)


def validate(v):
    check(set(v)==set("near worse impact confidence grounded".split()),"Wrong fields")
    check(v["near"] in ("A","B") and v["worse"] in ("A","B"),"Bad reference")
    check(type(v["impact"]) is int and v["impact"] in (3,4),"Invalid absolute grade")
    check(type(v["grounded"]) is bool and type(v["confidence"]) is int and v["confidence"] in (1,2,3),
          "Bad confidence")


def read():
    jobs = plan()
    refs = json.loads((OUT/"requests.json").read_text())["references"]
    raw = core.lock.indexed(ROOT/"data/raw/train.jsonl")
    result = {}
    for name in MODELS:
        entries = client.read(OUT,name,jobs,validate)
        result[name] = {}
        for i,v in entries.items():
            side = {k:raw[j][core.LEV] for k,j in zip("AB",refs[i])}
            result[name][i] = dict(v,level=side[v["near"]],ordered=side[v["worse"]]==4)
    return result


if __name__=="__main__":
    client.cli(sys.modules[__name__])
