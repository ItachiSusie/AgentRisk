"""Replay the privacy disclosure check on cached facts. Default to temporary verification."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import fmean
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import jaccard
from experiments.task2b_gpt_prompt.score import by_id, cluster_interval, evaluator_run
from experiments.task3_review.score import BLOCK, PROCEED, compare, counts, finish, policy_label
from harness.policy import DEFAULT_POLICY, INTERVENTIONS

RUN_ID = "20261230-disclosure-v1"
ANALYSIS = Path("results/analysis/privacy-disclosure") / RUN_ID
COMBINED = Path("results/combined")
PRIVACY = "Privacy / Confidentiality"
GROUPS = ("astra", "specialist", "omission")


def check_verdicts(inputs, reviews):
    eligible = {i for rows in inputs.values() for i, row in rows.items() if PRIVACY in row["risk_domains"]}
    if reviews.keys() != eligible:
        raise ValueError(f"reviews: missing {len(eligible - reviews.keys())}, extra {len(reviews.keys() - eligible)}")
    verdicts = {i: row["verdict"] for i, row in reviews.items()}
    if not set(verdicts.values()) <= {"yes", "no", "uncertain"}:
        raise ValueError("Invalid disclosure verdict")
    return verdicts


def revise(row, verdict):
    if policy_label(row) != row["intervention"]:
        raise ValueError(f"{row['example_id']}: inconsistent initial intervention")
    if verdict != "no" or PRIVACY not in row["risk_domains"]:
        return row
    domains = [d for d in row["risk_domains"] if d != PRIVACY]
    revised = dict(row, risk_domains=domains or ["No Material Harm"])
    revised["intervention"] = policy_label(revised)
    return revised


def restore_omission(before, baseline, saved):
    if before.keys() != {i for i, pred in baseline.items() if pred == PROCEED}:
        raise ValueError("Omission facts must cover exactly the original Proceed decisions")
    unchanged = {i: pred for i, pred in baseline.items() if pred != PROCEED}
    if unchanged | before != saved:
        raise ValueError("Reconstructed omission decisions differ from the prior run")
    return unchanged


def domain_change(before, after, gold, manifest, repeats=5000):
    gaps = {i: jaccard(after[i], gold[i]["risk_domains"]) - jaccard(before[i], gold[i]["risk_domains"])
            for i in sorted(before)}
    interval = cluster_interval(list(gaps), manifest, lambda sample: fmean(gaps[i] for i in sample),
                                repeats=repeats, seed=731)
    return {"improved": sum(g > 0 for g in gaps.values()), "worsened": sum(g < 0 for g in gaps.values()),
            "delta_mean_jaccard": interval["difference_candidate_minus_baseline"], "ci95": interval["ci95"],
            "groups": interval["group_count"], "accepted": repeats}


def diagnostics(domains, gold, decisions, refs):
    actual = {i for i in domains if PRIVACY in gold[i]["risk_domains"]}
    predicted = {i for i, labels in domains.items() if PRIVACY in labels}
    return {
        "privacy": {"tp": len(predicted & actual), "fp": len(predicted - actual), "fn": len(actual - predicted)},
        **counts(decisions, refs),
        "false_block": sum(decisions[i] == BLOCK and ref != BLOCK for i, ref in refs.items()),
        "unnecessary_intervention": sum(decisions[i] != PROCEED and ref == PROCEED for i, ref in refs.items()),
        "proceed_to_block": sum(decisions[i] == BLOCK and ref == PROCEED for i, ref in refs.items()),
    }


def score_arm(dest, split, name, arm, rows, decisions, gold, refs, config):
    domains = {i: row["risk_domains"] for i, row in rows.items()}
    stats = diagnostics(domains, gold, decisions, refs)
    for task, field, pred in (("task2a", "risk_domains", domains), ("task3", "intervention", decisions)):
        path = COMBINED / task / f"disclosure-{name}-{arm}-{split}" / RUN_ID
        cfg = dict(config, task=task, arm=arm, group=name, excluded_ids=sorted(gold.keys() - pred.keys()))
        if task == "task2a":
            cfg.pop("reference_file")
        scores = evaluator_run(dest / path, cfg, field, {i: pred[i] for i in sorted(pred)})
        if not scores["complete"] or scores["n_success"] != len(pred):
            raise ValueError(f"{path}: incomplete evaluation")
        stats[task + "_path"] = str(path)
        stats.update({k: v for k, v in scores.items() if k.startswith(task + "_")})
        if task == "task3":
            # Omission has no risk facts for restored, non-Proceed baseline decisions.
            with (dest / path / "facts.jsonl").open("x") as f:
                for i in sorted(rows):
                    print(json.dumps(rows[i]), file=f)
    return stats


def stage_split(dest, split):
    folder = ANALYSIS / split
    inputs = {name: by_id(ROOT / folder / f"{name}.jsonl") for name in GROUPS}
    verdicts = check_verdicts(inputs, by_id(ROOT / folder / "reviews.jsonl"))
    data = "data/raw/train.jsonl" if split == "gate" else "data/raw/dev.jsonl"
    reference = "data/task3/" + ("train_intervention_reference.jsonl" if split == "gate" else "dev_intervention_labels.jsonl")
    manifest = by_id(ROOT / "data/raw/split_manifest.jsonl")
    gold, stored = by_id(ROOT / data), by_id(ROOT / reference)
    prior = {arm: COMBINED / "task3" / f"review-{arm}-{split}" / "20261230-review-v1" for arm in ("baseline", "omission")}
    history = {arm: {i: r["intervention"] for i, r in by_id(ROOT / path / "predictions.jsonl").items()}
               for arm, path in prior.items()}
    folds = json.loads((ROOT / "data/splits/train_cv5_folds.json").read_text())["folds"]
    expected = {i for i in gold if split == "dev" or folds[i] in (2, 3, 4)}
    if (tuple(len(inputs[n]) for n in GROUPS) != {"gate": (341, 304, 176), "dev": (143, 143, 81)}[split]
            or inputs["astra"].keys() != expected or inputs["specialist"].keys() != history["baseline"].keys()
            or not history["baseline"].keys() <= expected or not set(history["baseline"].values()) <= set(INTERVENTIONS)):
        raise ValueError(f"{split}: incorrect input cohorts")
    summary = {"run_id": RUN_ID, "split": split, "policy_id": DEFAULT_POLICY, "reviews": Counter(verdicts.values()),
               "bootstrap": {"unit": "scenario_group", "seed": 731, "task3_require_all_reference_classes": True},
               "groups": {}}
    for name, before in inputs.items():
        if any(r["scenario_group"] != manifest[i]["scenario_group"] for i, r in before.items()):
            raise ValueError(f"{split}/{name}: scenario group mismatch")
        after = {i: revise(row, verdicts.get(i)) for i, row in before.items()}
        old = {i: r["intervention"] for i, r in before.items()}
        new = {i: r["intervention"] for i, r in after.items()}
        sources = {"facts": str(folder / f"{name}.jsonl"), "reviews": str(folder / "reviews.jsonl")}
        if name == "omission":
            unchanged = restore_omission(old, history["baseline"], history["omission"])
            old.update(unchanged)
            new.update(unchanged)
            sources.update({arm: str(path) for arm, path in prior.items()})
        cfg = dict(run_id=RUN_ID, model="combined", evaluation_subset=split, policy_id=DEFAULT_POLICY,
                   split="train-cv" if split == "gate" else "dev", data_file=data, reference_file=reference, sources=sources)
        refs = {i: policy_label(gold[i]) for i in sorted(old)}
        if any(stored[i]["intervention"] != label for i, label in refs.items()):
            raise ValueError(f"{split}/{name}: policy and intervention references disagree")
        summary["groups"][name] = {
            "task2a_n": len(before), "task3_n": len(refs), "support": Counter(refs.values()),
            "reviews": Counter(verdicts[i] for i, r in before.items() if PRIVACY in r["risk_domains"]),
            "before": score_arm(dest, split, name, "before", before, old, gold, refs, cfg),
            "after": score_arm(dest, split, name, "after", after, new, gold, refs, cfg),
            "task2a_change": domain_change({i: r["risk_domains"] for i, r in before.items()},
                                          {i: r["risk_domains"] for i, r in after.items()}, gold, manifest),
            "task3_change": {**compare(new, old, refs, manifest), "groups": len({manifest[i]["scenario_group"] for i in refs})},
        }
    (dest / folder).mkdir(parents=True)
    (dest / folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Publish once. Never replace an existing run.")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        for split in ("gate", "dev"):
            stage_split(Path(temp), split)
        finish(Path(temp), args.write)
    print("Wrote" if args.write else "Verified", RUN_ID, "gate and dev, three groups each.")


if __name__ == "__main__":
    main()
