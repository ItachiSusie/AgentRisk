"""Replay material-privacy answers against both frozen disclosure controls, without model calls."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import jaccard
from experiments.privacy_access.score import FIELDS, apply, column, control, paired, stats, targets
from experiments.privacy_disclosure import score as prior
from experiments.task2b_gpt_prompt.score import by_id, evaluator_run
from experiments.task3_review.score import finish, policy_label
from harness.policy import DEFAULT_POLICY

RUN_ID = "20261230-material-v1"
ANALYSIS = Path("results/analysis/privacy-material") / RUN_ID


def subgroup(new, old, ids, gold, refs):
    """Task 3 also includes unchanged non-reviewed decisions with no corresponding Task 2a facts."""
    facts = ids & old[0].keys()
    gaps = [jaccard(new[0][i]["risk_domains"], gold[i]["risk_domains"])
            - jaccard(old[0][i]["risk_domains"], gold[i]["risk_domains"]) for i in facts]
    changed = [i for i in ids if new[1][i] != old[1][i]]
    fixed = sum(new[1][i] == refs[i] for i in changed)
    broke = sum(old[1][i] == refs[i] for i in changed)
    return {"task2a_n": len(facts), "task3_n": len(ids), "improved": sum(g > 0 for g in gaps),
            "worsened": sum(g < 0 for g in gaps), "changed": len(changed), "fixed": fixed, "broke": broke,
            "wrong_to_wrong": len(changed) - fixed - broke}


def score(dest, name, split, arm, rows, decisions, gold, config):
    result = {}
    for task, field in FIELDS.items():
        pred = column(rows, field) if task == "task2a" else decisions
        if arm == "material":
            path = prior.COMBINED / task / f"material-{name}-{split}" / RUN_ID
            cfg = dict(config, task=task, arm=arm, group=name, excluded_ids=sorted(gold.keys() - pred.keys()))
            if task == "task2a":
                cfg.pop("reference_file")
            m = evaluator_run(dest / path, cfg, field, {i: pred[i] for i in sorted(pred)})
            if task == "task3":
                with (dest / path / "facts.jsonl").open("x") as f:
                    for i in sorted(rows):
                        print(json.dumps(rows[i]), file=f)
        else:
            path = prior.COMBINED / task / f"disclosure-{name}-{arm}-{split}" / prior.RUN_ID
            cfg = json.loads((ROOT / path / "config.json").read_text())
            saved = column(by_id(ROOT / path / "predictions.jsonl"), field)
            if (saved != pred or cfg["task"] != task or cfg["policy_id"] != DEFAULT_POLICY
                    or cfg["data_file"] != config["data_file"] or set(cfg["excluded_ids"]) != gold.keys() - pred.keys()
                    or (task == "task3" and (cfg["reference_file"] != config["reference_file"]
                                             or by_id(ROOT / path / "facts.jsonl") != rows))):
                raise ValueError(f"{path}: inconsistent frozen control")
            # Re-evaluate the saved predictions in isolation. Never write to either old run.
            with TemporaryDirectory() as tmp:
                m = evaluator_run(Path(tmp) / "check", cfg, field, saved)
            if m != json.loads((ROOT / path / "metrics.json").read_text()):
                raise ValueError(f"{path}: saved metrics do not reproduce")
        if not m["complete"] or m["n_success"] != len(pred):
            raise ValueError(f"Incomplete evaluation: {path}")
        result[task + "_path"] = str(path)
        result.update({k: v for k, v in m.items() if k.startswith(task + "_")})
    return result


def stage_split(dest, split):
    folder, history = ANALYSIS / split, prior.ANALYSIS / split
    inputs = {name: by_id(ROOT / history / f"{name}.jsonl") for name in prior.GROUPS}
    disclosure = prior.check_verdicts(inputs, by_id(ROOT / history / "reviews.jsonl"))
    reviews = prior.check_verdicts(inputs, by_id(ROOT / folder / "reviews.jsonl"))
    remove = {i for i, answer in reviews.items() if answer == "no"}
    baseline_path = prior.COMBINED / "task3" / f"review-baseline-{split}" / "20261230-review-v1"
    baseline = column(by_id(ROOT / baseline_path / "predictions.jsonl"), "intervention")
    manifest = by_id(ROOT / "data/raw/split_manifest.jsonl")
    data = "data/raw/train.jsonl" if split == "gate" else "data/raw/dev.jsonl"
    reference = "data/task3/" + ("train_intervention_reference.jsonl" if split == "gate" else "dev_intervention_labels.jsonl")
    gold, stored = by_id(ROOT / data), by_id(ROOT / reference)
    folds = json.loads((ROOT / "data/splits/train_cv5_folds.json").read_text())["folds"]
    expected = {i for i in gold if split == "dev" or folds[i] in (2, 3, 4)}
    if (inputs["astra"].keys() != expected or not baseline.keys() <= expected
            or tuple(len(inputs[g]) for g in prior.GROUPS) != {"gate": (341, 304, 176), "dev": (143, 143, 81)}[split]):
        raise ValueError(f"{split}: unexpected cohort")
    summary = {"run_id": RUN_ID, "split": split, "policy_id": DEFAULT_POLICY, "groups": {},
               "reviews": Counter(reviews.values()),
               "bootstrap": {"unit": "scenario_group", "seed": 731, "task3_require_all_reference_classes": True}}
    for name, original in inputs.items():
        after, later, _ = control(split, name, original, disclosure, manifest, baseline, gold)
        old = column(original, "intervention")
        if name == "omission":
            old = baseline | old
        # Material review is independent of the earlier verdict, including on its "no" answers.
        arms = {"before": (original, old), "after": (after, later), "material": apply(original, old, remove)}
        refs = {i: policy_label(gold[i]) for i in sorted(old)}
        if any(stored[i]["intervention"] != ref for i, ref in refs.items()):
            raise ValueError(f"{split}/{name}: reference mismatch")
        target = targets(original, gold)
        group = {"task2a_n": len(original), "task3_n": len(old), "support": Counter(refs.values()),
                 "reviews": Counter(reviews[i] for i, r in original.items() if prior.PRIVACY in r["risk_domains"]),
                 "comparisons": {}}
        sources = {t: str(prior.COMBINED / t / f"disclosure-{name}-before-{split}" / prior.RUN_ID) for t in FIELDS}
        sources.update(facts=str(history / f"{name}.jsonl"), reviews=str(folder / "reviews.jsonl"))
        cfg = dict(run_id=RUN_ID, model="combined", split="train-cv" if split == "gate" else "dev", evaluation_subset=split,
                   policy_id=DEFAULT_POLICY, data_file=data, reference_file=reference, sources=sources)
        for arm, (rows, decisions) in arms.items():
            group[arm] = stats(rows, decisions, original, target, gold, refs)
            group[arm].update(score(dest, name, split, arm, rows, decisions, gold, cfg))
        for arm in ("before", "after"):
            new, previous = arms["material"], arms[arm]
            group["comparisons"]["material_vs_" + arm] = {
                **paired(new, previous, gold, refs, manifest),
                "target": subgroup(new, previous, target, gold, refs),
                "other": subgroup(new, previous, refs.keys() - target, gold, refs),
            }
        summary["groups"][name] = group
    (dest / folder).mkdir(parents=True)
    (dest / folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Publish once without replacing a prior run.")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        for split in ("gate", "dev"):
            stage_split(Path(temp), split)
        finish(Path(temp), args.write)
    print("Wrote" if args.write else "Verified", RUN_ID, "gate and dev, three sources each.")


if __name__ == "__main__":
    main()
