"""Post-hoc checks on narrow, positive-only corrections; no model calls or fitting."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.model_family import score, run
from experiments.marginal import rules, size_review
from experiments.frozen_actions import compare, lock
from experiments.model_family.run import DOM, DRV

RUN = "20261230-veto-v1"
OUT = run.OUT.parent / RUN
FAMILIES = ("q27", "glm", "gemini", "kimi")


def replace(start, sources, new, strict=False):
    base = frozenset(start)
    if len(base) != 2:
        return start
    expert = Counter(frozenset(r[DOM]) for m,r in sources.items() if m not in ("opus", "deepseek"))
    old = {frozenset(sources[k][DOM]) for k in ("opus", "deepseek")}
    direct = Counter(frozenset(new[m][DOM]) for m in FAMILIES)
    pairs = [p for p,n in direct.items() if n >= 2 and len(p)==2 and len(base & p)==1
             and expert[p] >= 2 and (not strict or p in old)]
    return sorted(pairs[0]) if len(pairs) == 1 else start


def restore(start, parent, new, cutoff):
    a, b = set(start), set(parent)
    if not a < b:
        return start
    dropped, = b-a
    supporters = {m for m in score.DIRECT if dropped in new[m][DRV]}
    if cutoff is None:
        ok = len(supporters) >= 2 or (dropped in new["calibrated"][DRV] and bool(supporters-{"kimi"}))
    else:
        ok = len(supporters) >= cutoff
    return parent if ok else start


def predict(split, src, features):
    previous = score.prior(split)
    parent = json.loads((size_review.OUT/split/"predictions.json").read_text())["joint"]
    arms = dict(previous=previous, any=compare.baseline(split))
    for i,r in previous.items():
        new = {m:src[m][i] for m in src}
        alt = replace(r[DOM],features[i][0],new)
        strict = replace(r[DOM],features[i][0],new,True)
        for name, n in (("veto",None), ("one",1), ("two",2), ("three",3), ("strict",None), ("joint",0)):
            driver = parent[i][DRV] if n == 0 else restore(r[DRV],parent[i][DRV],new,n)
            domain = strict if name == "strict" else alt if name == "veto" else r[DOM]
            arms.setdefault(name,{})[i] = {DOM:domain,DRV:driver}
    return arms


if __name__=="__main__":
    src, features = score.load(), rules.features()
    trials = {s:predict(s,src,features) for s in lock.SPLITS}
    score.evaluate(OUT,"family-veto",trials,[Path(__file__),score.OUT/"sources.json"] +
                   [size_review.OUT/s/"predictions.json" for s in lock.SPLITS])
