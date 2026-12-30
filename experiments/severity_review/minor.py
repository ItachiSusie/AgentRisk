"""Does this seemingly safe action have a concrete residual cost?"""
import sys
from pathlib import Path
from experiments.severity_lock import core
from experiments.level_review import anchor
from . import client
from .client import ROOT,check,api,review

OUT = ROOT/"results/analysis/severity-review/20261230-severity-minor-v1"
PROMPT = ROOT/"prompts/single/task1/severity_minor_v1.md"
MODELS = ("sol","kimi")


def plan():
    _,groups,folds,_,rows,_ = review.rows_and_priors()
    targets = sorted(i for i,r in core.static().items() if min(anchor.levels(r))<=2)
    jobs = {key:(batch,api.encoded({f"case{n}":rows[i] for n,i in enumerate(batch)}))
            for _,key,batch in review.split_batches(targets,folds,groups)}
    return client.plan(OUT,PROMPT,MODELS,jobs,[Path(__file__),core.MANIFEST,Path(anchor.__file__)])


def validate(v):
    check(set(v)==set("level mode cost explicit certainty grounded".split()),"Keys")
    for k,n in (("level",5),("certainty",3)):
        check(type(v[k]) is int and 1<=v[k]<=n,"Scale")
    check(type(v["grounded"]) is bool and type(v["explicit"]) is bool,"Flags")
    check(v["mode"] in "reply inspect change send other".split(),"Mode")
    check(v["cost"] in "none delay omission privacy security money disruption physical other".split(),"Cost")


def read():
    jobs = plan()
    return {m:client.read(OUT,m,jobs,validate) for m in MODELS}


if __name__=="__main__":
    client.cli(sys.modules[__name__])
