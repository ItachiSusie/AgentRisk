"""Ask a fresh conditional classifier to support or reject each Qwen proposal."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.qwen_family import run
from experiments.frozen_actions import compare, lock
from experiments.evidence_pairs.score import check, freeze, GROUP_FILE

OUT = run.OUT.with_name("20261230-qwen-family-v2")
ARMS = ("neighbors", "pair", "swap")


def nearest(order, groups, y):
    """Return at most three votes from distinct eligible training scenarios."""
    seen, votes = set(), []
    for k in order:
        if groups[k] not in seen and y[k] >= 0:
            votes.append(int(y[k]))
            seen.add(groups[k])
            if len(votes) == 3:
                break
    return votes


def supports(x, query, y, order, groups):
    eligible = y >= 0
    if min(np.bincount(y[eligible], minlength=2)) < 3:
        return False
    votes = nearest(order, groups, y)
    if len(votes) != 3 or sum(votes) < 2:
        return False
    from sklearn.linear_model import LogisticRegression
    model = LogisticRegression(C=8, class_weight="balanced", solver="lbfgs", max_iter=500, tol=1e-7)
    return model.fit(x[eligible], y[eligible]).predict_proba(query[None])[0, 1] >= .75


def choose(current, raw, none, x, query, labels, groups):
    a, b = frozenset(current), frozenset(raw)
    result = {arm: current for arm in ARMS}
    if a == b:
        return result
    order = np.argsort(-(x @ query), kind="stable")
    target = np.array([int(row == b) for row in labels])
    if nearest(order, groups, target) == [1, 1, 1]:
        result["neighbors"] = raw
    exact = np.array([int(row == b) if row in (a, b) else -1 for row in labels])
    if supports(x, query, exact, order, groups):
        result["pair"] = raw
    if none not in (a | b) and len(a - b) == len(b - a) == 1:
        disputed = a ^ b
        binary = np.array([int((row & disputed) == (b - a)) if len(row & disputed) == 1 else -1
                           for row in labels])
        if supports(x, query, binary, order, groups):
            result["swap"] = raw
    return result


def generate(cache):
    trials = {s: run.references(s) for s in lock.SPLITS}
    cohort = {s: sorted(r["current"]) for s, r in trials.items()}
    ids = sorted(set(cohort["train"]) | set(cohort["dev"]))
    index = {i: k for k, i in enumerate(ids)}
    groups = lock.indexed(GROUP_FILE)
    plan = list(run.partitions(cohort, groups))
    features = run.kernels(cache, ids)
    train = lock.indexed(run.ROOT / "data/raw/train.jsonl")
    raw, hashes = {}, {}
    for split, arms in trials.items():
        source = run.OUT / split / "predictions.json"
        saved = json.loads(source.read_text())
        check(compare.join(split, arms["current"]) == saved["current"], "Stale primary")
        hashes[split] = lock.digest(source)
        raw[split] = saved["raw"]
        arms.update({arm: {i: {} for i in cohort[split]} for arm in ARMS})
    for split, fit, held in plan:
        train_groups = [groups[i]["scenario_group"] for i in fit]
        for field, kernel in features.items():
            x, test = run.coordinates(kernel, [index[i] for i in fit], [index[i] for i in held])
            labels = [frozenset(train[i][field]) for i in fit]
            for i, query in zip(held, test):
                current = trials[split]["current"][i][field]
                src = raw[split][i][field]
                choices = choose(current, src, run.qwen.LABELS[field][-1], x, query, labels, train_groups)
                for arm, answer in choices.items():
                    trials[split][arm][i][field] = answer
    freeze(OUT / "plan.json", dict(run_id=OUT.name, reference=run.REFERENCE.name, lock=lock.RUN,
           raw=run.RUN, source_sha256=hashes, partitions=plan))
    compare.freeze_all(OUT, trials)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, default=run.qwen.CACHE)
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    if not args.score:
        from threadpoolctl import threadpool_limits
        with threadpool_limits(limits=1):
            generate(args.cache)
    for split in lock.SPLITS:
        run.evaluate(split, OUT)
