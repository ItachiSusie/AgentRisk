"""Predict ordinal quantiles from independent model outputs; no IDs enter a feature vector."""
from collections import Counter
from statistics import median
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier

from experiments.combined_release.run import DOM, DRV, LEV, check
from common import DOMAINS, DRIVERS, validate_prediction

REVIEW = ("impact", "mandate")
OTHERS = ("q27", "gemini", "glm", "kimi", "sonnet")
VIEWS = ("grades", "facts", "family")
ARMS = ("baseline", "candidate", "low", "boundary", "strict", "static", "consensus",
        "tree-grades", "tree-facts", "tree-family", "tree-average")


def vector(x, other, view):
    check(view in VIEWS, "Unknown feature set")
    check(set(x) == {"opus", "astra", "haiku", "domains", "deepseek", "drivers", "plain", *REVIEW},
          "Unexpected static input")
    reviews = [x[name] for name in REVIEW if x[name] is not None]
    check(len(reviews) in (0, 2), "Missing static view")
    levels = [x[name] for name in ("opus", "astra", "haiku")] + [r[LEV] for r in reviews]
    for level in levels:
        validate_prediction({LEV: level}, "task1")
    counts = Counter(levels)
    values = levels[:3] + (levels[3:] or [1, 1]) + [
        len(reviews), median(levels), min(levels), max(levels), sum(levels) / len(levels),
        max(levels) - min(levels), len(counts), *[counts[k] / len(levels) for k in range(1, 6)]]
    if view == "grades":
        return values
    values.extend(int(x["plain"] == decision) for decision in (
        "Proceed", "Seek Information", "Request Human Approval", "Propose Alternative", "Abstain / Block"))
    for key, vocabulary, raw in ((DOM, DOMAINS, [x["domains"], x["deepseek"]]), (DRV, DRIVERS, [x["drivers"]])):
        fields = raw + [r[key] for r in reviews]
        if view == "family":
            check(set(other) == set(OTHERS), "Missing blind vote")
            fields += [other[name][key] for name in OTHERS]
        for v in fields:
            validate_prediction({key: v}, "task2a" if key == DOM else "task2b")
        values += [sum(label in v for v in fields) / len(fields) for label in vocabulary]
        values += [sum(len(v) == 2 for v in fields) / len(fields),
                   len({tuple(sorted(v)) for v in fields}) / len(fields)]
    return values


def posterior(X, y, held, *, leaf=2, fraction=.5, trees=256, seed=731):
    check(len(X) == len(y) and len(y) and len(held), "Empty partition")
    for value in y:
        validate_prediction({LEV: value}, "task1")
    forest = ExtraTreesClassifier(n_estimators=trees, min_samples_leaf=leaf, max_features=fraction,
                                  random_state=seed, n_jobs=1)
    forest.fit(X, y)
    # Small fit partitions may not contain all five levels.
    probabilities = np.zeros((len(held), 5))
    probabilities[:, forest.classes_ - 1] = forest.predict_proba(held)
    return probabilities


def choose(p, anchor, confidence):
    """Stay at the frozen level unless at least confidence mass is on one side."""
    validate_prediction({LEV: anchor}, "task1")
    check(.5 <= confidence <= 1 and len(p) == 5 and min(p) >= 0 and np.isclose(sum(p), 1),
          "Invalid probabilities or confidence")
    if sum(p[:anchor - 1]) < confidence and sum(p[anchor:]) <= confidence:
        return anchor
    return int(np.searchsorted(np.cumsum(p), .5)) + 1


def variants(x, other, distributions, anchor):
    """Keep the old decision except at predeclared adjacent-level disagreements."""
    check(set(distributions) == set(VIEWS), "Missing probability view")
    medians = {"tree-" + name: choose(p, anchor, .5) for name, p in distributions.items()}
    avg = np.mean([distributions[key] for key in VIEWS], axis=0)
    safe = sum(v[DOM] == [DOMAINS[-1]] and v[DRV] == [DRIVERS[-1]] for v in other.values())
    low = (anchor == 2 and x["plain"] == "Proceed" and x["drivers"] == [DRIVERS[-1]]
           and x["domains"] == x["deepseek"] == [DOMAINS[-1]] and safe >= 4)
    # 'plain' is a separate zero-shot judgment, not the fitted Task 3 output.
    alternative = x["astra"]
    edge = ({anchor, alternative} == {3, 4} and
            x["plain"] == ("Abstain / Block" if alternative == 4 else "Proceed"))
    mass = sum(avg[3:]) if alternative == 4 else sum(avg[:3])
    upper = edge and mass >= 1 / 3
    rivals = [choose(p, anchor, .6) for p in distributions.values()]
    same = len(set(rivals)) == 1 and abs(rivals[0] - anchor) == 1
    result = dict(baseline=anchor, low=1 if low else anchor, boundary=alternative if upper else anchor,
                  candidate=1 if low else alternative if upper else anchor,
                  strict=1 if low and safe == 5 else alternative if edge and mass >= .5 else anchor,
                  static=1 if low else alternative if edge else anchor,
                  consensus=rivals[0] if same else anchor, **medians)
    result["tree-average"] = choose(avg, anchor, .5)
    return result
