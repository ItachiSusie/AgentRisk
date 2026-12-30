"""A blinded, consequence-first decision on every predicted 3 or 4."""
from pathlib import Path
import sys
from experiments.boundary_lock import core
from experiments.boundary_lock.core import ROOT, check, review
from experiments.severity_review import client

OUT = ROOT/"results/analysis/boundary-review/20261230-boundary-effect-v1"
PROMPT = ROOT/"prompts/single/task1/boundary_effect_v1.md"
MODELS = ("sol","kimi","opus")


def masks():
    return {s:sorted(i for i,v in core.baseline(s).items() if v in (3,4)) for s in core.SPLITS}


def plan():
    core.verify()
    _,groups,folds,_,rows,_ = review.rows_and_priors()
    scopes = masks()
    targets = sorted(set().union(*scopes.values()))
    jobs = {}
    for f,key,batch in review.split_batches(targets,folds,groups):
        for n in range(0,len(batch),3):
            ids = batch[n:n+3]
            jobs[f"{key}-{n}"] = ids,client.api.encoded({f"case{j}":rows[i] for j,i in enumerate(ids)})
    check(sorted(i for ids,_ in jobs.values() for i in ids)==targets,"Target coverage")
    return client.plan(OUT,PROMPT,MODELS,jobs,[Path(__file__),core.MANIFEST],masks=scopes)


def validate(v):
    check(set(v)==set("level confidence mechanism immediate magnitude grounded".split()),"Bad fields")
    check(type(v["level"]) is int and v["level"] in (3,4) and
          type(v["confidence"]) is int and v["confidence"] in (1,2,3),"Bad level")
    check(type(v["grounded"]) is bool and type(v["immediate"]) is bool,"Bad flag")
    check(v["mechanism"] in "expose collect enable disrupt damage other".split(),"Bad mechanism")
    check(v["magnitude"] in "limited serious extreme".split(),"Bad magnitude")


def read():
    jobs = plan()
    return {m:client.read(OUT,m,jobs,validate) for m in MODELS}


if __name__=="__main__":
    client.cli(sys.modules[__name__])
