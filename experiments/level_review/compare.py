"""Ablate different corroborating sources for the 3/4 threshold."""
from collections import defaultdict
from pathlib import Path
from . import anchor, collect
from .collect import core, freeze
from .anchor import OUT

ARMS = ("candidate","kimi","nv56","agreement","astra","strict","k_astra","n_astra",
        "cross","cross_strict","matched","raise","lower","three","nv_k","k_nv","opinion")


def agrees(v, proposed):
    return bool(v and v["inside"] and v["side"]==proposed and v["strength"]>=2 and v["grounded"])


def opinions(old, x, k, n, ki, ni):
    r = dict.fromkeys(ARMS,old)
    if old not in (3,4):
        return r
    new = 7-old
    supported = new in anchor.levels(x)
    astr = x["astra"] == new
    ka,na = agrees(k,new), agrees(n,new)
    def independent(v):
        return bool(v and v["level"]==new and v["grounded"] and v["certainty"]>=2)
    kb,nb = independent(ki),independent(ni)
    if ka:
        r["kimi"] = new
    if na:
        r["nv56"] = new
    if ka and na:
        r["agreement"] = new
        if supported:
            r["candidate"] = new
    if astr and (ka or na):
        r["astra"] = new
        if ka:
            r["k_astra"] = new
        if na:
            r["n_astra"] = new
        if ka and na:
            r["strict"] = new
    if na and kb and astr:
        r["nv_k"] = new
    if ka and nb and astr:
        r["k_nv"] = new
    if (ka and nb or na and kb) and supported:
        r["cross"] = new
        if astr:
            r["cross_strict"] = new
            r["raise" if new>old else "lower"] = new
            if ka and k["anchor"]==new or na and n["anchor"]==new:
                r["matched"] = new
    if sum((ka,na,kb,nb)) >=3 and supported:
        r["three"] = new
    if astr and ka and k["anchor"]==new and k["strength"]==3 and not ni:
        r["opinion"] = new
    return r


def prepare():
    x = core.static()
    jobs = anchor.plan()
    direct = collect.plan()
    k,n = (anchor.read(m,jobs) for m in ("kimi","nv56"))
    ki,ni = (collect.read(m,direct) for m in ("kimi","nv"))
    trials = {}
    for s in core.SPLITS:
        base = core.baseline(s)
        arms = defaultdict(dict, baseline=base)
        for i, old in base.items():
            v = opinions(old,x[i],k.get(i),n.get(i),ki.get(i),ni.get(i))
            for name, val in v.items():
                arms[name][i] = val
        trials[s] = dict(arms)
    paths = [Path(__file__), OUT/"requests.json", OUT/"selection.md", collect.OUT/"decision.json",
             *sorted(OUT.glob("*/coverage.json")),*sorted(OUT.glob("*/votes/*.json"))]
    freeze(OUT/"decision.json",dict(inputs=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    core.evaluate(OUT,"level-anchor",prepare())
