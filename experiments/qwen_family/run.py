"""CPU-only probes of frozen Qwen features under the existing Task 1/3 lock."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.frozen_actions import compare, lock
from experiments.evidence_pairs.score import check, freeze, GROUP_FILE
from experiments.fixed_level import qwen
from common import jaccard

RUN = "20261230-qwen-family-v1"
OUT = ROOT / "results/analysis/qwen-family" / RUN
REFERENCE = ROOT / "results/analysis/marginal/20261230-size-review-v1"
ARMS = ("raw", "arbiter", "guarded", "consensus")


def partitions(cohort, groups):
    folds = json.loads((ROOT / "data/splits/train_cv5_folds.json").read_text())["folds"]
    train, gate, dev = (set(cohort[key]) for key in ("train", "gate", "dev"))
    check((len(train), len(gate), len(dev)) == (434, 253, 143), "Cohort changed")
    check(gate == {i for i in train if folds[i] >= 2}, "Gate changed")
    plan = [("gate", train - gate, gate), ("dev", train, dev)]
    for fold in range(5):
        held = {i for i in train if folds[i] == fold}
        plan.append(("train", train - held, held))
    for split, fit, test in plan:
        check(fit.isdisjoint(test) and fit and test, "Invalid partitions")
        check({groups[i]["scenario_group"] for i in fit}.isdisjoint(
              groups[i]["scenario_group"] for i in test), "Scenario leakage")
        yield split, sorted(fit), sorted(test)


def kernels(cache, ids):
    for path, expected in qwen.DIGESTS.items():
        check(lock.digest(cache / path.name) == expected, "Qwen feature source changed")
    meta = json.loads((cache / "meta.json").read_text())
    check(meta["tasks"] == ["task1", "task2a", "task2b", "task3"], "Task order changed")
    for split, expected in meta["data_sha256"].items():
        check(lock.digest(ROOT / "data/raw" / (split + ".jsonl")) == expected, "Data changed")
    with np.load(cache / "features.npz", allow_pickle=False) as rows:
        index = {str(i): k for k, i in enumerate(rows["ids"])}
        check(len(index) == len(rows["ids"]) and set(ids) <= index.keys(), "Missing features")
        order = [index[i] for i in ids]
        result = {}
        for task, field in compare.FIELDS.items():
            k = meta["tasks"].index(task)
            h = qwen.unit(rows["h"][order, k].astype(float) * rows["norm_weight"])
            x = qwen.unit(rows["x"][order, k].astype(float))
            result[field] = (h @ h.T + x @ x.T) / 2
    return result


def coordinates(kernel, tr, te):
    """Fit the center and basis on training rows only. Held-out rows project independently."""
    mean = kernel[:, tr].mean(axis=1)
    centered = kernel - mean[:, None] - mean[None, :] + mean[tr].mean()
    norms = np.sqrt(np.maximum(np.diag(centered), 1e-14))
    centered /= np.outer(norms, norms)
    basis = np.linalg.cholesky(centered[np.ix_(tr, tr)] + 1e-6 * np.eye(len(tr)))
    return basis, np.linalg.solve(basis, centered[np.ix_(tr, te)]).T


def fit_probability(x, y, test):
    from sklearn.linear_model import LogisticRegression
    if len(np.unique(y)) < 2:
        return np.full(len(test), (np.sum(y) + 1) / (len(y) + 2))
    model = LogisticRegression(C=8, solver="lbfgs", max_iter=500, tol=1e-7)
    return model.fit(x, y).predict_proba(test)[:, 1]


def distribution(risk, double, membership):
    odds = membership / np.maximum(1 - membership, 1e-12)
    pairs = np.column_stack([odds[:, i] * odds[:, j] for i, j in combinations(range(odds.shape[1]), 2)])
    one = odds / odds.sum(axis=1, keepdims=True)
    two = pairs / pairs.sum(axis=1, keepdims=True)
    return np.column_stack([1 - risk, one * (risk * (1 - double))[:, None], two * (risk * double)[:, None]])


def utilities(kernel, tr, te, vocab, labels):
    x, test = coordinates(kernel, tr, te)
    positive = np.array([vocab[-1] not in row for row in labels])
    check(positive.any(), "Missing positive labels")
    risk = fit_probability(x, positive, test)
    targets = np.array([[tag in row for tag in vocab[:-1]] for row in labels])[positive]
    double = fit_probability(x[positive], targets.sum(axis=1) == 2, test)
    membership = np.column_stack([fit_probability(x[positive], y, test) for y in targets.T])
    prob = distribution(risk, double, membership)
    answers = [(vocab[-1],)] + [(tag,) for tag in vocab[:-1]] + list(combinations(vocab[:-1], 2))
    reward = np.array([[jaccard(a, b) for a in answers] for b in answers])
    return [dict(zip(answers, row)) for row in prob @ reward]


def choose(scores, current, other):
    raw = max(scores, key=scores.get)
    payoff = {frozenset(key): val for key, val in scores.items()}
    a, b, p = map(frozenset, (current, other, raw))
    change = bool(a & p) and len(a ^ p) == 1 and payoff[p] - payoff[a] >= .20
    return dict(raw=list(raw), arbiter=other if payoff[b] - payoff[a] >= .05 else current,
                guarded=list(raw) if change else current, consensus=other if p == b else current)


def references(split):
    any_labels = compare.baseline(split)
    data = json.loads((REFERENCE / split / "predictions.json").read_text())
    current = {i: {f: r[f] for f in compare.FIELDS.values()} for i, r in data["candidate"].items()}
    check(compare.join(split, current) == data["candidate"], "Primary reference changed")
    check(compare.join(split, any_labels) == data["any"], "Secondary reference changed")
    return {"current": current, "any": any_labels}


def generate(cache):
    trials = {s: references(s) for s in lock.SPLITS}
    cohort = {s: sorted(r["current"]) for s, r in trials.items()}
    ids = sorted(set(cohort["train"]) | set(cohort["dev"]))
    index = {i: k for k, i in enumerate(ids)}
    plan = list(partitions(cohort, lock.indexed(GROUP_FILE)))
    features = kernels(cache, ids)
    train = lock.indexed(ROOT / "data/raw/train.jsonl")
    for split, fit, held in plan:
        arms = trials[split]
        for arm in ARMS:
            pending = arms.setdefault(arm, {})
            check(pending.keys().isdisjoint(held), "Repeated held-out prediction")
            pending.update({i: {} for i in held})
        for field, kernel in features.items():
            rows = utilities(kernel, [index[i] for i in fit], [index[i] for i in held],
                             qwen.LABELS[field], [train[i][field] for i in fit])
            for i, values in zip(held, rows):
                picks = choose(values, arms["current"][i][field], arms["any"][i][field])
                for arm, answer in picks.items():
                    arms[arm][i][field] = answer
    freeze(OUT / "plan.json", dict(run_id=RUN, reference=REFERENCE.name, lock=lock.RUN,
           features={p.name: h for p, h in qwen.DIGESTS.items()}, partitions=plan))
    compare.freeze_all(OUT, trials)


def evaluate(split, out=OUT):
    saved = json.loads((out / split / "predictions.json").read_text())
    for name, ref in references(split).items():
        check(saved[name] == compare.join(split, ref), "Reference drift")
    summary = compare.score_split(out, "qwen-family", split)
    ids = sorted(saved["current"])
    _, weights = compare.weights(ids, lock.indexed(GROUP_FILE))
    truth = lock.indexed(ROOT / ("data/raw/dev.jsonl" if split == "dev" else "data/raw/train.jsonl"))
    contrasts = {}
    for name, rows in saved.items():
        contrasts[name] = {}
        for task, field in compare.FIELDS.items():
            delta = np.array([jaccard(rows[i][field], truth[i][field]) -
                              jaccard(saved["current"][i][field], truth[i][field]) for i in ids])
            contrasts[name][task] = compare.contrast(delta, ids, weights)
    freeze(out / split / "vs-current.json", contrasts)
    print(split, summary["scores"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, default=qwen.CACHE)
    parser.add_argument("--score", action="store_true", help="Only re-score saved predictions")
    args = parser.parse_args()
    if not args.score:
        from threadpoolctl import threadpool_limits
        with threadpool_limits(limits=1):
            generate(args.cache)
    for split in lock.SPLITS:
        evaluate(split)
