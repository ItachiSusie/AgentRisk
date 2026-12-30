"""Cross-fitted action calibration. No network, no inference on the other three tasks."""
import json
from pathlib import Path
import sys

import numpy as np
import scipy

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.action_calibration import model
from experiments.action_lock import core
from experiments.action_lock.core import INT, SPLITS, check, freeze, lock
from experiments.level_ensemble import run as static
from experiments.level_lock import snapshot

RUN = "20261230-action-calibration-v1"
OUT = ROOT / "results/analysis/action-calibration" / RUN
TRAIN = ROOT / "data/task3/train_intervention_reference.jsonl"


def training_actions(fit):
    allowed, refs = set(fit), {}
    for line in TRAIN.read_text().splitlines():
        row = json.loads(line)
        i = row["example_id"]
        if i in allowed:
            check(i not in refs and row["policy_id"] == model.POLICY, "Unexpected training record")
            refs[i] = row[INT]
    check(refs.keys() == allowed, "Incomplete training judgments")
    return refs


def predict_part(data, fit, held, reference, locked):
    check(len(set(fit)) == len(fit) and len(set(held)) == len(held), "Repeated sample")
    check(set(fit) == reference.keys() and set(fit).isdisjoint(held), "Training leakage")
    check(locked.keys() == set(held), "Wrong output panel")
    state = model.fit([data[i] for i in fit], [reference[i] for i in fit])
    result = {k: {} for k in model.ARMS}
    for i in held:
        evidence = data[i]
        options = model.variants(locked[i], evidence, *model.probabilities(state, evidence))
        check(options.keys() == result.keys(), "Inconsistent alternatives")
        for name, action in options.items():
            check(action in model.ACTIONS, "Unreachable intervention")
            result[name][i] = action
    return result


def prepare():
    refs = {s: core.load(s) for s in SPLITS}
    features = core.previous.static()
    folds = json.loads(snapshot.FILE.read_text())["folds"]
    original = json.loads(static.FOLDS.read_text())["folds"]
    check(set(folds) == refs["train"].keys() and all(f == original[i] for i, f in folds.items()),
          "Training partition changed")
    check(set(features) == set(folds) | refs["dev"].keys(), "Static input coverage")
    groups = lock.indexed(static.GROUPS)
    plan = list(static.partitions(folds, refs["dev"], groups))
    check(set(plan[0][2]) == refs["gate"].keys(), "Invalid held-out partition")
    votes, paths = static.blind(features)
    paths.update((static.GROUPS, static.FOLDS, TRAIN, snapshot.FILE, core.MANIFEST,
                  ROOT / "data/policies/illustrative-v1.json", ROOT / "harness/policy.py",
                  Path(__file__), Path(model.__file__), Path(core.__file__), Path(static.__file__),
                  OUT / "protocol.md", OUT / "design.md"))
    inputs = {str(p.relative_to(ROOT)): lock.digest(p) for p in paths}
    freeze(OUT / "sources.json", dict(run_id=RUN, frozen=core.RUN, arms=model.ARMS, inputs=inputs,
           numpy=np.__version__, scipy=scipy.__version__,
           partitions=[dict(split=s, fit=fit, held=held) for s, fit, held in plan]))
    evidence = {i: model.features(row, votes[i]) for i, row in features.items()}
    trials = {s: {k: {} for k in model.ARMS} for s in SPLITS}
    for split, fit, held in plan:
        fixed_targets = {i: refs[split][i] for i in held}
        options = predict_part(evidence, fit, held, training_actions(fit), fixed_targets)
        for name, rows in options.items():
            check(rows.keys().isdisjoint(trials[split][name]), "Repeated output")
            trials[split][name].update(rows)
    for split, arms in trials.items():
        expected = {i: row[INT] for i, row in refs[split].items()}
        check(arms["baseline"] == expected and all(v.keys() == expected.keys() for v in arms.values()),
              "Incomplete or changed baseline")
    return trials


if __name__ == "__main__":
    result = core.evaluate(OUT, "action-calibration", prepare())
    for split, summary in result.items():
        print(split, {k: round(v, 6) for k, v in summary["scores"].items()})
