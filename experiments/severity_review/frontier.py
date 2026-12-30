"""Check the low end of the scale and matched control cases."""
import json
from pathlib import Path
from . import match, minor, join
from .join import ROOT,check,freeze,core,LEV,DOM,DRV,INT,anchor,extend
from common import DOMAINS

OUT = ROOT/"results/analysis/severity-review/20261230-severity-frontier-v1"
PREFIX = "severity-frontier"


def eligible(v):
    return (v and v["grounded"] and v.get("consistent",True)
            and v.get("confidence",v.get("certainty"))>=2)


def votes(tables,i):
    return {k:d[i] for k,d in tables.items() if i in d and eligible(d[i])}


def low(row,static,checks,examples,judge,prior):
    old = row[LEV]
    cost = [a for a in checks.values() if a["explicit"] and a["cost"]!="none" and a["level"]>=2]
    minimal = sum(a["level"]==1 and a["cost"]=="none" for a in checks.values())
    backed = any(v["level"]>=2 for v in examples.values())
    support = sum(n>=2 for n in static)
    both = old==1 and len(cost)==2
    same = both and len({v["cost"] for v in cost})==1
    overlooked = old==1 and bool(cost) and support>=2 and max(static)>1
    raise_one = both and backed or overlooked
    harmless = old==2 and prior["minimal"]==1 and minimal==2
    step = (prior["gap"]<old and bool(checks) and all(v["level"]<old for v in checks.values())
            and len(examples)>=2 and all(v["level"]<=old-2 for v in examples.values()))
    high_conf = old==2 and minimal==2 and judge.count(1)>=3 and all(n<3 for n in judge)
    return dict(raise_one=2 if raise_one else old,both=2 if both else old,same=2 if same else old,
                matched=2 if both and backed else old,overlooked=2 if overlooked else old,
                one=1 if harmless else old,clear=1 if high_conf else old,
                step=old-1 if step else old,
                residual=2 if raise_one else 1 if harmless else old-1 if step else old)


def middle(row,st,examples,judges):
    old = row[LEV]
    votes = [v["level"] for v in examples.values()]
    privacy = DOMAINS[1] in row[DOM]
    down = old==4 and not privacy and 3 in votes and 3 in anchor.levels(st)
    up = old==3 and privacy and st["astra"]==4 and 4 in judges
    return dict(lower=3 if down else old,upper=4 if up else old,
                paired=3 if down and 4 not in votes else old,
                matched_high=4 if up and 4 in votes else old)


def inputs():
    return core.static(),match.read(),minor.read(),join.evidence()


def prepare():
    static,examples,checks,opinions = inputs()
    trials = {}
    paths = [Path(__file__),OUT/"protocol.md",core.MANIFEST,join.OUT/"sources.json"]
    for src in (match,minor):
        paths += [src.OUT/"requests.json",*src.OUT.glob("*/votes/*.json")]
    for s in core.SPLITS:
        p,m,l,files = join.views(s)
        paths.extend(files)
        path = join.OUT/s/"levels.json"
        paths.append(path)
        js = json.loads(path.read_text())
        for i,r in core.load(s).items():
            old = r[LEV]
            ex = votes(examples,i)
            sample = votes(checks,i)
            judge = [v["level"] for v in votes(opinions,i).values()]
            proposals = dict(gap=m["gap"][i],minimal=p["minimal"][i])
            lo = low(r,anchor.levels(static[i]),sample,ex,judge,proposals)
            mid = middle(r,static[i],ex,judge)
            # The simple historical downgrade has independent Astra and rating support.
            near = p["project"][i]
            past = js["limited"][i] if old==4 and near==old else old
            source = extend(old,near,past)
            candidate = extend(old,source,lo["residual"])
            options = dict(baseline=old,candidate=candidate,**lo,**mid,prior=source,
                           previous=js["limited"][i],validated=extend(old,source,lo["one"],lo["step"]),
                           matched_only=extend(old,source,lo["one"],lo["matched"],lo["step"]),
                           broad=extend(old,candidate,lo["both"],lo["clear"]),
                           nonprivate=extend(old,candidate,mid["paired"]),
                           expanded=extend(old,candidate,mid["lower"],mid["upper"]),
                           extreme=extend(old,candidate,m["extreme"][i]))
            if s not in trials:
                trials[s] = {k:{} for k in options}
            for k,v in options.items():
                trials[s][k][i] = v
    freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
