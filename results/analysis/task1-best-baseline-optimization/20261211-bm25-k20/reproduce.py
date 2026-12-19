"""Offline scoring and comparisons; never overwrites historical run artifacts."""
import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from paired_bootstrap import bootstrap

RUNS = [
    (1, "20261104-084303", "historical"),
    (1, "20261211-153827", "contemporaneous-baseline"),
    (9, "20261211-153859", "candidate"),
    (12, "20261211-153953", "candidate"),
]


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


gold = {r["example_id"]: r["risk_severity"] for r in load_jsonl(ROOT / "data/raw/dev.jsonl")}
rows, predictions = [], []
for version, run_id, role in RUNS:
    path = ROOT / f"results/deepseek-flash/task1/few-shot-bm25-k20-reason-v{version}/{run_id}"
    if role == "historical":
        with tempfile.TemporaryDirectory() as tmp:
            for filename in ("config.json", "predictions.jsonl"):
                shutil.copy2(path / filename, Path(tmp) / filename)
            scored = subprocess.check_output([sys.executable, str(ROOT / "src/evaluate.py"), tmp], text=True)
            metrics = json.loads(scored)
        metrics["tokens"] = json.loads((path / "metrics.json").read_text()).get("tokens")
    else:
        scored = subprocess.check_output([sys.executable, str(ROOT / "src/evaluate.py"), str(path)], text=True)
        metrics = json.loads(scored)
    assert metrics["complete"] and metrics["n_success"] == 143
    pred = {r["example_id"]: r["risk_severity"] for r in load_jsonl(path / "predictions.jsonl")}
    assert set(pred) == set(gold)
    predictions.append(pred)
    config = json.loads((path / "config.json").read_text())
    assert config["returned_models"] == ["deepseek-flash"]
    assert config["k"] == 20 and config["selection"] == "bm25"
    row = {"version": f"reason-v{version}", "role": role, "run_dir": str(path.relative_to(ROOT)),
           **metrics, "prompt_sha256": config["prompt_sha256"],
           "exact_correct": sum(pred[i] == gold[i] for i in gold),
           "absolute_error_sum": sum(abs(pred[i] - gold[i]) for i in gold),
           "confusions_gold_to_prediction": dict(sorted(Counter(
               f"{gold[i]}->{pred[i]}" for i in gold if gold[i] != pred[i]).items()))}
    if role != "historical":
        row["raw_status_counts"] = dict(Counter(r.get("status") for r in load_jsonl(path / "raw_responses.jsonl")))
    rows.append(row)

comparisons = []
for base_idx, candidate_idx in [(0, 1), (1, 2), (1, 3), (0, 3)]:
    base, candidate = predictions[base_idx], predictions[candidate_idx]
    diffs = [abs(candidate[i] - gold[i]) - abs(base[i] - gold[i]) for i in gold]
    observed, lo, hi, fraction = bootstrap(diffs, 10000, seed=0)
    comparisons.append({"base_run": rows[base_idx]["run_dir"], "candidate_run": rows[candidate_idx]["run_dir"],
        "difference_candidate_minus_baseline": observed, "sample_bootstrap_95_interval": [lo, hi],
        "bootstrap_fraction_better": fraction, "iterations": 10000, "seed": 0,
        "exact_repaired": sum(base[i] != gold[i] and candidate[i] == gold[i] for i in gold),
        "exact_regressed": sum(base[i] == gold[i] and candidate[i] != gold[i] for i in gold)})

winner = min(rows[1:], key=lambda row: row["task1_mae"])
usage = {key: sum(row["tokens"][key] for row in rows[1:])
         for key in ("attempts", "prompt_tokens", "completion_tokens")}
result = {"runs": rows, "comparisons": comparisons, "new_api_usage": usage,
    "selected_contemporary_candidate": winner["run_dir"], "historical_best_replaced": False,
    "conclusion": "v12 has the lowest current-run MAE, but does not reliably improve the rerun baseline and does not beat the historical 0.153846.",
    "limitations": ["Dev is tuning data; no independent test.", "One run per current prompt; rerun variation not measured with repeated runs.",
                    "Bootstrap resamples individual examples, not scenario groups; intervals are descriptive after selection.",
                    "Old and new runs are separated in time; a score difference is not proof of provider model changes."]}
(HERE / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
for row in rows:
    print(row["role"], row["version"], row["run_id"], row["task1_mae"], row["confusions_gold_to_prediction"])
print(json.dumps({"comparisons": comparisons, "new_api_usage": usage}, ensure_ascii=False, indent=2))
