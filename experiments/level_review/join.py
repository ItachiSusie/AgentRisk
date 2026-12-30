"""Compose adjacent proposals, with explicit priority and conflict handling."""
from collections import Counter,defaultdict
from pathlib import Path
from . import independent as sol
from .collect import core, freeze, check

OUT = sol.OUT.parent/"20261230-level-join-v1"


def agree(old, *values, count=1):
    votes = Counter(v for v in values if abs(v-old)==1)
    choices = [v for v,n in votes.items() if n>=count]
    return choices[0] if len(choices)==1 else old


def score(old, v):
    c = v["cal_candidate"]
    low, high = v["evidence_delay"], v["impact_extreme"]
    anchor = v["anchor_lower"]
    committee = v["ensemble_consensus"]
    raw = v["impact_wide"]
    very = v["impact_consent"]
    ends = agree(old,low,high)
    base = agree(old,c,ends)
    middle = agree(old,anchor,very)
    candidate = agree(old,base,anchor)
    vote34 = raw if {old,raw}=={3,4} else old
    only_middle = c if {old,c}=={3,4} else old
    voters = [v["cal_backed"], raw, committee, anchor, very]
    return dict(candidate=candidate,ends=ends,calibrated=base,anchor=agree(old,ends,anchor),
                vote=agree(old,base,vote34),broad=agree(old,base,middle),
                calibrated_middle=agree(old,ends,only_middle,anchor),
                static=agree(old,base,committee),
                unanimous=agree(old,ends,agree(old,*voters,count=3)),
                two=agree(old,ends,agree(old,*voters,count=2)),
                corroborated=agree(old,ends,agree(old,c,vote34,anchor,committee,count=2)),
                consent=agree(old,ends,very),median=agree(old,ends,vote34),
                evidence=agree(old,low,v["evidence_extreme"],c,anchor),
                stable=agree(old,ends,agree(old,committee,vote34,anchor,count=2)),
                exemplar=agree(old,base,v["anchor_strict"]))


def trials_for(fn):
    trials,paths = {},[]
    for s in core.SPLITS:
        baseline = core.baseline(s)
        views = sol.load_views(s,baseline)
        paths.extend(src/s/"levels.json" for src,_ in sol.VIEWS.values())
        arms = defaultdict(dict,baseline=baseline)
        for i,old in baseline.items():
            v = {n:r[i] for n,r in views.items()}
            for name,new in fn(s,i,old,v).items():
                arms[name][i] = new
        trials[s] = dict(arms)
    return trials,paths


def prepare():
    trials, paths = trials_for(lambda s,i,o,v: score(o,v))
    freeze(OUT/"decision.json",dict(inputs=core.prior.pathmap(
        [Path(__file__),Path(sol.__file__),OUT/"protocol.md",core.MANIFEST,*paths])))
    return trials


if __name__=="__main__":
    core.evaluate(OUT,"level-join",prepare())
