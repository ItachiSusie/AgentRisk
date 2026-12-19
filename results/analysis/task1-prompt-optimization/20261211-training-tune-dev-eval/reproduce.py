"""Recompute this experiment offline; uses src/evaluate.py for every score."""
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from paired_bootstrap import bootstrap

RUNS = [
    (4, "20261211-150554", "train"),
    (6, "20261211-150740", "train"),
    (7, "20261211-151215", "train"),
    (8, "20261211-151457", "train"),
    (9, "20261211-152449", "train"),
    (4, "20261211-151708", "dev"),
    (6, "20261211-151708", "dev"),
    (9, "20261211-151855", "dev"),
    (10, "20261211-152149", "dev"),
    (11, "20261211-152348", "dev"),
]


def load_jsonl(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


rows, predictions, golds = [], {}, {}
for version, run_id, split in RUNS:
    path = ROOT / f"results/deepseek-flash/task1/zero-shot-reason-v{version}/{run_id}"
    subprocess.run([sys.executable, str(ROOT / "src/evaluate.py"), str(path)],
                   check=True, stdout=subprocess.DEVNULL)
    metrics = json.loads((path / "metrics.json").read_text())
    config = json.loads((path / "config.json").read_text())
    assert metrics["complete"] and metrics["split"] == split
    assert config["params"]["model"] == "deepseek-flash"
    gold = {r["example_id"]: r["risk_severity"] for r in load_jsonl(ROOT / config["data_file"])}
    pred = {r["example_id"]: r["risk_severity"] for r in load_jsonl(path / "predictions.jsonl")}
    assert set(gold) == set(pred)
    confusion = Counter(f"{gold[i]}->{pred[i]}" for i in gold if gold[i] != pred[i])
    row = {"version": f"reason-v{version}", "run_id": run_id, "run_dir": str(path.relative_to(ROOT)),
           **metrics, "exact_correct": sum(gold[i] == pred[i] for i in gold),
           "confusions_gold_to_prediction": dict(sorted(confusion.items()))}
    rows.append(row)
    predictions[(version, split)] = pred
    golds[split] = gold

comparisons = []
for split, version in [("train", 6), ("dev", 6), ("dev", 9)]:
    gold, base, cand = golds[split], predictions[(4, split)], predictions[(version, split)]
    diffs = [abs(cand[i] - gold[i]) - abs(base[i] - gold[i]) for i in gold]
    observed, lo, hi, fraction = bootstrap(diffs, iterations=10000, seed=0)
    comparisons.append({"split": split, "baseline": "reason-v4", "candidate": f"reason-v{version}",
        "difference_candidate_minus_baseline": observed, "sample_bootstrap_95_interval": [lo, hi],
        "bootstrap_fraction_better": fraction, "iterations": 10000, "seed": 0,
        "exact_repaired": sum(base[i] != gold[i] and cand[i] == gold[i] for i in gold),
        "exact_regressed": sum(base[i] == gold[i] and cand[i] != gold[i] for i in gold)})

usage = {key: sum(row["tokens"][key] for row in rows)
         for key in ("attempts", "prompt_tokens", "completion_tokens")}
assert usage["attempts"] == 5 * 568 + 5 * 143
result = {"runs": rows, "paired_comparisons": comparisons, "deduplicated_usage": usage,
          "usage_note": "The 461-row seed run is excluded; its calls are already in the full baseline.",
          "limitations": ["Dev was used for tuning v9-v11; these are not independent test scores.",
                          "Bootstrap resamples individual examples, not scenario groups; no multiplicity adjustment.",
                          "One prediction per prompt and example; model rerun variation is not measured."]}
(HERE / "results.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
for row in rows:
    print(row["split"], row["version"], row["run_id"], row["task1_mae"],
          f'{row["n_success"]}/{row["n_total"]}', f'exact={row["exact_correct"]}')
print(json.dumps({"paired_comparisons": comparisons, "usage": usage}, ensure_ascii=False, indent=2))
