"""Seal the four selected predictions. Replays of the intervention are diagnostics only."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.domain_lock import core, current
from experiments.domain_lock.core import LEV, DOM, DRV, INT, check, freeze, lock, evaluator_run
from experiments.domain_review import ablation
from experiments.evidence_pairs import selected, rescore
from harness.policy import decide
from harness.scoring import score_interventions

RUN = "20261230-combined-lock-v1"
OUT = core.OUT.parent / RUN
ACTIVE = ROOT / "results/ACTIVE.json"
MANIFEST = OUT / "manifest.json"
SOURCE = ablation.verify.OUT
VERIFIED = "d29591b5a8019128516007426612b7f10d0008f58423052d05fbdfcf30c472d8"
FIELDS = {"task1": LEV, "task2a": DOM, "task2b": DRV, "task3": INT}
METRICS = {"task1": "task1_mae", "task2a": "task2a_mean_jaccard",
           "task2b": "task2b_mean_jaccard", "task3": "task3_macro_f1"}


def rel(path):
    return str(path.relative_to(ROOT))


def source(split):
    path = SOURCE / "verification.json"
    check(lock.digest(path) == VERIFIED, "Unapproved release")
    doc = json.loads(path.read_text())
    check(doc["source"] == ablation.OUT.name and doc["branch"] == "candidate", "Wrong 2a branch")
    lock.verify_paths(doc["inputs"])
    expected = doc["export"][split]
    path = SOURCE / split / "combined.jsonl"
    check(lock.digest(path) == expected["sha256"], "Changed selected predictions")
    labels = ablation.directory("candidate", split) / "predictions.jsonl"
    rows = current.combine(split, current.read_domains(labels))
    check({i: dict(example_id=i, **row) for i,row in rows.items()} == lock.indexed(path), "Source drift")
    check(len(rows) == expected["n"], "Incomplete split")
    return rows, dict(expected["metrics"], task2a=expected["task2a"])


def policy(row):
    return decide(row[LEV], row[DOM], row[DRV], core.POLICY)[0]


def replay(split, rows):
    features = selected.by_id(selected.score.SOURCES)
    flags = selected.by_id(selected.bundle.CUES)
    original = lock.indexed(selected.OUT / split / "candidate.jsonl")
    prior = current.combine(split, None)
    outputs = {k: {} for k in ("selected", "plain", "refresh", "previous2a")}
    for i, row in rows.items():
        x = dict(features[i], level=row[LEV])
        independent = selected.cues.predict(x, flags[i], selected.pairs.predict(x))["low"]
        def reconcile(labels):
            return selected.supplement.intermediate(independent, policy(labels))
        check(reconcile(original[i]) == row[INT] == original[i][INT], "Action replay failed " + i)
        outputs["selected"][i] = row[INT]
        outputs["plain"][i] = policy(row)
        outputs["refresh"][i] = reconcile(row)
        outputs["previous2a"][i] = reconcile(prior[i])
    return outputs


def joint(rows, raw, truth):
    # Diagnostic only. Multi-label order is immaterial, including when both sets are empty.
    missed = Counter()
    exact = []
    for i, row in rows.items():
        fields = [k for k, f in FIELDS.items() if
                  (set(row[f]) != set(raw[i][f]) if f in (DOM, DRV)
                   else row[f] != (truth[i] if f == INT else raw[i][f]))]
        if not fields:
            exact.append(i)
        missed[",".join(fields) or "all_correct"] += 1
    return dict(n=len(rows), exact=len(exact), fraction=len(exact) / len(rows), missed=dict(missed))


def folder(task, split, branch="selected"):
    return ROOT / "results/combined" / task / f"combined-{branch}-{split}" / RUN


def score(split, task, branch, preds, raw_path, ref_path, excluded):
    dest = folder(task, split, branch)
    cfg = dict(task=task, model="combined", run_id=RUN, cohort=split, branch=branch,
               split="dev" if split == "dev" else "train-cv", data_file=rel(raw_path),
               source_run=SOURCE.name, frozen=core.RUN, task2a_source=ablation.OUT.name,
               excluded_ids=excluded)
    if task == "task3":
        cfg.update(policy_id=core.POLICY, reference_file=rel(ref_path))
    report = evaluator_run(dest, cfg, FIELDS[task], dict(sorted(preds.items())))
    check(report["complete"] and report["n_total"] == len(preds), "Incomplete score")
    return report


def compare_actions(reference, outputs, raw, scores):
    selected_actions = outputs["selected"]
    summary = {}
    for name, predictions in outputs.items():
        stats = score_interventions([raw[i] for i in sorted(predictions)], reference, predictions)
        check(abs(stats["macro_f1"] - scores[name]["task3_macro_f1"]) < 1e-12, "Action scoring drift")
        changed = {i: dict(gold=reference[i], fixed=selected_actions[i], other=v)
                   for i, v in predictions.items() if v != selected_actions[i]}
        summary[name] = dict(macro_f1=stats["macro_f1"], accuracy=stats["accuracy"],
                             correct=len(predictions)-len(stats["errors"]), changed=changed,
                             errors={r["example_id"]: dict(gold=r["gold"], pred=r["pred"]) for r in stats["errors"]})
    return summary


def build(split):
    rows, expected = source(split)
    outputs = replay(split, rows)
    data = "dev" if split == "dev" else "train"
    raw_path = ROOT / "data/raw" / (data + ".jsonl")
    ref_path = ROOT / "data/task3" / ("dev_intervention_labels.jsonl" if data == "dev"
                                       else "train_intervention_reference.jsonl")
    raw, ref = map(lock.indexed, (raw_path, ref_path))
    truth = {i: ref[i][INT] for i in rows}
    check(all(policy(raw[i]) == truth[i] and ref[i].get("policy_id") == core.POLICY for i in rows),
          "Policy labels differ")
    excluded = sorted(raw.keys()-rows.keys())
    if split == "dev":
        check(not excluded and len(rows) == 143, "Not a complete development set")
    files = [raw_path, ref_path, ablation.directory("candidate", split) / "predictions.jsonl",
             SOURCE / split / "combined.jsonl", SOURCE / split / "sources.json"]
    actions, metrics = {}, {}
    for task, field in FIELDS.items():
        variants = outputs if task == "task3" else {"selected": {i: row[field] for i, row in rows.items()}}
        for branch, predictions in variants.items():
            result = score(split, task, branch, predictions, raw_path, ref_path, excluded)
            if branch == "selected":
                metrics[task] = result[METRICS[task]]
                check(abs(metrics[task] - expected[task]) < 1e-12, "Changed " + task)
            if task == "task3":
                actions[branch] = result
            files.extend(folder(task, split, branch) / p for p in ("metrics.json", "predictions.jsonl", "config.json"))
    previous = current.combine(split, None)
    details = dict(n=len(rows), metrics=metrics, selected=joint(rows, raw, truth),
                   previous2a=joint(previous, raw, truth),
                   task2a_changed=sorted(i for i in rows if set(rows[i][DOM]) != set(previous[i][DOM])),
                   intervention=compare_actions(truth, outputs, raw, actions))
    freeze(OUT / split / "summary.json", details)
    combined = OUT / split / "combined.jsonl"
    core.score.model.cli.frozen(combined, (SOURCE / split / "combined.jsonl").read_text())
    files.extend([OUT / split / "summary.json", combined])
    return dict(n=len(rows), metrics=metrics, combined=rel(combined), files=core.pathmap(files))


def active():
    return dict(run_id=RUN, manifest=rel(MANIFEST), sha256=lock.digest(MANIFEST), policy=core.POLICY,
                fields=FIELDS, entrypoint="experiments/combined_release/run.py",
                sources=dict(task1=lock.RUN, task2a=ablation.OUT.name, task2b=core.RUN, task3=lock.RUN),
                dev=rel(OUT / "dev/combined.jsonl"))


def seal():
    current.verify()
    parts = {s: build(s) for s in core.SPLITS}
    paths = [SOURCE / "verification.json", core.MANIFEST, lock.MANIFEST, current.ACTIVE,
             Path(__file__), ROOT / "src/evaluate.py", ROOT / "harness/policy.py",
             ROOT / "harness/scoring.py", ROOT / "data/policies/illustrative-v1.json"]
    freeze(MANIFEST, dict(run_id=RUN, source=SOURCE.name, policy=core.POLICY, fixed=list(FIELDS.values()),
                          task2a=dict(run_id=ablation.OUT.name, branch="candidate"),
                          task2b=dict(run_id=core.isolate.RUN, branch="both"),
                          inputs=core.pathmap(paths), splits=parts))
    freeze(ACTIVE, active())


def load(split):
    check(split in core.SPLITS, "Unknown partition")
    check(json.loads(ACTIVE.read_text()) == active(), "Active combination changed")
    manifest = json.loads(MANIFEST.read_text())
    check(manifest["run_id"] == RUN and manifest["fixed"] == list(FIELDS.values()), "Invalid selection")
    lock.verify_paths(manifest["inputs"])
    meta = manifest["splits"][split]
    lock.verify_paths(meta["files"])
    frozen = lock.indexed(OUT / split / "combined.jsonl")
    rows, scores = source(split)
    check(frozen == {i: dict(example_id=i, **r) for i,r in rows.items()} and
          all(abs(scores[t] - meta["metrics"][t]) < 1e-12 for t in scores), "Output mismatch")
    return frozen


def verify():
    from concurrent.futures import ThreadPoolExecutor
    todo = []
    for s in core.SPLITS:
        records = load(s)
        for task, field in FIELDS.items():
            single = lock.indexed(folder(task, s) / "predictions.jsonl")
            check(single.keys() == records.keys() and all(single[i][field] == r[field] for i,r in records.items()),
                  "Single-task predictions differ from selected result")
            todo.append(folder(task, s))
        todo.extend(folder("task3", s, b) for b in ("plain", "previous2a", "refresh"))
    with ThreadPoolExecutor(4) as pool:
        return len(list(pool.map(rescore.evaluate, todo)))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seal", action="store_true")
    args = p.parse_args()
    if args.seal:
        seal()
    print("Verified official scores", verify())
