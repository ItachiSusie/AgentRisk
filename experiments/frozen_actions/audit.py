"""Independently replay new official scores and measure the changes by scenario and fold."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.frozen_actions import lock, compare
from experiments.evidence_pairs import rescore, score
from experiments.evidence_pairs.score import DOM, DRV, INT, LEV, check, freeze
from experiments.evidence_pairs.selected import OUT as PREVIOUS
from common import jaccard

RUN = "20261230-label-audit-v1"
OUT = ROOT / "results/analysis/frozen-actions" / RUN
VERSIONS = {"20261230-" + x for x in (
    "task13-lock-v1", "domain-refine-v1", "domain-pairs-v1", "domain-weak-v1",
    "refine-v2", "refine-v3", "rationale-v1", "marginal-v1", "cardinality-v1",
    "residual-v1", "crosscheck-v1")}


def official():
    target = sorted(p for p in (ROOT / "results/combined").glob("task*/*/*")
                    if p.name in VERSIONS and p.is_dir())
    check({p.name for p in target} == VERSIONS, "Missing version")
    pinned = {s: lock.frozen(s) for s in lock.SPLITS}
    stats = defaultdict(lambda: dict(folders=0, predictions=0))
    with ThreadPoolExecutor(max_workers=5) as pool:
        for path, (run, n) in zip(target, pool.map(rescore.evaluate, target)):
            cfg = json.loads((path / "config.json").read_text())
            split = cfg["cohort"]
            rows = lock.indexed(path / "predictions.jsonl")
            check(rows.keys() == pinned[split].keys() and len(rows) == n, "Changed cohort")
            if cfg["task"] in lock.FIELDS:
                k = lock.FIELDS[cfg["task"]]
                check(all(row[k] == pinned[split][i][k] for i, row in rows.items()), "Frozen value changed")
            stats[run]["folders"] += 1
            stats[run]["predictions"] += n
    freeze(OUT / "official.json", dict(run_id=RUN, totals={k: sum(x[k] for x in stats.values())
           for k in ("folders", "predictions")}, by_run=stats))
    print("Official scores matched", len(target), flush=True)


def exact_test(delta, groups):
    """Swap paired results by entire scenario. Report two-sided probability only for small changes."""
    amounts = defaultdict(float)
    for x, group in zip(delta, groups):
        amounts[group] += float(x)
    nonzero = [v for v in amounts.values() if abs(v) > 1e-12]
    probability = None
    if len(nonzero) <= 20:
        sums = np.zeros(1)
        for v in nonzero:
            sums = np.concatenate((sums + v, sums - v))
        probability = float(np.mean(abs(sums) >= abs(sum(nonzero)) - 1e-12))
    return dict(groups_nonzero=len(nonzero), positive=sum(v > 0 for v in nonzero),
                negative=sum(v < 0 for v in nonzero), p=probability)


def compare_split(split):
    prev = lock.indexed(PREVIOUS / split / "selected.jsonl")
    fixed = lock.frozen(split)
    gold = lock.indexed(ROOT / "data/raw" / ("dev.jsonl" if split == "dev" else "train.jsonl"))
    scene = lock.indexed(score.GROUP_FILE)
    folds = json.loads((ROOT / "data/splits/train_cv5_folds.json").read_text())["folds"]
    ids = sorted(fixed)
    n, w = compare.weights(ids, scene)
    groups = [scene[i]["scenario_group"] for i in ids]
    labels = np.array([folds.get(i, -1) for i in ids])
    check(all(fixed[i][k] == prev[i][k] for i in ids for k in (LEV, INT)), "Different prior lock")
    result = dict(n=len(ids), groups=n, lock=lock.RUN, compared_to="20261230-consistent-v1/any", runs={})
    for path in sorted((ROOT / "results/combined").glob("task2*/*-" + split + "/*")):
        if path.name not in VERSIONS:
            continue
        cfg = json.loads((path / "config.json").read_text())
        k = compare.FIELDS[cfg["task"]]
        pred = lock.indexed(path / "predictions.jsonl")
        check(pred.keys() == fixed.keys(), "Coverage mismatch")
        earlier = np.array([jaccard(prev[i][k], gold[i][k]) for i in ids])
        values = np.array([jaccard(pred[i][k], gold[i][k]) for i in ids])
        delta = values - earlier
        task, arm = cfg["task"], cfg["arm"]
        dest = result["runs"].setdefault(path.name, {}).setdefault(task, {})
        check(arm not in dest, "Duplicate arm")
        metrics = json.loads((path / "metrics.json").read_text())
        check(abs(metrics[score.METRICS[k]] - values.mean()) < 1e-12, "Manual score mismatch")
        dest[arm] = dict(mean=float(values.mean()), changed=sum(set(prev[i][k]) != set(pred[i][k]) for i in ids),
                         by_fold={str(f): float(delta[labels == f].mean()) for f in np.unique(labels)},
                         exact=exact_test(delta, groups), **compare.contrast(delta, ids, w))
    freeze(OUT / (split + ".json"), result)
    print(split, len(result["runs"]), "label experiments", flush=True)


if __name__ == "__main__":
    lock.verify()
    official()
    for split in lock.SPLITS:
        compare_split(split)
