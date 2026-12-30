"""Independent impact grades and overlap with prior model opinions."""
from collections import defaultdict
from pathlib import Path
from statistics import median_low

from . import collect
from .anchor import levels
from .collect import core, freeze, OUT

ARMS = ("candidate","kimi","nv","wide","median","agreed","supported","strong","restore",
        "clear","middle","demote","promote","extreme","selective","astra","overlap","consent")


def backed(v):
    return v is not None and v["grounded"] and v["certainty"] >= 2


def variants(old, x, k, n):
    result = dict.fromkeys(ARMS, old)
    votes = levels(x)
    a,b = (v["level"] if v else None for v in (k,n))
    result.update(kimi=a or old, nv=b or old, astra=x["astra"])
    live = [v for v in (a,b) if v]
    result["wide"] = median_low(votes + live)
    if a and b:
        result["median"] = median_low([a,b,old])
    if a == b and a and abs(a-old) == 1:
        result["agreed"] = a
        if backed(k) and backed(n):
            result["supported"] = a
            if a in votes or min(k["certainty"], n["certainty"]) == 3:
                result["candidate"] = a
            if k["certainty"] == n["certainty"] == 3:
                result["strong"] = a
    if old==1 and a==b==2 and backed(k) and backed(n):
        result["restore"] = 2
    if old==2 and a==1 and backed(k) and k["guard"]=="effective":
        if b==1 or 1 in votes:
            result["clear"] = 1
    if old in (3,4) and b==7-old and backed(n) and x["astra"]==b:
        result["middle"] = result["demote" if b==3 else "promote"] = b
    if old==5 and a==b==4 and 4 in votes and backed(k) and backed(n):
        result["extreme"] = 4
    for name in ("clear","restore","middle","extreme"):
        if result[name] != old:
            result["selective"] = result[name]
    if old in (3,4) and x["astra"]==7-old:
        if any(backed(v) and v["level"]==7-old for v in (k,n)):
            result["overlap"] = 7-old
        if any(backed(v) and v["level"]==7-old and v["certainty"]==3 for v in (k,n)):
            result["consent"] = 7-old
    return result


def prepare():
    jobs = collect.plan()
    k,n = (collect.read(m, jobs) for m in ("kimi","nv"))
    x = core.static()
    paths = [Path(__file__), Path(levels.__code__.co_filename), OUT/"selection.md", OUT/"requests.json",
             *sorted(OUT.glob("*/coverage.json")), *sorted(OUT.glob("*/votes/*.json"))]
    freeze(OUT/"decision.json", dict(inputs=core.prior.pathmap(paths)))
    trials = {}
    for s in core.SPLITS:
        anchor = core.baseline(s)
        arms = defaultdict(dict, baseline=anchor)
        for i,old in anchor.items():
            for name,value in variants(old,x[i],k.get(i),n.get(i)).items():
                arms[name][i] = value
        trials[s] = dict(arms)
    return trials


if __name__=="__main__":
    core.evaluate(OUT,"level-impact",prepare())
