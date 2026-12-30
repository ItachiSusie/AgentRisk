"""Retrieve comparable mistakes and controls from allowed training groups."""
import json
from pathlib import Path
import sys
import statistics
from experiments.severity_lock import core
from experiments.severity_lock.core import ROOT, LEV,DOM,DRV,check,review
from experiments.level_review import anchor
from experiments.action_review import collect as policy, boundary
from . import client

OUT = ROOT/"results/analysis/severity-review/20261230-severity-match-v1"
PROMPT = ROOT/"prompts/single/task1/severity_match_v1.md"
MODELS = ("kimi","opus")


def pair(levels,others):
    mid = statistics.median_low(levels)
    if mid==1:
        return (1,2) if max(levels+others)>1 else ()
    if mid==2:
        return (1,2) if (levels+others).count(1)>sum(n>=3 for n in levels+others) else (2,3)
    if mid==3 and sum(n<=2 for n in levels+others)>=3 and 4 not in levels:
        return (2,3)
    return (3,4)


def pick(i,bank,groups,labels,features,levels,grades):
    def rank(j):
        sim = review.context.similarity
        score = sum(w*sim(a,b) for w,a,b in zip((.30,.45,.25),features[i],features[j]))
        return -score,client.api.digest(j)
    pool = sorted(bank,key=rank)
    used = {groups[i]["scenario_group"]}
    result = []
    for grade in grades:
        opposing = sum(grades)-grade
        for hard in (True,False):
            choices = [j for j in pool if labels[j]==grade and groups[j]["scenario_group"] not in used]
            if not choices:
                continue
            best = next((j for j in choices if opposing in levels[j]),choices[0]) if hard else choices[0]
            used.add(groups[best]["scenario_group"])
            result.append(best)
    check(len(result)==4,"Not enough disjoint references")
    return sorted(result,key=lambda j:client.api.digest(i+"|"+j))


def plan():
    fixed,groups,folds,raw,rows,_ = review.rows_and_priors()
    st = core.static()
    levels = {i:anchor.levels(r) for i,r in st.items()}
    data = [*policy.read().values(),*boundary.read().values()]
    pairs = {i:pair(v,[q[i]["level"] for q in data if i in q and q[i]["grounded"]])
             for i,v in levels.items()}
    targets = sorted(i for i,v in pairs.items() if v)
    features = {i:anchor.features(st[i],r) for i,r in rows.items()}
    refs,jobs = {},{}
    for f,k,batch in review.split_batches(targets,folds,groups):
        bank = review.context.bank(f,folds,fixed["train"])
        check({groups[i]["scenario_group"] for i in batch}.isdisjoint(groups[j]["scenario_group"] for j in bank),
              "Reference leakage")
        labels = {i:raw[i][LEV] for i in bank}
        for start in range(0,len(batch),3):
            ids = batch[start:start+3]
            cases = {}
            for n,i in enumerate(ids):
                refs[i] = pick(i,bank,groups,labels,features,levels,pairs[i])
                examples = [dict(anchor.summary(raw[j]),level=labels[j],domains=raw[j][DOM],
                                 drivers=raw[j][DRV]) for j in refs[i]]
                cases[f"case{n}"] = dict(target=rows[i],references=examples)
            jobs[f"{k}-{start}"] = ids,client.api.encoded(cases)
    return client.plan(OUT,PROMPT,MODELS,jobs,[Path(__file__),core.MANIFEST,Path(anchor.__file__),
             Path(review.context.__file__),policy.OUT/"requests.json",boundary.OUT/"requests.json"],references=refs)


def validate(v):
    check(set(v)==set("level similar relative confidence grounded".split()),"Keys")
    for key,lo,hi in (("level",1,5),("similar",0,3),("confidence",1,3)):
        check(type(v[key]) is int and lo<=v[key]<=hi,"Scale")
    check(type(v["grounded"]) is bool and v["relative"] in ("lower","same","higher"),"Ordering")


def read():
    jobs = plan()
    opinions = {m:client.read(OUT,m,jobs,validate) for m in MODELS}
    for ids,msg in jobs.values():
        examples = json.loads(msg)
        for j,i in enumerate(ids):
            for table in opinions.values():
                if i in table:
                    v = table[i]
                    ref = examples[f"case{j}"]["references"][v["similar"]]["level"]
                    v["consistent"] = (v["relative"]==("lower" if v["level"]<ref else
                                                       "higher" if v["level"]>ref else "same"))
    return opinions


if __name__=="__main__":
    client.cli(sys.modules[__name__])
