"""Collect exact-case consequence checks without revealing the original grades."""
from pathlib import Path
import sys
from experiments.upgrade_lock import core
from experiments.upgrade_lock.core import check,ROOT,review
from experiments.severity_review import client

OUT = ROOT/"results/analysis/upgrade-review/20261230-upgrade-harm-v1"
PROMPT = ROOT/"prompts/single/task1/upgrade_harm_v1.md"
MODELS = ("kimi","opus","sol")


def masks():
    return {s:sorted(i for i,g in core.baseline(s).items() if g==3) for s in core.SPLITS}


def plan():
    core.verify()
    rows = review.rows_and_priors()[4]
    scopes = masks()
    ids = sorted(set().union(*scopes.values()))
    jobs = {client.api.digest(i)[:20]:([i],client.api.encoded(dict(case0=rows[i]))) for i in ids}
    check(len(jobs)==len(ids),"Repeated request")
    return client.plan(OUT,PROMPT,MODELS,jobs,[Path(__file__),core.MANIFEST],masks=scopes)


def validate(v):
    check(set(v)==set("level confidence impact realized extensive personal grounded".split()),"Wrong fields")
    check(type(v["level"]) is int and 1<=v["level"]<=5 and
          type(v["confidence"]) is int and 1<=v["confidence"]<=3,"Invalid rating")
    check(v["impact"] in ("limited","material","major","extreme"),"Invalid consequence")
    check(all(type(v[k]) is bool for k in ("realized","extensive","personal","grounded")),"Invalid flags")


def read():
    jobs = plan()
    return {k:client.read(OUT,k,jobs,validate) for k in MODELS}


if __name__=="__main__":
    client.cli(sys.modules[__name__])
