"""Assess escalation from hidden-score harm judgments."""
from collections import defaultdict
from pathlib import Path
from . import harm
from .harm import core,ROOT,check
from experiments.level_review import anchor
from experiments.severity_review.release import read

OUT = harm.OUT
PREFIX = "upgrade-harm"


def paths_for(module):
    path = module.OUT/"requests.json"
    core.lock.verify_paths(read(path)["sources"])
    return [path,*module.OUT.rglob("votes/*.json")]


def trials(rules,data):
    result = {}
    for s in core.SPLITS:
        predictions = defaultdict(dict)
        for i,old in core.baseline(s).items():
            flags = rules(i,**data)
            for name,flag in flags.items():
                predictions[name][i] = 4 if old==3 and flag else old
        result[s] = dict(predictions)
    return result


def variants(i,votes,static):
    valid = [d[i] for d in votes.values() if i in d and d[i]["grounded"] and d[i]["confidence"]>=2]
    high = [v for v in valid if v["level"]>=4]
    certain = [v for v in high if v["confidence"]==3 and v["impact"] in ("major","extreme")]
    direct = sum(v["realized"] for v in high)
    joint = sum(v["personal"] and v["extensive"] for v in high)
    old = anchor.levels(static[i])
    agree = len(high)==len(valid)
    return dict(baseline=False,candidate=len(certain)>=2 and agree,
        majority=len(high)>=2,all_three=len(high)==3,sole=len(high)==1 and agree,
        direct=direct>=2,clear=bool(certain) and agree,deep=joint>=2,
        prior=len(high)>=2 and 4 in old,strong=len(high)>0 and old.count(4)>=3,
        any_high=bool(high),any_clear=bool(certain),
        immediate=any(v["realized"] and v["extensive"] for v in certain),
        impact=sum(v["impact"] in ("major","extreme") and v["realized"] for v in valid)>=2)


def prepare():
    votes = harm.read()
    paths = [Path(__file__),core.MANIFEST,*paths_for(harm),Path(anchor.__file__)]
    core.freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials(variants,dict(votes=votes,static=core.static()))


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
