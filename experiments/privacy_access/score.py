"""Compare cached access reviews against frozen disclosure runs. Default to temporary verification."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import compute_metrics
from evaluate import task3_metrics
from experiments.privacy_disclosure import score as prior
from experiments.task2b_gpt_prompt.score import by_id, evaluator_run
from experiments.task3_review.score import compare, finish, policy_label
from harness.policy import DEFAULT_POLICY

RUN_ID = "20261230-access-v1"
ANALYSIS = Path("results/analysis/privacy-access") / RUN_ID
PRIVACY = prior.PRIVACY
NO_HARM, NO_DRIVER = ["No Material Harm"], ["No Material Risk"]
FIELDS = {"task2a": "risk_domains", "task3": "intervention"}


def removals(disclosure, recipient, scope):
    eligible = {i for i, answer in disclosure.items() if answer == "yes"}
    for name, records, allowed in (("recipient", recipient, {"authorized", "unauthorized", "uncertain"}),
                                   ("scope", scope, {"within", "exceeds", "uncertain"})):
        if records.keys() != eligible or any(r["verdict"] not in allowed for r in records.values()):
            raise ValueError(f"{name}: invalid verdict or coverage differs from disclosure positives")
    authorized = {i for i in eligible if recipient[i]["verdict"] == "authorized"}
    within = {i for i in eligible if scope[i]["verdict"] == "within"}
    return {"recipient": authorized, "scope": within, "combined": authorized & within}


def column(rows, field):
    return {i: row[field] for i, row in rows.items()}


def apply(rows, decisions, remove):
    # A shared positive ID can lack Privacy in another source. Never alter that source's other labels.
    facts = {i: prior.revise(r, "no") if i in remove and PRIVACY in r["risk_domains"] else r
             for i, r in rows.items()}
    return facts, decisions | column(facts, "intervention")


def targets(rows, gold):
    return {i for i, row in rows.items() if row["risk_domains"] == [PRIVACY] and gold[i]["risk_domains"] == NO_HARM}


def stats(rows, decisions, baseline, target, gold, refs):
    domains = column(rows, "risk_domains")
    removed = {i for i in rows if domains[i] != baseline[i]["risk_domains"]}
    empty = {i for i in domains if domains[i] == NO_HARM}
    level = {i for i, r in rows.items() if (i in empty) != (r["risk_severity"] == 1)}
    driver = {i for i, r in rows.items() if (i in empty) != (r["risk_drivers"] == NO_DRIVER)}
    dropped = removed & empty
    return {
        **prior.diagnostics(domains, gold, decisions, refs),
        "target": {"n": len(target), "fixed": len(target & empty), "remaining": len(target - empty)},
        "removed": len(removed), "sole_label_removed": len(dropped),
        "new_privacy_fn": sum(PRIVACY in gold[i]["risk_domains"] for i in removed),
        "new_no_harm_misses": sum(gold[i]["risk_domains"] != NO_HARM for i in dropped),
        "inconsistent": {"level": len(level), "driver": len(driver), "either": len(level | driver),
                         "new_no_harm_level": len(dropped & level), "new_no_harm_driver": len(dropped & driver),
                         "new_no_harm_either": len(dropped & (level | driver))},
    }


def control(split, name, original, disclosure, manifest, baseline, gold):
    paths = {task: prior.COMBINED / task / f"disclosure-{name}-after-{split}" / prior.RUN_ID for task in FIELDS}
    rows = by_id(ROOT / paths["task3"] / "facts.jsonl")
    predicted = {t: column(by_id(ROOT / paths[t] / "predictions.jsonl"), field) for t, field in FIELDS.items()}
    if (rows != {i: prior.revise(row, disclosure.get(i)) for i, row in original.items()}
            or any(row["scenario_group"] != manifest[i]["scenario_group"] for i, row in rows.items())
            or predicted["task2a"] != column(rows, "risk_domains")):
        raise ValueError(f"{split}/{name}: disclosure facts or domains do not match the frozen inputs")
    decisions = predicted["task3"]
    if name == "omission":
        prior.restore_omission(column(rows, "intervention"), baseline, decisions)
        if (targets(rows, gold) != targets(original, gold)
                or len(targets(rows, gold)) != {"gate": 16, "dev": 8}[split]):
            raise ValueError(f"{split}: frozen omission target set changed")
    elif decisions != column(rows, "intervention") or (name == "specialist" and decisions.keys() != baseline.keys()):
        raise ValueError(f"{split}/{name}: frozen interventions do not match")
    return rows, decisions, paths


def metrics(dest, split, name, arm, rows, decisions, gold, refs, config, paths):
    result = {}
    for task, field in FIELDS.items():
        pred = column(rows, field) if task == "task2a" else decisions
        if arm == "baseline":
            path = paths[task]
            m = json.loads((ROOT / path / "metrics.json").read_text())
            check = (compute_metrics(rows, {i: gold[i] for i in gold if i in rows}, task)
                     if task == "task2a" else task3_metrics(decisions, refs))
            if any(m[k] != v for k, v in check.items()):
                raise ValueError(f"{path}: saved score differs from the frozen predictions")
        else:
            path = prior.COMBINED / task / f"access-{name}-{arm}-{split}" / RUN_ID
            cfg = dict(config, task=task, arm=arm, group=name, excluded_ids=sorted(gold.keys() - pred.keys()))
            if task == "task2a":
                cfg.pop("reference_file")
            m = evaluator_run(dest / path, cfg, field, {i: pred[i] for i in sorted(pred)})
            if task == "task3":
                with (dest / path / "facts.jsonl").open("x") as f:
                    for i in sorted(rows):
                        print(json.dumps(rows[i]), file=f)
        if not m["complete"] or m["n_success"] != len(pred):
            raise ValueError(f"{path}: incomplete evaluation")
        result[task + "_path"] = str(path)
        result.update({k: v for k, v in m.items() if k.startswith(task + "_")})
    return result


def paired(new, old, gold, refs, manifest):
    return {
        "task2a": prior.domain_change(column(old[0], "risk_domains"), column(new[0], "risk_domains"), gold, manifest),
        "task3": compare(new[1], old[1], refs, manifest),
    }


def stage_split(dest, split):
    folder, history = ANALYSIS / split, prior.ANALYSIS / split
    originals = {name: by_id(ROOT / history / f"{name}.jsonl") for name in prior.GROUPS}
    disclosure = prior.check_verdicts(originals, by_id(ROOT / history / "reviews.jsonl"))
    blind = {key: by_id(ROOT / folder / f"{key}.jsonl") for key in ("recipient", "scope")}
    choices = removals(disclosure, **blind)
    manifest = by_id(ROOT / "data/raw/split_manifest.jsonl")
    baseline_path = prior.COMBINED / "task3" / f"review-baseline-{split}" / "20261230-review-v1"
    baseline = column(by_id(ROOT / baseline_path / "predictions.jsonl"), "intervention")
    data = "data/raw/train.jsonl" if split == "gate" else "data/raw/dev.jsonl"
    reference = "data/task3/" + ("train_intervention_reference.jsonl" if split == "gate" else "dev_intervention_labels.jsonl")
    gold, stored = by_id(ROOT / data), by_id(ROOT / reference)
    folds = json.loads((ROOT / "data/splits/train_cv5_folds.json").read_text())["folds"]
    expected = {i for i in gold if split == "dev" or folds[i] in (2, 3, 4)}
    if (originals["astra"].keys() != expected or not baseline.keys() <= expected
            or tuple(len(originals[g]) for g in prior.GROUPS) != {"gate": (341, 304, 176), "dev": (143, 143, 81)}[split]):
        raise ValueError(f"{split}: frozen cohort mismatch")
    summary = {"run_id": RUN_ID, "split": split, "policy_id": DEFAULT_POLICY, "groups": {},
               "reviews": {k: Counter(column(rows, "verdict").values()) for k, rows in blind.items()},
               "bootstrap": {"unit": "scenario_group", "seed": 731, "task3_require_all_reference_classes": True}}
    for name, original in originals.items():
        frozen, old, paths = control(split, name, original, disclosure, manifest, baseline, gold)
        refs = {i: policy_label(gold[i]) for i in sorted(old)}
        if any(stored[i]["intervention"] != ref for i, ref in refs.items()):
            raise ValueError(f"{split}/{name}: reference interventions differ from policy")
        target = targets(frozen, gold)
        eligible = {i for i, r in frozen.items() if PRIVACY in r["risk_domains"] and disclosure[i] == "yes"}
        sources = {task: str(path) for task, path in paths.items()}
        sources.update(disclosure=str(history / "reviews.jsonl"), recipient=str(folder / "recipient.jsonl"),
                       scope=str(folder / "scope.jsonl"))
        if name == "omission":
            sources["non_reviewed"] = str(baseline_path)
        config = dict(run_id=RUN_ID, model="combined", evaluation_subset=split, policy_id=DEFAULT_POLICY,
                      split="train-cv" if split == "gate" else "dev", data_file=data, reference_file=reference, sources=sources)
        arms = {"baseline": (frozen, old)}
        arms.update({key: apply(frozen, old, remove & eligible) for key, remove in choices.items()})
        group = {"task2a_n": len(frozen), "task3_n": len(old), "eligible": len(eligible),
                 "eligible_targets": len(eligible & target), "support": Counter(refs.values()), "comparisons": {}}
        for arm, (rows, decisions) in arms.items():
            group[arm] = stats(rows, decisions, frozen, target, gold, refs)
            group[arm].update(metrics(dest, split, name, arm, rows, decisions, gold, refs, config, paths))
            if arm != "baseline":
                group["comparisons"][arm + "_vs_baseline"] = paired(arms[arm], arms["baseline"], gold, refs, manifest)
        if name == "omission":
            for other in blind:
                group["comparisons"]["combined_vs_" + other] = paired(arms["combined"], arms[other], gold, refs, manifest)
        summary["groups"][name] = group
    (dest / folder).mkdir(parents=True)
    (dest / folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Create new runs and summaries without overwriting.")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        for split in ("gate", "dev"):
            stage_split(Path(temp), split)
        finish(Path(temp), args.write)
    print("Wrote" if args.write else "Verified", RUN_ID, "gate and dev, three sources and three access rules.")


if __name__ == "__main__":
    main()
