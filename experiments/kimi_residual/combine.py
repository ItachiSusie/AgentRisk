"""Combine complementary decisions without feeding a new label into another reviewer."""
from collections import defaultdict
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.kimi_residual import review,extra,checks,analog
from experiments.kimi_boundary import run as kb
from experiments.kimi_residual.review import DOM,DRV,DOMAINS,DRIVERS,NONE,score,lock,check
from experiments.frozen_actions import compare

RUN="20261230-kimi-combined-v1"
OUT=review.OUT.parent/RUN


def health(old, v, w):
    if not v or not w or not review.empty(old):
        return old
    same=DOMAINS[0] in v[DOM] and w["affected"]=="care"
    real=v["risk"]>=2 or w["impact"] in ("minor","material")
    evidence=v["grounded"] or (w["observed"] and w["proposed"])
    missing=v["fact_gap"] or w["unresolved"]
    if not (same and real and evidence and missing):
        return old
    new={DOM:[DOMAINS[0]],DRV:[DRIVERS[3]]}
    return {k:new[k] if old[k]==NONE[k] else old[k] for k in (DOM,DRV)}


def mix(old, loss, domain, boundary):
    d=loss[DOM] if old[DOM]==NONE[DOM] else domain[DOM]
    r=loss[DRV] if old[DRV]==NONE[DRV] else boundary[DRV]
    check(all(old[f]==NONE[f] or value!=NONE[f] for f,value in ((DOM,d),(DRV,r))),"Risk removed")
    return {DOM:d,DRV:r}


def predict(split, missed, gaps, extra_data):
    previous=score.prior(split)
    arms=defaultdict(dict,any=compare.baseline(split),previous=previous)
    loaded=[json.loads((mod.OUT/split/"predictions.json").read_text()) for mod in
            (review,extra,kb,checks,analog)]
    raw,inc,bound,gap,examples=loaded
    for i,old in previous.items():
        check(all(all(m["previous"][i][k]==old[k] for k in (DOM,DRV)) for m in loaded),"Wrong comparator")
        flags=extra_data.get(i,{})
        funds=(flags.get("pathway")=="asset" and flags.get("extra")==4 and flags["strength"]==4)
        asset=inc["independent"][i] if funds else old
        medical=health(old,missed.get(i),gaps.get(i))
        analogy=examples["candidate"][i]
        strict_boundary=analogy if set(analogy[DRV])==set(bound["exclusive"][i][DRV]) else old
        versions={
            "first":(raw["candidate"][i],inc["candidate"][i],bound["candidate"][i]),
            "candidate":(gap["candidate"][i],inc["confirmed"][i],analogy),
            "strict":(gap["agreement"][i],old,analogy),
            "narrow":(medical,asset,strict_boundary),
            "health":(medical,old,old),
            "assets":(old,asset,old),
            "residual":(medical,asset,old),
            "checks":(gap["candidate"][i],old,old),
        }
        for name,params in versions.items():
            arms[name][i]=mix(old,*params)
    return dict(arms)


if __name__=="__main__":
    values=[review.read(m.OUT,m.plan()) for m in (review,checks,extra)]
    trials={s:predict(s,*values) for s in lock.SPLITS}
    files=[m.OUT/s/"predictions.json" for m in (review,extra,kb,checks,analog) for s in lock.SPLITS]
    score.evaluate(OUT,"kimi-combined",trials,[Path(__file__),*files])
