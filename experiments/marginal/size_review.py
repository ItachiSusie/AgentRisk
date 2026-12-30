"""Review label counts on untouched positive driver sets only."""
import json
from pathlib import Path
import sys
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.frozen_actions import compare, lock
from experiments.marginal import crosscheck, review, rules
from experiments.evidence_pairs.score import DOM, DRV, NONE, freeze, check

RUN = "20261230-size-review-v1"
OUT = ROOT / "results/analysis/marginal" / RUN


def edit(original, joint, shorter, longer, vote):
    current = set(joint)
    variants = {k: joint for k in ("candidate", "reduce", "extend", "strict")}
    if set(original) != current or joint == NONE[DRV]:
        return variants
    if shorter != NONE[DRV] and set(shorter) < current:
        variants["candidate"] = variants["reduce"] = shorter
        if vote["quote_found"] and set(rules.proposal(vote, DRV)) == set(shorter):
            variants["strict"] = shorter
    elif current < set(longer):
        variants["candidate"] = variants["extend"] = variants["strict"] = longer
    return variants


def predict(split, votes):
    def load(out):
        return json.loads((out / split / "predictions.json").read_text())
    x = load(crosscheck.OUT)
    shrink = load(review.OUT.parent / "20261230-cardinality-v1")["decrease"]
    expand = load(review.OUT)["expand"]
    check(shrink.keys() == expand.keys() == x["joint"].keys(), "Unequal coverage")
    arms = defaultdict(dict)
    for i, row in x["joint"].items():
        for name in ("any", "joint"):
            arms[name][i] = {k: x[name][i][k] for k in (DOM, DRV)}
        offers = edit(x["any"][i][DRV], row[DRV], shrink[i][DRV], expand[i][DRV], votes[i])
        for name, driver in offers.items():
            arms[name][i] = {DOM: row[DOM], DRV: driver}
    return arms


if __name__ == "__main__":
    votes = rules.reviews()
    trials = {s: predict(s, votes) for s in lock.SPLITS}
    freeze(OUT / "sources.json", dict(run_id=RUN, sources=[crosscheck.RUN, "20261230-cardinality-v1", review.RUN],
                                     script=lock.digest(Path(__file__)), lock=lock.RUN))
    compare.evaluate(OUT, "size-review", trials)
