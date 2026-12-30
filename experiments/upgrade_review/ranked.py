"""Test stable within-group risk ordering independently of absolute scores."""
from pathlib import Path
from . import direct,rank,harm
from .harm import ROOT,core

OUT = rank.OUT
PREFIX = "upgrade-rank"


def variants(i,ranks,opinions):
    views = [d.get(i,[]) for d in ranks.values()]
    support = [sum(v["first"] and v["high"] for v in values) for values in views]
    first = [sum(v["first"] for v in values) for values in views]
    high = [sum(v["high"] for v in values) for values in views]
    clear = [sum(v["high"] and v["clear"] and v["first"] for v in values) for values in views]
    backed = any(i in d and d[i]["grounded"] and d[i]["level"]>=4 for d in opinions.values())
    return dict(baseline=False,candidate=min(support)>=2,
                complete=min(support)==3,first=min(first)>=2,top=min(first)==3,
                clear=min(clear)>=2,high=min(high)>=2,all_high=min(high)==3,
                any=max(support)==3,either=max(support)>=2,
                supported=backed and min(support)>=1,strict=backed and min(support)>=2,
                consistent=backed and min(first)==3,one_each=min(support)>0)


def prepare():
    votes = rank.read()
    paths = [Path(__file__),Path(direct.__file__),core.MANIFEST,harm.OUT/"sources.json",
             *direct.paths_for(rank)]
    core.freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return direct.trials(variants,dict(ranks=votes,opinions=harm.read()))


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
