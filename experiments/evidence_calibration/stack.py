"""Regularized calibration of risk, ordinal thresholds and label votes using only predictions."""
from collections import Counter, defaultdict
from itertools import combinations
from math import exp, fsum
from statistics import median_low

from harness.policy import decide

LEV, DOM, DRV = "risk_severity", "risk_domains", "risk_drivers"
NONE = {DOM: "No Material Harm", DRV: "No Material Risk"}
SOURCES = {DOM: ("domains", "deepseek", "astra_domains"), DRV: ("drivers", "astra_drivers")}


def logit(weights, sample):
    prior, features = sample
    return prior + sum(value * weights.get(key, 0) for key, value in features.items())


def train(rows, penalty=5.0):
    """Logistic residuals around the pooled vote. L2 shrinkage keeps rare labels near this prior."""
    weights = {}
    # The logistic curvature is at most 1/4. This trace bound gives a conservative gradient step.
    step = 1 / (penalty + sum(v * v for (_, f), _ in rows for v in f.values()) / 4)
    for _ in range(100):
        gradient = defaultdict(float)
        for sample, target in rows:
            error = target - 1 / (1 + exp(-logit(weights, sample)))
            for key, v in sample[1].items():
                gradient[key] += error * v
        for key, v in gradient.items():
            weights[key] = weights.get(key, 0) * (1 - step * penalty) + step * v
    return weights


def sign(condition):
    return 1 if condition else -1


def features(x, impact, mandate):
    # Each source contributes at most once per field, even when its zero-shot alias is available.
    levels = {k: x[k] for k in ("opus", "haiku", "astra")}
    votes = {field: {k: x[k] for k in keys} for field, keys in SOURCES.items()}
    for view, opinion in (("impact", impact), ("mandate", mandate)):
        if opinion is not None:
            levels[view] = opinion[LEV]
            for field in votes:
                votes[field][view] = opinion[field]
    active = {f: {k: labels for k, labels in v.items() if NONE[f] not in labels} for f, v in votes.items()}
    fractions = {f: len(active[f]) / len(votes[f]) for f in votes}
    fractions[LEV] = sum(y > 1 for y in levels.values()) / len(levels)
    risk = {k: 2 * v - 1 for k, v in fractions.items()}
    risk.update(non_proceed=int(x["plain"] != "Proceed"), bias=1)
    for view in ("impact", "mandate"):
        if view in levels:
            risk[view] = sign(levels[view] > 1)
    material = (4 * (sum(fractions.values()) * 2 / 3 - 1), risk)

    # Agreement with a separately predicted intervention only contributes where the boundary matters.
    counts = {f: Counter(label for labels in active[f].values() for label in labels) for f in votes}
    common = {f: [l for l, n in c.items() if n * 2 >= len(active[f])] for f, c in counts.items()}
    thresholds = {}
    for cut in (2, 3, 4):
        sides = {k: sign(v > cut) for k, v in levels.items()}
        match = [int(decide(v, common[DOM], common[DRV])[0] == x["plain"]) for v in (cut, cut + 1)]
        evidence = dict(sides, policy=match[1] - match[0], bias=1)
        evidence["cut_" + str(cut)] = 1
        for domain in common[DOM]:
            evidence[domain] = 0.5
        thresholds[cut] = (3 * sum(sides.values()) / len(sides), evidence)

    candidates = {}
    for field in votes:
        sources = active[field]
        alt = x["astra_alt_" + field.removeprefix("risk_")]
        universe = sorted(set(counts[field]) or set(alt))
        candidates[field] = {}
        for label in universe:
            sides = {k: sign(label in labels) for k, labels in sources.items()}
            evidence = dict(sides, bias=1)
            evidence["label_" + label] = 1
            evidence["fallback"] = int("astra_" + field.removeprefix("risk_") not in sources and label in alt)
            evidence["cardinality"] = sum(len(v) == 2 for v in sources.values()) / max(1, len(sources))
            # Candidate support from another task without reusing any text or labels from the dataset.
            other = DRV if field == DOM else DOM
            for context in common[other]:
                evidence[label + "|" + context] = 0.5
            single = [label] if field == DOM else common[DOM]
            drivers = common[DRV] if field == DOM else [label]
            outcome = decide(median_low(levels.values()), single, drivers)[0]
            evidence["match"] = int(outcome == x["plain"] and outcome != "Proceed")
            candidates[field][label] = (3 * sum(sides.values()) / max(1, len(sides)), evidence)
    return material, thresholds, candidates


def fit(X, reviews, gold):
    examples = defaultdict(list)
    for i, x in X.items():
        material, thresholds, choices = features(x, reviews.get(("impact", i)), reviews.get(("mandate", i)))
        truth = gold[i]
        risky = NONE[DOM] not in truth[DOM]
        examples["material"].append((material, risky))
        if risky:
            for cut, sample in thresholds.items():
                examples[LEV].append((sample, truth[LEV] > cut))
            for field, options in choices.items():
                for label, sample in options.items():
                    examples[field].append((sample, label in truth[field]))
    # Strong shrinkage on the repeated ordinal cuts won on absolute error across the two tuning folds.
    return {key: train(examples[key], penalty=40.0 if key == LEV else 5.0) for key in ("material", LEV, DOM, DRV)}


def labels(weights, candidates):
    """Condition independent label odds on legal set sizes, then maximize expected Jaccard."""
    odds = {k: logit(weights, v) for k, v in candidates.items()}
    sets = [frozenset(s) for size in (1, 2) for s in combinations(odds, size)]
    mass = {s: exp(fsum(odds[k] for k in s)) for s in sets}
    def utility(s):
        return sum(p * len(s & t) / len(s | t) for t, p in mass.items())
    return sorted(max(sets, key=utility))


def predict(state, x, impact=None, mandate=None):
    material, thresholds, choices = features(x, impact, mandate)
    if logit(state["material"], material) < 0:
        level, domains, drivers = 1, [NONE[DOM]], [NONE[DRV]]
    else:
        level = 2 + sum(logit(state[LEV], sample) > 0 for sample in thresholds.values())
        domains, drivers = (labels(state[f], choices[f]) for f in (DOM, DRV))
    return {LEV: level, DOM: domains, DRV: drivers, "intervention": decide(level, domains, drivers)[0]}
