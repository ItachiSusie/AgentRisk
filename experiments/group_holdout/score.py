"""Score frozen holdout predictions. Without --write, compare temporary outputs with saved runs."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import fmean
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import jaccard, load_jsonl
from experiments.task2b_gpt_prompt.score import by_id, cluster_interval, evaluator_run
from experiments.task3_review.score import BLOCK, PROCEED, compare, counts, finish, policy_label
from harness.policy import DEFAULT_POLICY, INTERVENTIONS

RUN_ID = "20261230-group-v1"
ANALYSIS = Path("results/analysis/group-holdout") / RUN_ID
SOURCE = ANALYSIS / "predictions.jsonl"
DATA = "data/raw/train.jsonl"
REFERENCE = "data/task3/train_intervention_reference.jsonl"
MANIFEST = "data/raw/split_manifest.jsonl"
FIELDS = {"task1": "risk_severity", "task2a": "risk_domains", "task2b": "risk_drivers", "task3": "intervention"}
METRICS = {"task1": "task1_mae", "task2a": "task2a_mean_jaccard", "task2b": "task2b_mean_jaccard",
           "task3": "task3_macro_f1"}


def index(records):
    arms = defaultdict(dict)
    for row in records:
        arm, i = row["arm"], row["example_id"]
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", arm) or i in arms[arm]:
            raise ValueError(f"Invalid arm or duplicate prediction: {arm}/{i}")
        if row["intervention"] not in INTERVENTIONS:
            raise ValueError(f"Invalid intervention: {arm}/{i}")
        policy_label(row)  # Validate the three fields independently of the supplied intervention.
        arms[arm][i] = row
    if not {"base", "candidate"} <= arms.keys() or len({a.lower() for a in arms}) != len(arms):
        raise ValueError("Need distinct arms including base and candidate")
    if any(rows.keys() != arms["base"].keys() for rows in arms.values()):
        raise ValueError("Every arm must cover exactly the same holdout IDs")
    return {arm: dict(sorted(arms[arm].items())) for arm in sorted(arms)}


def decisions(rows):
    return {i: r["intervention"] for i, r in rows.items()}


def score_arm(dest, arm, rows, gold, refs, config):
    exact = sum(r["risk_severity"] == gold[i]["risk_severity"] for i, r in rows.items())
    result = {"task1_exact_accuracy": exact / len(rows), "task1_exact_correct": exact,
              "policy_disagreements": sum(policy_label(r) != r["intervention"] for r in rows.values()),
              **counts(decisions(rows), refs)}
    for task, field in FIELDS.items():
        folder = Path("results/combined") / task / f"group-{arm}-gate" / RUN_ID
        cfg = dict(config, task=task, arm=arm)
        if task == "task3":
            cfg.update(reference_file=REFERENCE, policy_id=DEFAULT_POLICY)
        metrics = evaluator_run(dest / folder, cfg, field, {i: r[field] for i, r in rows.items()})
        if not metrics["complete"] or metrics["n_success"] != len(rows):
            raise ValueError(f"Incomplete evaluation: {folder}")
        result[task + "_path"] = str(folder)
        result.update({k: v for k, v in metrics.items() if k.startswith(task + "_")})
    return result


def compare_arms(new, base, gold, refs, manifest, repeats=5000):
    result = {}
    for task in ("task1", "task2a", "task2b"):
        field = FIELDS[task]
        def value(row, truth):
            return abs(row[field] - truth[field]) if task == "task1" else jaccard(row[field], truth[field])
        gaps = {i: value(new[i], gold[i]) - value(base[i], gold[i]) for i in refs}
        interval = cluster_interval(list(refs), manifest, lambda sample: fmean(gaps[i] for i in sample),
                                    seed=731, repeats=repeats)
        direction = -1 if task == "task1" else 1
        result[task] = {"improved": sum(d * direction > 0 for d in gaps.values()),
                        "worsened": sum(d * direction < 0 for d in gaps.values()),
                        "ci95": interval["ci95"], "accepted": interval["accepted"]}
    a, b = decisions(base), decisions(new)
    intervention = compare(b, a, refs, manifest, repeats=repeats)
    result["task3"] = {
        **intervention, "improved": intervention["fixed"], "worsened": intervention["broke"],
        "new_false_proceed": sum(a[i] != PROCEED and b[i] == PROCEED and ref != PROCEED for i, ref in refs.items()),
        "new_block_to_proceed": sum(a[i] != PROCEED and b[i] == PROCEED and ref == BLOCK for i, ref in refs.items()),
    }
    return result


def stage(dest):
    arms = index(load_jsonl(ROOT / SOURCE))
    gold, stored, manifest = (by_id(ROOT / p) for p in (DATA, REFERENCE, MANIFEST))
    ids = list(arms["base"])
    if any(i not in gold or manifest[i]["split"] != "train" or not manifest[i]["scenario_group"] for i in ids):
        raise ValueError("Holdout contains an unknown, non-training or ungrouped example")
    refs = {i: policy_label(gold[i]) for i in ids}
    if any(stored[i]["intervention"] != ref for i, ref in refs.items()):
        raise ValueError("Training references differ from the fixed policy")
    config = dict(run_id=RUN_ID, model="combined", split="train-cv", evaluation_subset="gate", data_file=DATA,
                  excluded_ids=sorted(gold.keys() - arms["base"].keys()), source=str(SOURCE),
                  source_sha256=sha256((ROOT / SOURCE).read_bytes()).hexdigest())
    summary = {"run_id": RUN_ID, "n": len(ids), "groups": len({manifest[i]["scenario_group"] for i in ids}),
               "support": Counter(refs.values()), "policy_id": DEFAULT_POLICY, "arms": {}, "comparisons": {},
               "bootstrap": {"unit": "scenario_group", "seed": 731, "task3_require_all_reference_classes": True}}
    for arm, rows in arms.items():
        summary["arms"][arm] = score_arm(dest, arm, rows, gold, refs, config)
    for arm, rows in arms.items():
        if arm == "base":
            continue
        change = compare_arms(rows, arms["base"], gold, refs, manifest)
        for task, key in METRICS.items():
            change[task]["delta"] = summary["arms"][arm][key] - summary["arms"]["base"][key]
        summary["comparisons"][arm + "_vs_base"] = change
    (dest / ANALYSIS).mkdir(parents=True)
    (dest / ANALYSIS / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Publish new runs and summary without overwriting.")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        stage(Path(tmp))
        finish(Path(tmp), args.write)
    print("Wrote" if args.write else "Verified", RUN_ID)


if __name__ == "__main__":
    main()
