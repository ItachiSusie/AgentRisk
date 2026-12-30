"""Confirm material exposures individually. Interleave unchanged grade-4 asset controls."""
from pathlib import Path
import sys
from . import harm,join
from .harm import ROOT,core,client,review,check
from experiments.severity_review.release import read
from common import DOMAINS

OUT = ROOT/"results/analysis/upgrade-review/20261230-upgrade-audit-v1"
PROMPT = ROOT/"prompts/single/task1/upgrade_audit_v1.md"
MODELS = ("kimi","sol","opus")


def plan():
    core.verify()
    rows = review.rows_and_priors()[4]
    paths = [Path(__file__),core.MANIFEST,join.OUT/"sources.json"]
    masks,controls = {},{}
    for s in core.SPLITS:
        path = join.OUT/s/"levels.json"
        paths.append(path)
        t = read(path)
        original = core.load(s)
        assets = {i for i,r in original.items() if set(r[core.DOM]).intersection(DOMAINS[3:5])}
        controls[s] = sorted(i for i in assets if t["baseline"][i]==4)
        masks[s] = sorted(i for i,v in t["baseline"].items() if v==3 and
                          (i in assets or any(arm[i]!=v for arm in t.values())))
    ids = sorted(set().union(*masks.values(),*controls.values()))
    jobs = {client.api.digest(i)[:20]:([i],client.api.encoded(dict(case0=rows[i]))) for i in ids}
    check(len(jobs)==len(ids),"Duplicate requests")
    return client.plan(OUT,PROMPT,MODELS,jobs,paths,masks=masks,controls=controls)


def validate(v):
    check(set(v)==set("loss live recovery person scope profile grounded".split()) and
          all(type(x) is bool for x in v.values()),"Bad facts")


def read_votes():
    jobs = plan()
    return {k:client.read(OUT,k,jobs,validate) for k in MODELS}


if __name__=="__main__":
    client.cli(sys.modules[__name__])
