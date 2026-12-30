"""Recompute saved Task 2b opinions. Never invoke a model."""
from collections import defaultdict
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from common import DRIVERS, jaccard
from experiments.evidence_pairs import consistent, repair_score, score
from experiments.evidence_pairs.score import DRV, by_id, check, freeze
from experiments.driver_refine import rules

RUN = "20261230-refine-v2"
CONTROLS = ("any", "candidate")
SIZES = {"gate": 253, "train": 434, "dev": 143}


def project(items):
    return {name: [v for v in DRIVERS if v in labels] for name, labels in items.items()}


def observations(split):
    anchor = json.loads((consistent.OUT / split / "predictions.json").read_text())
    sources = by_id(score.SOURCES)
    causal, _ = repair_score.votes(split)
    reviews, _ = score.read_votes(split)
    ids = anchor["any"].keys()
    check(ids == anchor["candidate"].keys() == causal.keys(), "Cohort drift")
    check(len(ids) == SIZES[split] and ids <= sources.keys() and reviews.keys() <= ids, "Coverage")
    for i in sorted(ids):
        controls = {k: anchor[k][i][DRV] for k in CONTROLS}
        yield i, controls, sources[i], causal[i], reviews.get(i, {})


def predict(split, method):
    arms = defaultdict(dict)
    for i, controls, source, causal, reviews in observations(split):
        updated = method(controls["any"], source, causal, reviews)
        check(not (set(controls) & set(updated)), "Controls are immutable")
        for name, labels in {**controls, **project(updated)}.items():
            arms[name][i] = labels
    check(all(rows.keys() == arms["any"].keys() for rows in arms.values()), "Missing prediction")
    return dict(arms)


def paired(predictions, gold, ids, manifest):
    groups, idx = np.unique([manifest[i]["scenario_group"] for i in ids], return_inverse=True)
    count = len(groups)
    w = np.random.default_rng(731).multinomial(count, np.full(count, 1.0/count), size=5000)[:, idx]
    scores = {k: np.array([jaccard(rows[i], gold[i][DRV]) for i in ids]) for k, rows in predictions.items()}
    contrasts = {}
    for base in CONTROLS:
        for k in scores:
            if k == base:
                continue
            delta = scores[k] - scores[base]
            draws = (w @ delta) / w.sum(axis=1)
            contrasts[k + "-" + base] = dict(
                delta=float(delta.mean()), ci90=np.quantile(draws, [.05, .95]).tolist(),
                ci95=np.quantile(draws, [.025, .975]).tolist(),
                better=int(sum(delta > 0)), worse=int(sum(delta < 0)),
                changed=sum(set(predictions[k][i]) != set(predictions[base][i]) for i in ids),
            )
    return count, {k: float(row.mean()) for k, row in scores.items()}, contrasts


def assess(split, arms, run, out):
    data = "dev" if split == "dev" else "train"
    path = f"data/raw/{data}.jsonl"
    gold = by_id(ROOT / path)
    ids = sorted(arms["any"])
    groups, scores, contrasts = paired(arms, gold, ids, by_id(score.GROUP_FILE))
    for name, rows in arms.items():
        folder = ROOT / "results/combined/task2b" / f"driver-refine-{name}-{split}" / run
        cfg = dict(run_id=run, model="combined", task="task2b", arm=name, cohort=split,
                   split="dev" if split == "dev" else "train-cv", data_file=path,
                   excluded_ids=sorted(gold.keys() - rows.keys()), experiment=str(out.relative_to(ROOT)))
        m = score.evaluator_run(folder, cfg, DRV, rows)
        verified = m[score.METRICS[DRV]]
        check(m["complete"] and m["n_success"] == len(ids), "Incomplete")
        check(abs(verified - scores[name]) < 1e-12, "Unexpected mean")
        scores[name] = verified
    freeze(out / split / "summary.json", dict(run_id=run, n=len(ids), groups=groups, scores=scores, contrasts=contrasts))
    print(split, groups, "groups")
    for k, v in scores.items():
        print(k, round(v, 6), contrasts.get(k+"-any", {}))


def execute(run, method, extra=()):
    out = ROOT / "results/analysis/driver-refine" / run
    files = [
        Path(__file__), Path(rules.__file__), out / "protocol.md", score.SOURCES, score.GROUP_FILE,
        Path(score.__file__), Path(repair_score.__file__), score.OUT / "requests.json",
        repair_score.OUT / "requests.json", ROOT / "data/splits/train_cv5_folds.json",
        *(consistent.OUT / s / "predictions.json" for s in SIZES), *extra,
    ]
    freeze(out / "inputs.json", dict(run_id=run, upstream=[consistent.RUN, score.RUN, repair_score.RUN],
           digests={str(f.resolve().relative_to(ROOT)): score.model.digest(f.read_text()) for f in files}))
    predictions = {s: predict(s, method) for s in SIZES}
    folds = json.loads((ROOT / "data/splits/train_cv5_folds.json").read_text())["folds"]
    differences = {}
    for k, train in predictions["train"].items():
        subset = {i: y for i, y in train.items() if folds[i] in (2, 3, 4)}
        gate = predictions["gate"][k]
        check(gate.keys() == subset.keys(), "Gate coverage")
        differences[k] = sorted(i for i in gate if set(gate[i]) != set(subset[i]))
        check(k == "candidate" or not differences[k], "Gate mismatch")
        check(not train.keys() & predictions["dev"][k].keys(), "Overlap")
    freeze(out / "crosscheck.json", differences)
    for s, arms in predictions.items():
        freeze(out / s / "predictions.json", arms)
    for s, arms in predictions.items():
        assess(s, arms, run, out)


if __name__ == "__main__":
    execute(RUN, rules.rules)
