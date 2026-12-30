"""Ablate the three routes. Verify reconstruction before any gold comparison."""
from collections import defaultdict
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.kimi_residual import combine, review, checks, analog
from experiments.kimi_boundary import run as kb
from experiments.kimi_residual.review import DOM,DRV,score,check,lock,freeze
from experiments.frozen_actions import compare

RUN="20261230-kimi-isolate-v1"
OUT=review.OUT.parent/RUN


def adjust(original, cf, matched):
    if not kb.pair(original) or set(cf)!=set(matched) or set(original)==set(cf):
        return original
    check(kb.pair(cf) and set(cf)^set(original)=={kb.A,kb.S}, "Invalid switch")
    return matched


def predict(split, first, second):
    previous=score.prior(split)
    arms=defaultdict(dict,any=compare.baseline(split),previous=previous)
    def load(mod):
        return json.loads((mod.OUT/split/"predictions.json").read_text())
    cf=load(kb)["exclusive"]
    matched=load(analog)["candidate"]
    combined=load(combine)
    changed=defaultdict(list)
    for i,r in previous.items():
        boundary={DOM:r[DOM],DRV:adjust(r[DRV],cf[i][DRV],matched[i][DRV])}
        health=combined["health"][i]
        asset=combined["assets"][i]
        if any(health[k]!=r[k] for k in (DOM,DRV)):
            changed["health"].append(i)
        if asset[DOM]!=r[DOM]:
            changed["asset"].append(i)
        if boundary!=r:
            changed["boundary"].append(i)
        rebuilt=combine.mix(r,health,asset,boundary)
        check(all(rebuilt[f]==combined["narrow"][i][f] for f in (DOM,DRV)),"Reconstruction failed")
        confirmed=(i in second and first[i]["risk"]>=2 and second[i]["impact"] in ("minor","material"))
        both=health if confirmed else r
        arms["boundary"][i]=boundary
        arms["no_assets"][i]=combine.mix(r,health,r,boundary)
        arms["two_checks"][i]=combine.mix(r,both,r,r)
        arms["both"][i]=combine.mix(r,both,r,boundary)
    freeze(OUT/split/"routes.json",changed)
    return dict(arms)


if __name__=="__main__":
    first=review.read(review.OUT,review.plan())
    second=review.read(checks.OUT,checks.plan())
    trials={s:predict(s,first,second) for s in lock.SPLITS}
    paths=[m.OUT/s/"predictions.json" for m in (kb,analog,combine) for s in lock.SPLITS]
    score.evaluate(OUT,"kimi-isolate",trials,[Path(__file__),*paths])
