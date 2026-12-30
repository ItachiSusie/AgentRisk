"""Empirical shrinkage of ordinal reliability at each of four decision boundaries."""
from collections import defaultdict
from statistics import mean
import numpy as np

from experiments.combined_release.run import LEV, check
from common import DOMAINS, DRIVERS, validate_prediction


def levels(row, votes):
    check(set(votes) == {"sol", "kimi", "opus", "nv"}, "Missing policy panels")
    check(set(row) == {"opus", "haiku", "astra", "impact", "mandate", "domains", "deepseek", "drivers", "plain"},
          "Unexpected static feature keys")
    pooled = {"claude": [row["opus"], row["haiku"]], "openai": [row["astra"]], "kimi": []}
    for name in ("impact", "mandate"):
        if row[name]:
            pooled["openai"].append(row[name][LEV])
    old = {k: list(v) for k, v in pooled.items() if v}
    new = {}
    for name, record in votes.items():
        if record is None:
            continue
        value, grounded, confidence = record
        validate_prediction({LEV: value}, "task1")
        if not grounded or confidence < 2:
            continue
        family = {"sol": "openai", "kimi": "kimi"}.get(name, "claude")
        new.setdefault(family, []).append(value)
        pooled[family].append(value)
    return old, new, {k: v for k, v in pooled.items() if v}


def direction(values, cut):
    """Abstain for tied panels. The two Opus versions get at most one vote."""
    signs = sum(1 if n > cut else -1 for n in values)
    return (signs > 0) - (signs < 0)


def evidence(row, votes):
    old, new, combined = levels(row, votes)
    safe = (row["drivers"] == [DRIVERS[-1]] and row["domains"] == row["deepseek"] == [DOMAINS[-1]]
            and row["plain"] == "Proceed")
    def summary(panel, cut):
        total = sum(direction(values, cut) for values in panel.values())
        return (total > 0) - (total < 0)
    samples = []
    for cut in range(1, 5):
        opinions = tuple((name, d) for name, values in combined.items() if (d := direction(values, cut)))
        shape = (summary(old, cut), summary(new, cut), bool(cut == 1 and safe))
        samples.append((opinions, shape))
    return tuple(samples)


def fit(samples, truth):
    """For each side of a cut, count how often the true severity exceeds the cut."""
    check(samples.keys() == truth.keys() and truth, "Unexpected training labels")
    pooled, by_cut, local = (defaultdict(lambda: [0, 0]) for _ in range(3))

    def update(cell, outcome):
        cell[0] += int(outcome)
        cell[1] += 1

    for i, rows in samples.items():
        validate_prediction({LEV: truth[i]}, "task1")
        for cut, (opinions, shape) in enumerate(rows, start=1):
            event = truth[i] > cut
            update(local[cut, shape], event)
            for name, side in opinions:
                update(pooled[name, side], event)
                update(by_cut[cut, name, side], event)
    return dict(pooled), dict(by_cut), dict(local)


def estimate(state, features):
    """Pool sparse boundaries toward all-cut reliability, then condition on joint agreement."""
    pooled, by_cut, local = state
    raw = []
    for cut, (opinions, shape) in enumerate(features, start=1):
        probabilities = []
        for name, side in opinions:
            k, n = pooled.get((name, side), (0, 0))
            parent = (k + 1) / (n + 2)
            k, n = by_cut.get((cut, name, side), (0, 0))
            probabilities.append((k + 6 * parent) / (n + 6))
        prior = mean(probabilities) if probabilities else .5
        k, n = local.get((cut, shape), (0, 0))
        raw.append((k + 4 * prior) / (n + 4))
    # Project inconsistent adjacent cumulative probabilities onto decreasing sequences.
    blocks = []
    for x in raw:
        blocks.append([x, 1])
        while len(blocks) > 1 and blocks[-2][0] < blocks[-1][0]:
            y, b = blocks.pop()
            x, a = blocks.pop()
            blocks.append([(x * a + y * b) / (a + b), a + b])
    return np.array([x for x, n in blocks for _ in range(n)])


def median_level(probabilities):
    return 1 + sum(int(p > .5) for p in probabilities)


ARMS = ("baseline", "candidate", "strict", "low", "high", "gap", "wide", "tree",
        "simple", "all", "extreme")


def variants(row, votes, probabilities, anchor, forest):
    """The two cross-fitted reference decisions enter only here, after calibration."""
    for grade in (anchor, forest):
        validate_prediction({LEV: grade}, "task1")
    check(len(probabilities) == 4 and all(0 <= p <= 1 for p in probabilities)
          and all(l >= r for l, r in zip(probabilities, probabilities[1:])), "Invalid cumulative probabilities")
    previous, new, grouped = levels(row, votes)
    proposed = median_level(probabilities)
    step = (proposed > anchor) - (proposed < anchor)
    next_grade = anchor + step
    cut = min(anchor, next_grade)
    mass = (probabilities[cut - 1] if step > 0 else 1 - probabilities[cut - 1]) if step else 0.

    def count(groups):
        return sum(direction(p, cut) == step for p in groups.values()) if step else 0

    fresh, pooled, older = count(new), count(grouped), count(previous)
    conservative = fresh >= 2 and pooled >= 2 and older >= 1 and mass >= .6
    # Two or more grades apart: seek a conservative correction, never jump to that prediction.
    big_gap = abs(proposed - anchor) >= 2 and fresh >= 2 and mass >= .5
    take = conservative or big_gap
    agreement = fresh >= 2 and forest == next_grade
    extreme = (anchor == 4 and sum(min(panel) == 5 for panel in new.values()) >= 2
               and sum(max(panel) == 5 for panel in previous.values()) >= 2)
    result = dict(baseline=anchor, candidate=next_grade if take else anchor,
                  strict=next_grade if conservative and fresh == 3 else anchor,
                  low=next_grade if conservative and cut == 1 else anchor,
                  high=next_grade if conservative and cut > 1 else anchor,
                  gap=next_grade if big_gap else anchor,
                  wide=next_grade if fresh >= 2 and pooled >= 2 else anchor,
                  tree=next_grade if take or agreement else anchor,
                  simple=next_grade if fresh >= 2 else anchor,
                  all=proposed, extreme=5 if extreme else anchor)
    return result
