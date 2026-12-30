"""Compare fresh blinded judgments with independent historical views."""
from collections import Counter, defaultdict
from pathlib import Path
from . import effect
from .effect import core, ROOT, check
from experiments.boundary_local import followup
from experiments.boundary_pairs import run as pairs
from experiments.severity_review.release import read
from common import DOMAINS

OUT = ROOT/"results/analysis/boundary-review/20261230-boundary-merge-v1"
PREFIX = "boundary-merge"


def valid(v):
    return v is not None and v["grounded"] and v["confidence"]>=2


def variants(old,st,opinions,hist,vote,system):
    out = {}
    opp = 7-old
    family = pairs.family_votes(hist)
    views = {k:v for k,v in opinions.items() if valid(v)}
    for k in effect.MODELS:
        v = views.get(k)
        out["only_"+k] = bool(v and v["level"]==opp)
    positive = [v for v in views.values() if v["level"]==opp]
    n = len(positive)
    neg = len(views)-n
    direct = sum(v["immediate"] and v["magnitude"]!="limited" for v in positive)
    minor = sum(v["magnitude"]=="limited" for v in positive)
    backed = family[opp]>0
    move = n>=2 and backed
    unopposed = n>=2 and neg==0
    serious = direct>=2 if opp==4 else minor>=2
    matched = family[opp]>=2 and family[old]==0
    safety = DOMAINS[0] in st["domains"]
    historical = vote!=old and not safety
    scoped = system!=old
    combined = historical or scoped
    out.update(baseline=False,candidate=move,full=n==3,unanimous=unopposed,
               backed=unopposed and backed,twice=unopposed and matched,
               absolute=serious and unopposed and backed,
               higher=move and old==3,lower=move and old==4,high_all=n==3 and old==3,
               low_all=n==3 and old==4,high_direct=old==3 and direct>=2 and matched,
               low_limited=old==4 and minor>=2 and matched,
               historical=historical,system=scoped,union=combined,
               system_only=combined and not safety,
               confirmed=combined and n>=1,majority=combined and n>neg,
               double=combined and n>=2,
               keep=historical or (scoped and n>neg),
               mixed=historical or (scoped and n>=1),
               narrow=(historical and n>=1) or (scoped and n>=2),
               evidence=combined and neg==0 and n>=1,
               unanimous_only=combined and unopposed,
               strong=combined and (unopposed or serious),
               without_health=not safety and (historical or (scoped and n>=1)))
    return {name:opp if ok and old in (3,4) else old for name,ok in out.items()}


def prepare():
    panels,masks,_,_ = pairs.read()
    responses = effect.read()
    static = core.static()
    paths = [Path(__file__),core.MANIFEST,OUT/"protocol.md",effect.OUT/"requests.json",
             *effect.OUT.glob("*/votes/*.json")]
    for m in (pairs,followup):
        paths.append(m.OUT/"sources.json")
        core.lock.verify_paths(read(paths[-1])["files"])
    trials = {}
    for s in core.SPLITS:
        p,q = [m.OUT/s/"levels.json" for m in (pairs,followup)]
        paths.extend([p,q])
        a,b = read(p),read(q)
        check(a["baseline"]==b["baseline"]==core.baseline(s),"Changed baseline")
        trial = defaultdict(dict)
        for i,old in a["baseline"].items():
            votes = pairs.evidence(panels,masks,s,i)
            views = {k:d.get(i) for k,d in responses.items()}
            values = variants(old,static[i],views,votes,a["votes"][i],b["agreement"][i])
            for name,value in values.items():
                trial[name][i] = value
        trials[s] = dict(trial)
    core.freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
