"""Compare label branches under one immutable set of severity and action outputs."""
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.frozen_actions import lock
from experiments.evidence_pairs import selected, score
from experiments.evidence_pairs.score import DOM, DRV, INT, LEV, freeze, check
from experiments.task2b_gpt_prompt.score import evaluator_run
from common import jaccard
from evaluate import task3_metrics

FIELDS = {"task2a": DOM, "task2b": DRV}


def baseline(split, branch="any"):
    check(branch in ("any", "candidate"), "Unexpected baseline")
    filename = "selected.jsonl" if branch == "any" else "candidate.jsonl"
    labels = lock.indexed(selected.OUT / split / filename)
    return {i: {f: row[f] for f in FIELDS.values()} for i, row in labels.items()}


def join(split, values):
    check(all(row.keys() == {DOM, DRV} for row in values.values()), "Unexpected fields")
    return lock.combine(split, {i: r[DOM] for i, r in values.items()},
                        {i: r[DRV] for i, r in values.items()})


def weights(ids, groups):
    labels, inverse = np.unique([groups[i]["scenario_group"] for i in ids], return_inverse=True)
    n = len(labels)
    w = np.random.default_rng(731).multinomial(n, np.full(n, 1. / n), size=5000)[:, inverse]
    return n, w / w.sum(axis=1, keepdims=True)


def contrast(delta, ids, w):
    low, left, right, high = np.quantile(w @ delta, [.025, .05, .95, .975]).tolist()
    return dict(delta=float(delta.mean()), ci90=[left, right], ci95=[low, high],
                better=[i for i, d in zip(ids, delta) if d > 0],
                worse=[i for i, d in zip(ids, delta) if d < 0])


def freeze_all(out, trials):
    for split, arms in trials.items():
        check(arms["any"] == baseline(split), "Different baseline")
        joined = {name: join(split, data) for name, data in arms.items()}
        freeze(out / split / "predictions.json", joined)


def score_split(out, prefix, split):
    run = out.name
    saved = json.loads((out / split / "predictions.json").read_text())
    pins = lock.frozen(split)
    ids = sorted(pins)
    groups = lock.indexed(score.GROUP_FILE)
    n, w = weights(ids, groups)
    dev = split == "dev"
    source = "data/raw/" + ("dev" if dev else "train") + ".jsonl"
    gold = lock.indexed(ROOT / source)
    refs = lock.indexed(ROOT / "data/task3" /
                        ("dev_intervention_labels.jsonl" if dev else "train_intervention_reference.jsonl"))
    locked = lock.manifest()["splits"][split]["metrics"]
    level = sum(abs(gold[i][LEV] - pins[i][LEV]) for i in ids) / len(ids)
    action = task3_metrics({i: pins[i][INT] for i in ids}, {i: refs[i][INT] for i in ids})["task3_macro_f1"]
    check(abs(locked["task1"] - level) < 1e-12 and abs(locked["task3"] - action) < 1e-12,
          "Frozen scores changed")
    print(split, "fixed", len(ids), round(level, 5), round(action, 5), flush=True)
    summary = dict(run_id=run, n=len(ids), groups=n, lock=lock.RUN, unchanged=locked,
                   seed=731, draws=len(w), scores={}, vs_any={})
    results = {}
    for name, rows in saved.items():
        check(rows.keys() == pins.keys() and all(all(rows[i][k] == pins[i][k] for k in (LEV, INT))
                                              for i in ids), "Frozen output changed")
        summary["scores"][name] = {}
        results[name] = {}
        for task, field in FIELDS.items():
            config = dict(task=task, model="combined", run_id=run, cohort=split,
                          split="dev" if dev else "train-cv", data_file=source, arm=name, frozen=lock.RUN,
                          excluded_ids=sorted(gold.keys() - pins.keys()), experiment=str(out.relative_to(ROOT)))
            folder = ROOT / "results/combined" / task / f"{prefix}-{name}-{split}" / run
            m = evaluator_run(folder, config, field, {i: rows[i][field] for i in ids})
            results[name][task] = np.array([jaccard(rows[i][field], gold[i][field]) for i in ids])
            point = m[score.METRICS[field]]
            check(m["complete"] and abs(point - results[name][task].mean()) < 1e-12, "Score mismatch")
            summary["scores"][name][task] = point
    for name, tasks in results.items():
        summary["vs_any"][name] = {k: contrast(val - results["any"][k], ids, w) for k, val in tasks.items()}
    freeze(out / split / "summary.json", summary)
    return summary


def evaluate(out, prefix, trials):
    freeze_all(out, trials)
    for split in trials:
        score_split(out, prefix, split)
