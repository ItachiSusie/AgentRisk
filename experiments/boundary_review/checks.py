"""Verify likely changes using blinded reference comparisons and independent scope assessments."""
from collections import defaultdict
from pathlib import Path
from . import merge,relative,scope
from .effect import core,ROOT,check
from .merge import valid
from experiments.severity_review.release import read
from common import DOMAINS

OUT = ROOT/"results/analysis/boundary-review/20261230-boundary-check-v1"
PREFIX = "boundary-check"


def variants(old,prev,paired,single,health):
    target = 7-old
    pair = [v for v in paired.values() if valid(v)]
    review = [v for v in single.values() if valid(v)]
    right = [v for v in pair if v["ordered"]]
    near = sum(v["level"]==target for v in right)
    raw = sum(v["level"]==target for v in pair)
    absolute = sum(v["impact"]==target for v in pair)
    aligned = sum(v["level"]==v["impact"]==target for v in right)
    high = sum(v["severe"] for v in review)
    persistent = sum(v["lasting"] and v["broad"] for v in review)
    backing = sum(v["level"]==target for v in review)
    opposing = sum(v["level"]>=4 if target==3 else v["level"]<=3 for v in review)
    proposed = prev["confirmed"]==target
    prior = prev["historical"]==target
    scope_ok = (len(review)>=2 and (high<2 if target==3 else high>=2))
    no_veto = len(review)>=2 and (high==0 if target==3 else high>=2)
    checked = proposed and scope_ok
    options = dict(
        baseline=False,candidate=checked,confirmed=proposed,
        protected=checked and not health,any_severe=proposed and no_veto,
        durable=checked and persistent<2,absolute=absolute==2,ordered=near==2,
        raw=raw==2,aligned=aligned==2,
        relative=proposed and near>0,matched=proposed and aligned>0,
        rating=proposed and absolute>0,common=proposed and (near>0 or absolute>0),
        retain=prior or (proposed and near>0),retain_scope=prior or checked,
        keep_safe=prior or (checked and not health),
        high_bar=proposed and (no_veto or aligned==2),
        majority=proposed and backing>=2,all=proposed and backing==3,
        joint=checked and (near>0 or backing>=2),
        guided=proposed and backing>=1 and near>0,
        concordant=checked and aligned>=1,low_risk=proposed and backing>opposing and high<2,
        extra=checked or (prev["candidate"]==target and aligned==2 and backing>=2),
        force=prev["candidate"]==target and near>=1 and backing>=2,
        revise=proposed or (prev["candidate"]==target and near==2 and backing>=2),
        wider=checked or (prev["unanimous"]==target and aligned>=1 and backing==3),
    )
    return {k:target if old in (3,4) and flag else old for k,flag in options.items()}


def prepare():
    pairs = relative.read()
    reviews = scope.read_votes()
    st = core.static()
    paths = [Path(__file__),OUT/"protocol.md",core.MANIFEST,merge.OUT/"sources.json"]
    core.lock.verify_paths(read(paths[-1])["files"])
    for m in (relative,scope):
        paths.extend([m.OUT/"requests.json",*m.OUT.glob("*/votes/*.json")])
    trials = {}
    for s in core.SPLITS:
        path = merge.OUT/s/"levels.json"
        paths.append(path)
        tab = read(path)
        check(tab["baseline"]==core.baseline(s),"Changed baseline")
        trial = defaultdict(dict)
        for i,old in tab["baseline"].items():
            prev = {k:v[i] for k,v in tab.items()}
            check(prev["confirmed"]==old or i in reviews[s],"Missing case")
            paired = {name:d[i] for name,d in pairs.items() if i in d}
            values = variants(old,prev,paired,reviews[s].get(i,{}),DOMAINS[0] in st[i]["domains"])
            for name,v in values.items():
                trial[name][i] = v
        trials[s] = dict(trial)
    core.freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
