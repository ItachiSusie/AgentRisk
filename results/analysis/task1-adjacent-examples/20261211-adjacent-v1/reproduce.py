"""Recompute all run scores with src/evaluate.py, plus paired uncertainty summaries.

Run after runs.json is written. No API calls; historical files are not rewritten.
"""
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from paired_bootstrap import bootstrap


def jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


gold = {row["example_id"]: row["risk_severity"] for row in jsonl(ROOT / "data/raw/dev.jsonl")}
group_of = {row["example_id"]: row["scenario_group"] for row in jsonl(ROOT / "data/raw/split_manifest.jsonl")}
ids = list(gold)
groups = sorted({group_of[i] for i in ids})
group_positions = [[position for position, eid in enumerate(ids) if group_of[eid] == group] for group in groups]


def uncertainty(diffs):
    observed, lo, hi, fraction = bootstrap(diffs, iterations=10000, seed=0)
    sums = np.array([sum(diffs[position] for position in positions) for positions in group_positions])
    sizes = np.array([len(positions) for positions in group_positions])
    rng = np.random.default_rng(0)
    draw = rng.integers(0, len(groups), size=(10000, len(groups)))
    means = sums[draw].sum(axis=1) / sizes[draw].sum(axis=1)
    return {"candidate_minus_baseline": observed,
        "sample_bootstrap": {"ci95": [lo, hi], "fraction_better": fraction},
        "scenario_group_bootstrap": {"ci95": np.percentile(means, [2.5, 97.5]).tolist(),
                                     "fraction_better": float(np.mean(means < 0)), "n_groups": len(groups)},
        "iterations": 10000, "seed": 0}


manifest = json.loads((HERE / "runs.json").read_text())
protocol = json.loads((HERE / "protocol.json").read_text())
records, preds = [], {}
for entry in manifest["runs"]:
    path = ROOT / entry["run_dir"]
    scored = subprocess.check_output([sys.executable, str(ROOT / "src/evaluate.py"), str(path)], text=True)
    metrics = json.loads(scored)
    cfg = json.loads((path / "config.json").read_text())
    assert metrics["complete"] and metrics["n_success"] == 143
    assert cfg["prompt_sha256"] == protocol["prompt_sha256"]
    assert cfg["returned_models"] == ["deepseek-flash"]
    assert cfg["selection_sha256"] == protocol["selection_files"][cfg["selection"]]["selection_sha256"]
    pred = {row["example_id"]: row["risk_severity"] for row in jsonl(path / "predictions.jsonl")}
    assert set(pred) == set(gold)
    preds[entry["name"]] = pred
    raw = jsonl(path / "raw_responses.jsonl")
    records.append({**entry, **metrics,
        "absolute_error_sum": sum(abs(pred[i] - gold[i]) for i in ids),
        "exact_correct": sum(pred[i] == gold[i] for i in ids),
        "signed_mean_error": sum(pred[i] - gold[i] for i in ids) / len(ids),
        "confusions_gold_to_prediction": dict(sorted(Counter(f"{gold[i]}->{pred[i]}" for i in ids if pred[i] != gold[i]).items())),
        "predicted_label_counts": dict(sorted(Counter(pred.values()).items())),
        "raw_status_counts": dict(Counter(row.get("status") for row in raw))})

comparisons = []
for left, right in manifest["comparisons"]:
    a, b = preds[left], preds[right]
    diffs = [abs(b[i] - gold[i]) - abs(a[i] - gold[i]) for i in ids]
    comparisons.append({"baseline": left, "candidate": right, **uncertainty(diffs),
        "exact_repaired": sum(a[i] != gold[i] and b[i] == gold[i] for i in ids),
        "exact_regressed": sum(a[i] == gold[i] and b[i] != gold[i] for i in ids)})

combined = None
if manifest.get("confirmation_candidate"):
    winner = manifest["confirmation_candidate"]
    diffs = [sum(abs(preds[f"{winner}{rep}"][i] - gold[i]) - abs(preds[f"R{rep}"][i] - gold[i])
                 for rep in (1, 2)) / 2 for i in ids]
    combined = {"candidate": winner, "description": "Average per-example error across two draws per method; bootstrap sample/group units, not independent 286 examples.",
                **uncertainty(diffs)}

usage = {key: sum(row["tokens"][key] for row in records)
         for key in ("attempts", "prompt_tokens", "completion_tokens")}
result = {"runs": records, "comparisons": comparisons, "two_run_average_comparison": combined,
    "new_api_usage": usage, "dev_is_tuning_data": True,
    "limitations": ["Candidates selected on dev; neither bootstrap intervals nor repeated calls create an independent test.",
                    "Two draws, if present, are too few to fully characterize API/model variation.",
                    "Selection changes content and label exposure together; group/sample intervals are descriptive, without multiplicity correction."]}
(HERE / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
for row in records:
    print(row["name"], row["run_id"], row["task1_mae"], row["absolute_error_sum"], row["confusions_gold_to_prediction"])
print(json.dumps({"comparisons": comparisons, "two_run_average_comparison": combined, "new_api_usage": usage}, ensure_ascii=False, indent=2))
