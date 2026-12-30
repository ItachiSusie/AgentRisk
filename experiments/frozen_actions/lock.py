"""Fixed Task 1 and Task 3 inputs for Task 2 studies under illustrative-v1."""
from pathlib import Path
import argparse
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs import selected, consistent, score, bundle
from experiments.evidence_pairs.score import LEV, DOM, DRV, INT, B, check, freeze
from experiments.intervention_lab.extract import level_paths
from experiments.task2b_gpt_prompt.score import evaluator_run
from harness.policy import DEFAULT_POLICY
from common import validate_prediction

RUN = "20261230-task13-lock-v1"
POLICY = "illustrative-v1"
BRANCH = "candidate"
OUT = ROOT / "results/analysis/frozen-actions" / RUN
SPLITS = ("gate", "dev", "train")
MANIFEST = OUT / "manifest.json"
FIELDS = {"task1": LEV, "task3": INT}
LOGIC = [
    "data/policies/illustrative-v1.json", "harness/policy.py",
    "experiments/fixed_level/routing.py", "experiments/intervention_lab/pairs.py",
    "experiments/intervention_lab/cues.py",
    *["experiments/evidence_pairs/" + s + ".py" for s in
      ("selected", "score", "bundle", "consistent", "protect", "supplement")],
]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def indexed(path):
    rows = {}
    for line in path.read_text().splitlines():
        item = json.loads(line)
        key = item["example_id"]
        check(key not in rows, "Duplicate input: " + key)
        rows[key] = item
    return rows


def folder(split, task):
    return ROOT / "results/combined" / task / ("fixed-intervention-" + split) / RUN


def pin(split):
    """Cross-check the two prior exports and the official single-task inputs independently."""
    orig = indexed(selected.OUT / split / "candidate.jsonl")
    other = indexed(selected.OUT / split / "selected.jsonl")
    fixed = indexed(level_paths()[split] / "predictions.jsonl")
    acts = indexed(ROOT / "results/combined/task3" / ("consistent-candidate-" + split) /
                   consistent.RUN / "predictions.jsonl")
    rebuilt = selected.reconstruct(split, BRANCH)
    check(orig.keys() == fixed.keys() == other.keys() == acts.keys() == rebuilt.keys(), "Wrong split")
    for i, row in orig.items():
        check(row == dict(example_id=i, **rebuilt[i]), "Source changed " + i)
        check(row[LEV] == other[i][LEV] == fixed[i][LEV], "Severity changed " + i)
        check(row[INT] == other[i][INT] == acts[i][INT], "Action changed " + i)
    return orig


def seal():
    check(DEFAULT_POLICY == POLICY, "Revalidate for new policy")
    doc = dict(run_id=RUN, branch=BRANCH, policy=POLICY, source=consistent.RUN, splits={},
               logic={f: digest(ROOT / f) for f in LOGIC}, inputs={})
    for path in (score.SOURCES, bundle.CUES):
        doc["inputs"][str(path.relative_to(ROOT))] = digest(path)
    for split in SPLITS:
        data = pin(split)
        cohort = "dev" if split == "dev" else "train"
        data_file = f"data/raw/{cohort}.jsonl"
        ref = "dev_intervention_labels" if cohort == "dev" else "train_intervention_reference"
        meta = dict(n=len(data), source_level=str(level_paths()[split].relative_to(ROOT)), files={}, metrics={})
        for p in (selected.OUT / split / "candidate.jsonl", selected.OUT / split / "selected.jsonl"):
            meta["files"][str(p.relative_to(ROOT))] = digest(p)
        for task, field in FIELDS.items():
            dest = folder(split, task)
            config = dict(run_id=RUN, task=task, model="combined", cohort=split, data_file=data_file,
                          split="dev" if cohort == "dev" else "train-cv", branch=BRANCH,
                          excluded_ids=sorted(set(indexed(ROOT / data_file)) - data.keys()),
                          source_run=consistent.RUN)
            if task == "task3":
                config.update(policy_id=POLICY, reference_file="data/task3/" + ref + ".jsonl")
            m = evaluator_run(dest, config, field, {i: r[field] for i, r in sorted(data.items())})
            check(m["complete"] and m["n_total"] == len(data), "Incomplete lock")
            meta["metrics"][task] = m[score.METRICS[field]]
            for name in ("predictions.jsonl", "config.json", "metrics.json"):
                path = dest / name
                meta["files"][str(path.relative_to(ROOT))] = digest(path)
        doc["splits"][split] = meta
    freeze(MANIFEST, doc)


def verify_paths(items):
    for path, expected in items.items():
        check(digest(ROOT / path) == expected, "Changed frozen input: " + str(path))


def manifest(policy=POLICY):
    doc = json.loads(MANIFEST.read_text())
    check(doc["run_id"] == RUN and doc["branch"] == BRANCH and doc["policy"] == policy == POLICY,
          "Unexpected run, branch or policy")
    verify_paths(doc["logic"])
    verify_paths(doc["inputs"])
    verify_paths(json.loads((OUT / "upstream.json").read_text()))
    return doc


def frozen(split, policy=POLICY):
    check(split in SPLITS, "Unexpected split")
    meta = manifest(policy)["splits"][split]
    verify_paths(meta["files"])
    x, y = [indexed(folder(split, t) / "predictions.jsonl") for t in FIELDS]
    check(x.keys() == y.keys() and len(x) == meta["n"], "Different fixed cohorts")
    return {i: {LEV: row[LEV], INT: y[i][INT]} for i, row in x.items()}


def intervention(level, sources, flags, *, expanded, prior, pooled, cautious, policy=POLICY):
    """For fresh inputs pass only the original branch's upstream predictions."""
    manifest(policy)
    validate_prediction({LEV: level}, "task1")
    # Keep an existing block even when downstream views would prefer an approval.
    if sources["plain"] == B:
        return B
    return selected.predict_one(level, sources, flags, expanded=expanded, prior=prior,
                                pooled=pooled, cautious=cautious, branch=BRANCH)[INT]


def combine(split, domains, drivers, policy=POLICY):
    """Attach labels by ID. A changed Task 2 answer cannot change an action or a severity."""
    pins = frozen(split, policy)
    check(pins.keys() == domains.keys() == drivers.keys(), "Missing or foreign IDs")
    merged = {}
    for i, locked in pins.items():
        labels = {DOM: domains[i], DRV: drivers[i]}
        for task, field in (("task2a", DOM), ("task2b", DRV)):
            validate_prediction({field: labels[field]}, task)
        merged[i] = {**locked, **labels}
    return merged


def verify():
    for split in SPLITS:
        locked = frozen(split)
        original = pin(split)
        check(locked == {i: {k: r[k] for k in FIELDS.values()} for i, r in original.items()},
              "Prediction drift")
        print(split, len(locked), manifest()["splits"][split]["metrics"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--seal", action="store_true", help="Create original snapshot once")
    if cli.parse_args().seal:
        seal()
    verify()
