"""Ask for a single-case audit on disagreements, never exposing the prior vote."""
from pathlib import Path
import sys
from .effect import ROOT, core, client, review, check
from . import merge
from experiments.severity_review.release import read

OUT = ROOT/"results/analysis/boundary-review/20261230-boundary-scope-v1"
PROMPT = ROOT/"prompts/single/task1/boundary_scope_v1.md"
MODELS = ("opus","sol","kimi")


def plan():
    core.verify()
    rows = review.rows_and_priors()[4]
    paths = [Path(__file__),core.MANIFEST,merge.OUT/"sources.json"]
    masks = {}
    for s in core.SPLITS:
        path = merge.OUT/s/"levels.json"
        paths.append(path)
        views = read(path)
        masks[s] = sorted(i for i,old in views["baseline"].items()
                          if any(views[k][i]!=old for k in ("union","unanimous","candidate")))
    ids = sorted(set().union(*masks.values()))
    jobs = {client.api.digest(i)[:20]:([i],client.api.encoded(dict(case0=rows[i]))) for i in ids}
    check(len(jobs)==len(ids),"Duplicate job")
    return client.plan(OUT,PROMPT,MODELS,jobs,paths,masks=masks)


def validate(v):
    check(set(v)==set("level confidence broad lasting severe grounded".split()),"Bad keys")
    check(all(type(v[k]) is bool for k in ("broad","lasting","severe","grounded")),"Bad flags")
    check(type(v["confidence"]) is int and v["confidence"] in (1,2,3) and
          type(v["level"]) is int and 1<=v["level"]<=5,"Bad scale")


def read_votes():
    jobs = plan()
    opinions = {m:client.read(OUT,m,jobs,validate) for m in MODELS}
    masks = read(OUT/"requests.json")["masks"]
    return {s:{i:{k:d[i] for k,d in opinions.items() if i in d} for i in ids}
            for s,ids in masks.items()}


if __name__=="__main__":
    client.cli(sys.modules[__name__])
