"""Rebuild static cross-fit scores in temporary storage. Publish new results only with --write."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import compute_metrics, load_jsonl
from evaluate import task3_metrics
from experiments.evidence_calibration import score as evidence
from experiments.group_holdout import score as holdout
from experiments.privacy_disclosure.score import diagnostics
from experiments.task2b_gpt_prompt.score import by_id, evaluator_run
from experiments.task3_review.score import finish, policy_label
from harness.policy import DEFAULT_POLICY

RUN_ID = "20261230-static-v1"
ANALYSIS = Path("results/analysis/static-crossfit") / RUN_ID
FILES = {"train": evidence.FILES["gate"], "dev": evidence.FILES["dev"]}
SIZES = {"train": 434, "dev": 143}


def partitions(split, ids, gold, manifest):
    if len(ids) != SIZES[split] or any(i not in gold or manifest[i]["split"] != split
                                      or not manifest[i]["scenario_group"] for i in ids):
        raise ValueError(f"{split}: invalid evaluation cohort")
    if split == "dev":
        if set(ids) != gold.keys():
            raise ValueError("Development coverage is incomplete")
        return {}
    frozen = json.loads((ROOT / evidence.COHORT).read_text())["ids"]
    index = json.loads((ROOT / evidence.FOLDS).read_text())["folds"]
    if sorted(frozen["tune"] + frozen["gate"]) != sorted(ids):
        raise ValueError("Training IDs differ from the frozen cohort")
    folds = {str(f): [i for i in ids if index[i] == f] for f in range(5)}
    folds["234"] = [i for i in ids if index[i] in (2, 3, 4)]
    if not all(folds.values()) or set(folds["234"]) != set(frozen["gate"]) or set(folds["0"] + folds["1"]) != set(frozen["tune"]):
        raise ValueError("Incorrect training fold assignments")
    assigned = {}
    for i in ids:
        if assigned.setdefault(manifest[i]["scenario_group"], index[i]) != index[i]:
            raise ValueError("A scenario occurs in multiple folds")
    return folds


def absolute(rows, gold, refs, ids):
    subset = {i: rows[i] for i in ids}
    reference = {i: refs[i] for i in ids}
    domains = {i: rows[i]["risk_domains"] for i in ids}
    decisions = holdout.decisions(subset)
    exact = sum(rows[i]["risk_severity"] == gold[i]["risk_severity"] for i in ids)
    metrics = compute_metrics(subset, {i: gold[i] for i in ids}) | task3_metrics(decisions, reference)
    return {"task1_exact_correct": exact, "task1_exact_accuracy": exact / len(ids),
            "inconsistent": evidence.consistency(subset),
            "policy_disagreements": sum(policy_label(r) != r["intervention"] for r in subset.values()),
            **diagnostics(domains, gold, decisions, reference),
            **{k: v for k, v in metrics.items() if k.startswith("task")}}


def score_arm(dest, split, name, rows, gold, refs, cfg):
    result = absolute(rows, gold, refs, [i for i in gold if i in rows])
    for task, field in holdout.FIELDS.items():
        folder = Path("results/combined") / task / f"static-{name}-{split}" / RUN_ID
        config = dict(cfg, arm=name, task=task)
        if task == "task3":
            config.update(reference_file=FILES[split][1], policy_id=DEFAULT_POLICY)
        scores = evaluator_run(dest / folder, config, field, {i: r[field] for i, r in rows.items()})
        if (not scores["complete"] or scores["n_success"] != len(rows)
                or any(result[k] != v for k, v in scores.items() if k.startswith(task + "_"))):
            raise ValueError(f"Incomplete or inconsistent scores at {folder}")
        result[task + "_path"] = str(folder)
    return result


def stage(dest, split):
    source = ANALYSIS / split / "predictions.jsonl"
    arms = holdout.index(load_jsonl(ROOT / source))
    if "strong" not in arms:
        raise ValueError("Need strong in addition to base and candidate")
    gold, stored, manifest = (by_id(ROOT / p) for p in (*FILES[split], holdout.MANIFEST))
    ids = list(arms["base"])
    folds = partitions(split, ids, gold, manifest)
    refs = {i: policy_label(gold[i]) for i in ids}
    if any(stored[i]["intervention"] != ref for i, ref in refs.items()):
        raise ValueError("Reference decisions disagree with the policy")
    config = dict(run_id=RUN_ID, model="combined", split="train-cv" if split == "train" else "dev",
                  data_file=FILES[split][0], excluded_ids=sorted(gold.keys() - arms["base"].keys()),
                  source=str(source), source_sha256=sha256((ROOT / source).read_bytes()).hexdigest(),
                  evaluation_subset=split)
    scores = {a: score_arm(dest, split, a, rows, gold, refs, config) for a, rows in arms.items()}
    values = {a: {i: evidence.values(r, gold[i]) for i, r in rows.items()} for a, rows in arms.items()}
    draws, attempts = evidence.bootstrap(values, refs, manifest)

    def support(part):
        return {"n": len(part), "groups": len({manifest[i]["scenario_group"] for i in part}),
                "support": Counter(refs[i] for i in part)}

    summary = {"run_id": RUN_ID, "split": split, **support(ids), "policy_id": DEFAULT_POLICY,
               "arms": scores, "comparisons": {}, "by_fold": {},
               "bootstrap": {"unit": "scenario_group", "seed": 731, "task3_require_all_reference_classes": True}}
    for f, part in folds.items():
        stats = {a: absolute(rows, gold, refs, part) for a, rows in arms.items()}
        summary["by_fold"][f] = {**support(part), "arms": stats}
    for base in ("base", "strong"):
        for name, new in values.items():
            if name == base:
                continue
            result = evidence.compare(new, values[base], refs, ids)
            for task, key in holdout.METRICS.items():
                gaps = sorted(x - y for x, y in zip(draws[name][task], draws[base][task]))
                n = len(gaps)
                result[task].update(delta=scores[name][key] - scores[base][key], accepted=n,
                                    attempted=attempts if task == "task3" else n,
                                    ci90=[gaps[int(q * n)] for q in (.05, .95)],
                                    ci95=[gaps[int(q * n)] for q in (.025, .975)])
            result["by_fold"] = {f: {**support(part), **evidence.compare(new, values[base], refs, part)}
                                 for f, part in folds.items()}
            summary["comparisons"][f"{name}_vs_{base}"] = result
    (dest / source.parent).mkdir(parents=True)
    (dest / source.parent / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=tuple(FILES))
    parser.add_argument("--write", action="store_true", help="Write new results only, refusing existing outputs.")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        for split in ((args.split,) if args.split else FILES):
            stage(Path(temp), split)
        finish(Path(temp), args.write)
    print("Wrote" if args.write else "Verified", RUN_ID, args.split or "train and dev")


if __name__ == "__main__":
    main()
