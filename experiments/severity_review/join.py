"""Join old evidence under the new comparator, before adding new model judgments."""
import json
from pathlib import Path
from experiments.severity_lock import core
from experiments.severity_lock.core import check, freeze, ROOT, LEV, DOM, DRV, INT
from experiments.severity_policy import run as policy
from experiments.severity_model import run as model
from experiments.level_review import release, anchor
from experiments.action_review import collect, boundary

OUT = ROOT/"results/analysis/severity-review/20261230-severity-join-v1"
PREFIX = "severity-join"


def evidence():
    return {**collect.read(),**boundary.read()}


def views(s):
    files = [d/s/"levels.json" for d in (policy.OUT,model.OUT,release.OUT)]
    p,m,l = [json.loads(path.read_text()) for path in files]
    check(p["baseline"]==m["baseline"]==l["candidate"]==core.baseline(s),"Changed level comparator")
    return p,m,l,files


def extend(old,*changes):
    return next((v for v in changes if v!=old),old)


def variants(old,p,m,l,extra,static):
    near = p["project"]
    low = p["minimal"]
    prior = l["expanded"]
    votes = [v["level"] for v in extra if v and v["grounded"] and v.get("confidence",v.get("certainty"))>=2]
    count = votes.count(prior)
    balanced = count>=2 and count*2>=len(votes)
    direct = prior if balanced else old
    support = prior if count>=1 and anchor.levels(static).count(prior)>=2 else old
    combined = extend(old,near,low)
    conservative = extend(old,near,p["conservative"])
    return dict(baseline=old,candidate=extend(old,combined,direct),policy=combined,
                past=prior,expanded=extend(old,combined,prior),limited=extend(old,combined,support),
                protected=extend(old,conservative,direct),grade=direct,large=extend(old,combined,m["gap"]),
                high=extend(old,combined,m["extreme"]),without_policy=extend(old,low,direct),
                without_low=extend(old,near,direct))


def prepare():
    votes = evidence()
    st = core.static()
    trials = {}
    paths = [Path(__file__),OUT/"protocol.md",core.MANIFEST]
    for s in core.SPLITS:
        p,m,l,files = views(s)
        paths.extend(files)
        for i,old in p["baseline"].items():
            a = variants(old,*[{k:v[i] for k,v in panel.items()} for panel in (p,m,l)],
                         [v.get(i) for v in votes.values()],st[i])
            if s not in trials:
                trials[s] = {k:{} for k in a}
            for k,v in a.items():
                trials[s][k][i] = v
    freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
