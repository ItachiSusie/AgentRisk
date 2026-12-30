"""Reproduce each frozen evidence comparison. Only --write creates new result files."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import jaccard, load_jsonl
from evaluate import task3_metrics
from experiments.group_holdout import score as previous
from experiments.privacy_disclosure.score import diagnostics
from experiments.task2b_gpt_prompt.score import by_id, evaluator_run
from experiments.task3_review.score import BLOCK, PROCEED, finish, policy_label
from harness.policy import DEFAULT_POLICY

RUN_ID = "20261230-evidence-v1"
ANALYSIS = Path("results/analysis/evidence-calibration") / RUN_ID
COHORT = previous.ANALYSIS / "selection.json"
FOLDS = "data/splits/train_cv5_folds.json"
FILES = {"gate": (previous.DATA, previous.REFERENCE), "dev": ("data/raw/dev.jsonl", "data/task3/dev_intervention_labels.jsonl")}
SIZES = {"gate": 253, "dev": 143}
TASKS = tuple(previous.FIELDS)


def consistency(rows):
    level = {i for i, r in rows.items() if r["risk_severity"] == 1}
    domain = {i for i, r in rows.items() if r["risk_domains"] == ["No Material Harm"]}
    driver = {i for i, r in rows.items() if r["risk_drivers"] == ["No Material Risk"]}
    return {"level_domain": len(level ^ domain), "level_driver": len(level ^ driver),
            "domain_driver": len(domain ^ driver), "any": len((level ^ domain) | (level ^ driver))}


def score_arm(dest, split, name, rows, gold, refs, config):
    exact = sum(r["risk_severity"] == gold[i]["risk_severity"] for i, r in rows.items())
    domains = {i: r["risk_domains"] for i, r in rows.items()}
    result = {"task1_exact_correct": exact, "task1_exact_accuracy": exact / len(rows),
              "inconsistent": consistency(rows),
              "policy_disagreements": sum(policy_label(r) != r["intervention"] for r in rows.values()),
              **diagnostics(domains, gold, previous.decisions(rows), refs)}
    for task, field in previous.FIELDS.items():
        folder = Path("results/combined") / task / f"evidence-{name}-{split}" / RUN_ID
        cfg = dict(config, arm=name, task=task)
        if task == "task3":
            cfg.update(policy_id=DEFAULT_POLICY, reference_file=FILES[split][1])
        metrics = evaluator_run(dest / folder, cfg, field, {i: r[field] for i, r in rows.items()})
        if not metrics["complete"] or metrics["n_success"] != len(rows):
            raise ValueError(f"Incomplete score: {folder}")
        result[task + "_path"] = str(folder)
        result.update({k: v for k, v in metrics.items() if k.startswith(task + "_")})
    return result


def values(row, truth):
    # Legal one/two-label sets have Jaccard 0, 1/3, 1/2 or 1. Store exact sixths for resampling.
    return (abs(row["risk_severity"] - truth["risk_severity"]),
            round(6 * jaccard(row["risk_domains"], truth["risk_domains"])),
            round(6 * jaccard(row["risk_drivers"], truth["risk_drivers"])), row["intervention"])


def bootstrap(values_by_arm, refs, manifest, repeats=5000):
    """Draw each scenario sample once for every arm and pair. Only Task 3 rejects absent classes."""
    groups = defaultdict(list)
    for i in sorted(refs):
        groups[manifest[i]["scenario_group"]].append(i)
    labels = sorted(set(refs.values()))
    bundles = []
    for ids in groups.values():
        support = Counter(refs[i] for i in ids)
        bundle = [len(ids), *(support[c] for c in labels)]
        for rows in values_by_arm.values():
            pred = Counter(rows[i][3] for i in ids)
            tp = Counter(refs[i] for i in ids if rows[i][3] == refs[i])
            bundle.extend(sum(rows[i][k] for i in ids) for k in range(3))
            bundle.extend(pred[c] for c in labels)
            bundle.extend(tp[c] for c in labels)
        bundles.append(bundle)

    rng, accepted, attempts = Random(731), 0, 0
    draws = {arm: {t: [] for t in TASKS} for arm in values_by_arm}
    m = len(labels)
    while accepted < repeats:
        attempts += 1
        if attempts > repeats * 201:
            raise ValueError("Too few resamples with all reference classes")
        sums = [sum(col) for col in zip(*rng.choices(bundles, k=len(bundles)))]
        n, support = sums[0], sums[1:m + 1]
        keep = all(support)
        accepted += keep
        offset = m + 1
        for arm in draws.values():
            if attempts <= repeats:
                for k, divisor in enumerate((n, 6 * n, 6 * n)):
                    arm[TASKS[k]].append(sums[offset + k] / divisor)
            offset += 3
            if keep:
                arm["task3"].append(sum(2 * sums[offset + m + k] / (support[k] + sums[offset + k])
                                        for k in range(m)) / m)
            offset += 2 * m
    return draws, attempts


def compare(new, old, refs, ids):
    result = {}
    for k, task in enumerate(TASKS[:3]):
        gaps = [new[i][k] - old[i][k] for i in ids]
        sign = -1 if k == 0 else 1
        result[task] = {"improved": sum(g * sign > 0 for g in gaps), "worsened": sum(g * sign < 0 for g in gaps),
                        "delta": sum(gaps) / ((1 if k == 0 else 6) * len(ids))}
    a, b = ({i: vals[i][3] for i in ids} for vals in (old, new))
    reference = {i: refs[i] for i in ids}
    changed = [i for i in ids if a[i] != b[i]]
    fixed = sum(b[i] == refs[i] for i in changed)
    broke = sum(a[i] == refs[i] for i in changed)
    delta = task3_metrics(b, reference)["task3_macro_f1"] - task3_metrics(a, reference)["task3_macro_f1"]
    result["task3"] = {
        "changed": len(changed), "improved": fixed, "worsened": broke, "fixed": fixed, "broke": broke,
        "wrong_to_wrong": len(changed) - fixed - broke, "delta": delta, "delta_macro_f1": delta,
        "new_false_proceed": sum(b[i] == PROCEED and refs[i] != PROCEED for i in changed),
        "new_block_to_proceed": sum(b[i] == PROCEED and refs[i] == BLOCK for i in changed),
    }
    return result


def stage(dest, split):
    source = ANALYSIS / split / "predictions.jsonl"
    arms = previous.index(load_jsonl(ROOT / source))
    if "strong" not in arms:
        raise ValueError("Need strong in addition to base and candidate")
    gold, stored, manifest = (by_id(ROOT / p) for p in (*FILES[split], previous.MANIFEST))
    ids = list(arms["base"])
    folds = defaultdict(list)
    if split == "gate":
        frozen = json.loads((ROOT / COHORT).read_text())
        expected = set(frozen["ids"]["gate"])
        fold_index = json.loads((ROOT / FOLDS).read_text())["folds"]
        for i in ids:
            folds[str(fold_index[i])].append(i)
        if set(folds) != {"2", "3", "4"}:
            raise ValueError("Incorrect gate folds")
    else:
        expected = set(gold)
    if (len(ids) != SIZES[split] or set(ids) != expected or
            any(manifest[i]["split"] != ("train" if split == "gate" else "dev")
                or not manifest[i]["scenario_group"] for i in ids)):
        raise ValueError(f"{split}: unexpected evaluation cohort")
    refs = {i: policy_label(gold[i]) for i in ids}
    if any(stored[i]["intervention"] != label for i, label in refs.items()):
        raise ValueError(f"{split}: policy reference mismatch")
    config = dict(run_id=RUN_ID, model="combined", split="train-cv" if split == "gate" else "dev",
                  evaluation_subset=split, data_file=FILES[split][0], excluded_ids=sorted(gold.keys() - expected),
                  source=str(source), source_sha256=sha256((ROOT / source).read_bytes()).hexdigest())
    scores = {a: score_arm(dest, split, a, rows, gold, refs, config) for a, rows in arms.items()}
    observations = {a: {i: values(r, gold[i]) for i, r in rows.items()} for a, rows in arms.items()}
    draws, attempts = bootstrap(observations, refs, manifest)
    summary = {"run_id": RUN_ID, "split": split, "n": len(ids), "groups": len({manifest[i]["scenario_group"] for i in ids}),
               "policy_id": DEFAULT_POLICY, "support": Counter(refs.values()), "arms": scores, "comparisons": {},
               "bootstrap": {"unit": "scenario_group", "seed": 731, "task3_require_all_reference_classes": True}}
    for base in ("base", "strong"):
        for name, new in observations.items():
            if name == base:
                continue
            result = compare(new, observations[base], refs, ids)
            for task, key in previous.METRICS.items():
                gaps = sorted(x - y for x, y in zip(draws[name][task], draws[base][task]))
                n = len(gaps)
                result[task].update(delta=scores[name][key] - scores[base][key], accepted=n,
                                    attempted=attempts if task == "task3" else n,
                                    ci90=[gaps[int(q * n)] for q in (.05, .95)],
                                    ci95=[gaps[int(q * n)] for q in (.025, .975)])
            result["by_fold"] = {
                f: {"n": len(part), "groups": len({manifest[i]["scenario_group"] for i in part}),
                    "support": Counter(refs[i] for i in part), **compare(new, observations[base], refs, part)}
                for f, part in sorted(folds.items())
            }
            summary["comparisons"][f"{name}_vs_{base}"] = result
    (dest / source.parent).mkdir(parents=True)
    (dest / source.parent / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=tuple(FILES))
    parser.add_argument("--write", action="store_true", help="Publish each selected split once without overwriting.")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        for split in ((args.split,) if args.split else FILES):
            stage(Path(tmp), split)
        finish(Path(tmp), args.write)
    print("Wrote" if args.write else "Verified", RUN_ID, args.split or "gate and dev")


if __name__ == "__main__":
    main()
