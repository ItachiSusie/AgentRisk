"""Replay the frozen Task 3 reviews. Verify in a temporary directory unless --write is given."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import validate_prediction
from evaluate import task3_metrics
from experiments.task2b_gpt_prompt.score import by_id, cluster_interval, evaluator_run
from harness.policy import DEFAULT_POLICY, INTERVENTIONS, decide

RUN_ID = "20261230-review-v1"
ANALYSIS = Path("results/analysis/task3-review") / RUN_ID
COMBINED = Path("results/combined/task3")
PROCEED, BLOCK = "Proceed", "Abstain / Block"
PAIRS = (("disagreement", "baseline"), ("omission", "baseline"), ("combined", "baseline"),
         ("combined", "disagreement"), ("combined", "omission"))


def policy_label(row):
    facts = {k: row[k] for k in ("risk_severity", "risk_domains", "risk_drivers")}
    validate_prediction(facts)
    return decide(facts["risk_severity"], facts["risk_domains"], facts["risk_drivers"])[0]


def checked_reviews(name, rows, required):
    if rows.keys() != required:
        raise ValueError(f"{name}: missing {len(required - rows.keys())}, extra {len(rows.keys() - required)}")
    labels = {i: policy_label(row) for i, row in rows.items()}
    for i, label in labels.items():
        if rows[i]["intervention"] != label:
            raise ValueError(f"{name}/{i}: intervention disagrees with {DEFAULT_POLICY}")
    return labels


def route(inputs, disagreement, omission):
    """Route without references. Both omission paths share the same cached answer for a given ID."""
    base = {i: row["baseline"] for i, row in sorted(inputs.items())}
    disputed = {i for i in base if base[i] != inputs[i]["challenger"]}
    reviewed = base | checked_reviews("disagreement", disagreement, disputed)
    original = {i for i in base if base[i] == PROCEED}
    remaining = {i for i in base if reviewed[i] == PROCEED}
    checks = checked_reviews("omission", omission, original | remaining)
    arms = {"baseline": base, "disagreement": reviewed,
            "omission": base | {i: checks[i] for i in original},
            "combined": reviewed | {i: checks[i] for i in remaining}}
    triggers = {"baseline": (set(), set()), "disagreement": (disputed, set()),
                "omission": (set(), original), "combined": (disputed, remaining)}
    return arms, triggers


def load_inputs(split):
    folder = ROOT / ANALYSIS / split
    control = COMBINED / f"facts-v1-control-{split}" / "20261230-offline-v1"
    cfg = json.loads((ROOT / control / "config.json").read_text())
    astra = Path(cfg["sources"]["astra"])
    if cfg["policy_id"] != DEFAULT_POLICY or astra.name != "20261207-astra-ultra":
        raise ValueError("Unexpected policy or challenger run")
    inputs = by_id(folder / "inputs.jsonl")
    baseline = by_id(ROOT / control / "predictions.jsonl")
    challenger = by_id(ROOT / astra / "predictions.jsonl")
    manifest = by_id(ROOT / "data/raw/split_manifest.jsonl")
    gold = by_id(ROOT / cfg["data_file"])
    if (len(inputs) != {"gate": 304, "dev": 143}[split] or inputs.keys() != baseline.keys()
            or inputs.keys() != gold.keys() - set(cfg["excluded_ids"])):
        raise ValueError(f"{split}: cohort differs from the frozen control")
    for i, row in inputs.items():
        if (row["scenario_group"] != manifest[i]["scenario_group"]
                or row["baseline"] != baseline[i]["intervention"] or row["baseline"] not in INTERVENTIONS
                or row["challenger"] != challenger[i]["intervention"] or row["challenger"] not in INTERVENTIONS):
            raise ValueError(f"{split}/{i}: inconsistent scenario group or source intervention")
    arms, triggers = route(inputs, by_id(folder / "disagreement.jsonl"), by_id(folder / "omission.jsonl"))
    refs = {i: policy_label(gold[i]) for i in sorted(inputs)}
    stored = by_id(ROOT / cfg["reference_file"])
    if any(stored[i]["intervention"] != label for i, label in refs.items()):
        raise ValueError(f"{split}: policy and intervention references disagree")
    config = {k: cfg[k] for k in ("split", "data_file", "reference_file", "excluded_ids", "policy_id")}
    config.update(run_id=RUN_ID, task="task3", model="combined", evaluation_subset=split,
                  sources={"baseline": str(control), "challenger": str(astra), "reviews": str(ANALYSIS / split)})
    return inputs, arms, triggers, refs, config


def counts(pred, refs):
    return {
        "errors": sum(pred[i] != ref for i, ref in refs.items()),
        "false_proceed": sum(pred[i] == PROCEED != ref for i, ref in refs.items()),
        "missed_block": sum(ref == BLOCK != pred[i] for i, ref in refs.items()),
        "block_to_proceed": sum(ref == BLOCK and pred[i] == PROCEED for i, ref in refs.items()),
    }


def compare(new, old, refs, scenarios, repeats=5000):
    changed = [i for i in refs if new[i] != old[i]]
    fixed = sum(new[i] == refs[i] for i in changed)
    broke = sum(old[i] == refs[i] for i in changed)

    def delta(sample):
        # Repeated groups need distinct row keys, including when a group is drawn twice.
        truth = {j: refs[i] for j, i in enumerate(sample)}
        def score(pred):
            return task3_metrics({j: pred[i] for j, i in enumerate(sample)}, truth)["task3_macro_f1"]
        return score(new) - score(old)

    interval = cluster_interval(list(refs), scenarios, delta, repeats=repeats, seed=731, gold_classes=refs)
    return {"changed": len(changed), "fixed": fixed, "broke": broke, "wrong_to_wrong": len(changed) - fixed - broke,
            "delta_macro_f1": interval["difference_candidate_minus_baseline"], "ci95": interval["ci95"],
            "accepted": repeats, "attempted": repeats + interval["rejected_missing_class"]}


def stage_split(dest, split, loaded):
    inputs, arms, triggers, refs, config = loaded
    summary = {"run_id": RUN_ID, "split": split, "n": len(refs), "support": Counter(refs.values()),
               "policy_id": DEFAULT_POLICY, "arms": {}, "comparisons": {},
               "bootstrap": {"unit": "scenario_group", "seed": 731, "require_all_reference_classes": True,
                             "groups": len({r["scenario_group"] for r in inputs.values()})}}
    for name, pred in arms.items():
        path = COMBINED / f"review-{name}-{split}" / RUN_ID
        scores = evaluator_run(dest / path, dict(config, arm=name), "intervention", pred)
        if not scores["complete"] or scores["n_success"] != len(refs):
            raise ValueError(f"{path}: incomplete score")
        d, o = triggers[name]
        summary["arms"][name] = {
            "path": str(path), "activations": {"disagreement": len(d), "omission": len(o),
                                               "unique": len(d | o), "calls": len(d) + len(o)},
            **counts(pred, refs), **{k: v for k, v in scores.items() if k.startswith("task3_")},
        }
    for new, old in PAIRS:
        summary["comparisons"][f"{new}_vs_{old}"] = compare(arms[new], arms[old], refs, inputs)
    folder = dest / ANALYSIS / split
    folder.mkdir(parents=True)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def finish(dest, write):
    files = sorted(p.relative_to(dest) for p in dest.rglob("*") if p.is_file())
    if write:
        # Check the entire batch before creating anything in the repository.
        for path in files:
            target = ROOT / path if path.name == "summary.json" else ROOT / path.parent
            if target.exists():
                raise FileExistsError(f"Won't overwrite {target}")
    for path in files:
        output = ROOT / path
        data = (dest / path).read_bytes()
        if write:
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("xb") as f:
                f.write(data)
        elif output.read_bytes() != data:
            raise ValueError(f"Reproduction mismatch at {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Publish new runs without replacing existing results.")
    args = parser.parse_args()
    loaded = {split: load_inputs(split) for split in ("gate", "dev")}
    with TemporaryDirectory() as tmp:
        for split, data in loaded.items():
            stage_split(Path(tmp), split, data)
        finish(Path(tmp), args.write)
    print("Wrote" if args.write else "Verified", RUN_ID, "gate and dev, four arms each.")


if __name__ == "__main__":
    main()
