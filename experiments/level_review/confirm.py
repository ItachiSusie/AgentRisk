"""Evaluate a blind, independent grade without changing the selected cohorts."""
from pathlib import Path
from . import independent as sol, join
from .collect import core, check, freeze
OUT = sol.OUT


def variants(old,v,third):
    previous = join.score(old,v)
    fixed = previous["corroborated"]
    narrow = previous["unanimous"]
    a = third["level"] if third else old
    backed = third and third["grounded"] and third["confidence"]>=2 and abs(a-old)==1
    strong = backed and third["confidence"]==3
    proposals = [v[k] for k in ("impact_wide","ensemble_consensus","cal_backed","anchor_astra","impact_overlap")]
    count = sum(a==b for b in proposals)
    new = a if backed else old
    extension = new if backed and count else old
    context = new if backed and count>=2 else old
    def extend(base, extra):
        return extra if base==old else base
    return dict(candidate=new if new==v["cal_candidate"] else old,
        direct=a, one=extension, two=context, three=new if count>=3 else old,
        extra=extend(fixed,extension), cautious=extend(fixed,context),
        low=extend(fixed,new if {old,new}=={1,2} else old),
        high=extend(fixed,extension if strong else old),
        strict=extend(narrow,context), middle=extend(fixed,extension if {old,a}=={3,4} else old),
        confirm=fixed if new==fixed else old,
        control=extend(fixed,new if count and new==v["cal_candidate"] else old),
        consensus=extend(previous["calibrated_middle"],context),
        broad=extend(previous["two"],context), isolated=new)


def prepare():
    jobs,masks = sol.plan()
    data = sol.read(jobs)
    trials, paths = join.trials_for(lambda s,i,o,v: variants(o,v,data.get(i) if i in masks[s] else None))
    paths.extend([Path(__file__),Path(join.__file__), OUT/"requests.json", OUT/"coverage.json",
                  OUT/"selection.md", *sorted((OUT/"votes").glob("*.json"))])
    freeze(OUT/"decision.json",dict(inputs=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    core.evaluate(OUT,"level-independent",prepare())
