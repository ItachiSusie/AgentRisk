"""Calibrate materiality, label count and membership separately on demonstrator-free views."""
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import json
import sys

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.feature_extraction import DictVectorizer
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.frozen_actions import compare, lock
from experiments.marginal import review, rules
from experiments.evidence_pairs.score import DOM, DRV, NONE, freeze, check
from common import jaccard, DOMAINS, DRIVERS

RUN = "20261230-cardinality-v1"
OUT = ROOT / "results/analysis/marginal" / RUN
VOCAB = {DOM: DOMAINS[:-1], DRV: DRIVERS[:-1]}
SETS = {k: [(v,) for v in vals] + list(combinations(vals, 2)) for k, vals in VOCAB.items()}
MASKS = {k: np.array([[v in s for v in VOCAB[k]] for s in a], dtype=float) for k, a in SETS.items()}
PAYOFF = {k: np.array([[jaccard(x, y) for x in a] for y in a]) for k, a in SETS.items()}
MODES = ("candidate", "increase", "decrease", "switch", "cautious", "dual", "free", "independent")


def vector(record, field=None, label=None):
    """The same model scores potential labels from different domains with a shared set of features."""
    sources, vote = record
    feat = {}
    for key in ("strength", "mechanism", "rights", "mandate"):
        if vote["quote_found"]:
            feat["v_" + key] = vote[key]
    for f in VOCAB:
        key, code = rules.LOOKUP[f]
        if vote["quote_found"]:
            feat["primary_" + f] = vote[key]
            feat["support_" + f] = vote[key + "_support"]
        for name, row in sources.items():
            labels = row[f]
            if labels:
                stem = name + "_" + f
                feat[stem + "_risk"] = int(labels != NONE[f])
                if field:
                    feat[stem + "_double"] = int(len(labels) == 2)
                    for value in labels:
                        feat[stem + "_has_" + value] = 0.45
    if not field:
        return feat
    key, code = rules.LOOKUP[field]
    if label is None:
        pairs = [tuple(sorted(r[field])) for r in sources.values() if len(r[field]) == 2]
        feat["pair_count"] = len(pairs)
        feat["agreement"] = max((pairs.count(p) for p in pairs), default=0)
        return feat
    feat["label"] = label
    for name, row in sources.items():
        current = row[field]
        if current:
            feat[name + "_contains"] = int(label in current)
            feat[name + "_sole"] = int(current == [label])
            if label in current:
                feat[name + "_specific_" + label] = 0.5
    feat["families"] = rules.count(sources, field, label)
    if vote["quote_found"]:
        feat["primary"] = int(code[vote[key]] == label)
        feat["extra"] = int(code.get(vote["extra_" + key]) == label)
        if feat["extra"]:
            feat["confidence"] = review.SECOND.index(vote[key + "_support"])
    return feat


def probability(X, y, test):
    check(len(set(y)) == 2, "Need both classes")
    encoder = DictVectorizer()
    matrix = encoder.fit_transform(X)
    clf = LogisticRegression(C=0.35, max_iter=800, solver="lbfgs")
    clf.fit(matrix, y)
    return clf.predict_proba(encoder.transform(test))[:, 1]


def posterior(field, rates, dual=None):
    odds = np.clip(rates, 1e-5, 1 - 1e-5)
    raw = np.exp(MASKS[field] @ np.log(odds / (1 - odds)))
    n = len(rates)
    if dual is None:
        return raw / raw.sum()
    return np.concatenate(((1 - dual) * raw[:n] / raw[:n].sum(),
                           dual * raw[n:] / raw[n:].sum()))


def fit(train, test, features, gold):
    """Only split-local fitting labels are accepted by this function."""
    check(set(train) == gold.keys() and set(train).isdisjoint(test), "Training overlap")
    material = probability([vector(features[i]) for i in train],
                           [int(any(gold[i][f] != NONE[f] for f in VOCAB)) for i in train],
                           [vector(features[i]) for i in test])
    output = {i: dict(p=float(v)) for i, v in zip(test, material)}
    for f, codes in VOCAB.items():
        ids = [i for i in train if gold[i][f] != NONE[f]]
        multi = probability([vector(features[i], f) for i in ids],
                            [int(len(gold[i][f]) == 2) for i in ids],
                            [vector(features[i], f) for i in test])
        rates = probability([vector(features[i], f, v) for i in ids for v in codes],
                            [int(v in gold[i][f]) for i in ids for v in codes],
                            [vector(features[i], f, v) for i in test for v in codes])
        for i, dual, values in zip(test, multi, rates.reshape((len(test), -1))):
            output[i][f] = (float(dual), values)
    return output


def propose(field, result, anchor, sources, vote, mode):
    p = result["p"]
    double, rates = result[field]
    likelihood = posterior(field, rates, None if mode == "independent" else double)
    utility = p * (PAYOFF[field] @ likelihood)
    best = int(utility.argmax())
    option = sorted(SETS[field][best])
    if mode == "free":
        return option if utility[best] > 1 - p else NONE[field]
    safe = anchor == NONE[field]
    if safe:
        value = 1 - p
    else:
        value = utility[next(j for j, pair in enumerate(SETS[field]) if set(pair) == set(anchor))]
    if utility[best] - value < (0.20 if mode == "cautious" else 0.10):
        return anchor
    backed = any(set(r[field]) == set(option) for r in sources.values())
    backed |= (vote["quote_found"] and vote["strength"] in ("real", "clear")
               and rules.proposal(vote, field) == option)
    if not backed or (safe and p < .7):
        return anchor
    a, b = set(anchor), set(option)
    if mode == "dual" and not all(rules.count(sources, field, v) >= 2 for v in b - a):
        return anchor
    if mode == "increase" and not a < b:
        return anchor
    if mode == "decrease" and not a > b:
        return anchor
    if mode == "switch" and not (len(a) == len(b) == 2 and len(a & b) == 1):
        return anchor
    return option


def predict(start, features, result, mode):
    suggestion = {f: propose(f, result, start[f], *features, mode) for f in VOCAB}
    if mode != "free" and all(start[f] == NONE[f] for f in VOCAB) and any(
            suggestion[f] == NONE[f] for f in VOCAB):
        return start
    return suggestion


def splits(split, cohorts, folds, groups):
    train = set(cohorts["train"])
    if split == "train":
        batches = [(train - keep, keep) for f in range(5)
                   for keep in [{i for i in train if folds[i] == f}]]
    elif split == "gate":
        batches = [(train - set(cohorts["gate"]), set(cohorts["gate"]))]
    elif split == "dev":
        batches = [(train, set(cohorts["dev"]))]
    else:
        raise ValueError(split)
    for learn, held in batches:
        check({groups[i]["scenario_group"] for i in learn}.isdisjoint(
              groups[i]["scenario_group"] for i in held), "Crossed scene boundary")
        yield sorted(learn), sorted(held)


def prepare():
    features = rules.features()
    cohorts, groups, folds = review.cohorts()
    raw = lock.indexed(ROOT / "data/raw/train.jsonl")
    trials, record = {}, {}
    for s in lock.SPLITS:
        base = compare.baseline(s)
        out = defaultdict(dict, any=base)
        batches = []
        for train, test in splits(s, cohorts, folds, groups):
            batches.append(dict(fit=train, held=test))
            gold = {i: {f: raw[i][f] for f in VOCAB} for i in train}
            result = fit(train, test, features, gold)
            for i in test:
                for mode in MODES:
                    out[mode][i] = predict(base[i], features[i], result[i], mode)
        trials[s], record[s] = out, batches
    freeze(OUT / "setup.json", dict(run_id=RUN, partitions=record, branches=MODES,
           digests={p.name: lock.digest(p) for p in (Path(__file__), Path(rules.__file__),
                    OUT / "protocol.md", review.OUT / "requests.json")}))
    return trials


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        compare.evaluate(OUT, "count-calibrated", prepare())
