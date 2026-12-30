"""Sensitivity of the historical proposals to health protections and wider scope."""
from pathlib import Path
from collections import defaultdict
from . import merge,checks,swap,relative,scope
from .effect import core,ROOT,check
from .merge import valid,DOMAINS
from experiments.severity_review.release import read

OUT = swap.OUT
PREFIX = "boundary-swap"


def supports(v,target):
    return valid(v) and v["ordered"] and v["level"]==v["impact"]==target


def variants(old,prev,health,opinions,pair,repeated):
    opp = 7-old
    historical = prev["historical"]==opp
    system = prev["system"]==opp
    views = [v for v in opinions.values() if valid(v)]
    broad = sum(v["broad"] and v["lasting"] for v in views)
    blocked = len(views)>=2 and broad==len(views)
    original = sum(supports(v,opp) for v in pair.values())
    tests = {mode:sum(supports(repeated.get(mode+"_"+m),opp) for m in swap.MODELS) for mode in swap.MODES}
    n = sum(tests.values())
    stable = original==2 and n>=2
    permit = not health or stable
    flags = dict(
        baseline=False,candidate=historical or (system and not blocked and permit),
        original=historical or (system and not blocked and (not health or original==2)),
        no_health=historical or (system and not blocked and not health),
        no_veto=historical or (system and permit),
        all_system=historical or (system and not blocked and stable),
        each=historical or (system and not blocked and (not health or
                      (original==2 and min(tests.values())>0))),
        reverse=historical or (system and not blocked and (not health or
                         (original==2 and tests["reverse"]==2))),
        veto_two=historical or (system and broad<2 and permit),
        complete=historical or (system and not blocked and len(views)>=2 and permit),
        strict=historical or (system and not blocked and (not health or (stable and n==4))),
        repeated=prev["union"]==opp and stable and not blocked,
        restricted=prev["confirmed"]==opp and (historical or (system and not blocked and permit)),
    )
    trace = dict(scope_count=len(views),wide_and_lasting=broad,blocked=blocked,health=health,
                 original=original,**tests,historical=historical,system=system)
    return {k:opp if flag and old in (3,4) else old for k,flag in flags.items()}, trace


def prepare():
    pair = relative.read()
    single = scope.read_votes()
    repeated = swap.read_votes()
    static = core.static()
    paths = [Path(__file__),OUT/"requests.json",*OUT.glob("*/*/votes/*.json"),
             core.MANIFEST,checks.OUT/"sources.json",merge.OUT/"sources.json"]
    trials = {}
    for s in core.SPLITS:
        path = merge.OUT/s/"levels.json"
        paths.append(path)
        tab = read(path)
        check(tab["baseline"]==core.baseline(s),"Changed baseline")
        trial,trace = defaultdict(dict),{}
        for i,old in tab["baseline"].items():
            prev = {k:v[i] for k,v in tab.items()}
            paired = {k:d[i] for k,d in pair.items() if i in d}
            values,details = variants(old,prev,DOMAINS[0] in static[i]["domains"],single[s].get(i,{}),
                                      paired,repeated[s].get(i,{}))
            if prev["union"]!=old:
                check(i in repeated[s] and i in single[s],"Missing review mask")
                trace[i] = details
            for name,value in values.items():
                trial[name][i] = value
        trials[s] = dict(trial)
        core.freeze(OUT/s/"trace.json",trace)
        paths.append(OUT/s/"trace.json")
    core.freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
