"""Conservative extension across precomputed judgments. Do not access gold in prepare()."""
import json
from pathlib import Path
from . import collect, independent as sol, join, confirm, repeat
from .collect import core, check, freeze
OUT = collect.OUT.parent/"20261230-level-support-v1"


def variants(old, v, review, retest):
    base = join.score(old,v)
    signal = confirm.variants(old,v,review)
    prev, strict = base["corroborated"], base["unanimous"]
    def extend(kept, new):
        return new if kept==old else kept
    plus = signal["three"]
    conditional = signal["two"]
    direct = review and review["confidence"]==3
    eligible = conditional if direct else old
    anchored = conditional if conditional == v["anchor_astra"] else old
    backed = conditional if conditional == v["cal_backed"] else old
    return dict(candidate=extend(prev,plus), without_sol=prev,
                alternate=extend(strict,plus), strict=extend(retest,plus),
                selective=extend(prev,eligible), strong=extend(prev,plus if direct else old),
                middle=extend(prev,plus if {old,plus}=={3,4} else old),
                anchored=extend(prev,anchored), calibrated=extend(prev,backed),
                mixed=extend(prev,join.agree(old,anchored,backed,count=2)),
                dual=extend(prev,join.agree(old,plus,base["two"],count=2)),
                direct=extend(prev,plus if plus==v["impact_wide"] else old))


def prepare():
    jobs,masks = sol.plan()
    data = sol.read(jobs)
    retest = {s:json.loads((repeat.OUT/s/"levels.json").read_text())["candidate"] for s in core.SPLITS}
    trials, paths = join.trials_for(
        lambda s,i,o,v: variants(o,v,data.get(i) if i in masks[s] else None,retest[s][i]))
    paths.extend([Path(__file__), Path(join.__file__), Path(confirm.__file__), OUT/"protocol.md",
                  sol.OUT/"decision.json", repeat.OUT/"decision.json",
                  *(repeat.OUT/s/"levels.json" for s in core.SPLITS)])
    freeze(OUT/"decision.json",dict(inputs=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    core.evaluate(OUT,"level-support",prepare())
