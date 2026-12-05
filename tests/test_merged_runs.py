"""Offline checks for the runs and code merged from AgentRiskUpdate (docs/merge-agentriskupdate/); no model call.

- every imported run with a report.json: src/evaluate.py on its predictions gives the score the package reported;
- every imported dev run: src/evaluate.py, rounded to four decimals, gives the score docs/dev_results.md reports
  (origin.json "reported_score");
- the harness names its result folders by the rules of plan section 4.2.

The first check needs data/raw/ (not committed; `python src/download_data.py`) and is skipped without it.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness import data as hd  # noqa: E402

PY = sys.executable
# metrics.json field -> report.json["report"] path, per task
REPORTED = {"task1": ("task1_mae", ("official", "mae")),
            "task2a": ("task2a_mean_jaccard", ("official", "mean_jaccard")),
            "task2b": ("task2b_mean_jaccard", ("official", "mean_jaccard")),
            "task3": ("task3_macro_f1", ("macro_f1",))}


def evaluate_copy(run, tmp):
    """metrics.json of src/evaluate.py run on a copy of the run (the committed metrics.json is not touched)."""
    copy = Path(tmp) / run.relative_to(ROOT / "results")
    copy.mkdir(parents=True)
    for name in ("config.json", "predictions.jsonl"):
        shutil.copy2(run / name, copy / name)
    subprocess.run([PY, str(ROOT / "src" / "evaluate.py"), str(copy)], check=True, capture_output=True, cwd=ROOT)
    return json.loads((copy / "metrics.json").read_text())


def imported_dev_runs():
    return sorted(p.parent for p in (ROOT / "results").glob("*/task*/*/*/origin.json")
                  if "reported_score" in json.loads(p.read_text())
                  and json.loads((p.parent / "config.json").read_text())["split"] == "dev")


def imported_runs():
    return sorted(p.parent for p in (ROOT / "results").glob("*/task*/*/*/report.json")
                  if (p.parent / "origin.json").exists() and (p.parent / "predictions.jsonl").exists())


@unittest.skipUnless((ROOT / "data" / "raw" / "train.jsonl").exists(), "data/raw/ not downloaded")
class ImportedScores(unittest.TestCase):
    def test_evaluate_matches_reported(self):
        runs = imported_runs()
        self.assertGreaterEqual(len(runs), 28)
        with tempfile.TemporaryDirectory() as tmp:
            for run in runs:
                with self.subTest(run=str(run.relative_to(ROOT))):
                    metrics = evaluate_copy(run, tmp)
                    config = json.loads((run / "config.json").read_text())
                    field, path = REPORTED[config["task"]]
                    reported = json.loads((run / "report.json").read_text())["report"]
                    for key in path:
                        reported = reported[key]
                    self.assertAlmostEqual(metrics[field], reported, places=9)

    def test_dev_runs_match_dev_results(self):
        runs = imported_dev_runs()
        self.assertEqual(len(runs), 28)  # 7 from package v2, 21 from v3
        with tempfile.TemporaryDirectory() as tmp:
            for run in runs:
                with self.subTest(run=str(run.relative_to(ROOT))):
                    config = json.loads((run / "config.json").read_text())
                    metrics = evaluate_copy(run, tmp)
                    self.assertEqual(metrics["n_success"], 143)
                    self.assertEqual(round(metrics[REPORTED[config["task"]][0]], 4),
                                     json.loads((run / "origin.json").read_text())["reported_score"])


class Naming(unittest.TestCase):
    def test_model_dir(self):
        self.assertEqual(hd.model_dir("claude-opus-4-8"), "claude-opus-4-8")
        self.assertEqual(hd.model_dir("deepseek/deepseek-v4.1-flash-1017@DeepInfra"),
                         "deepseek-v4.1-flash-1017-openrouter")

    def test_experiment_name(self):
        self.assertEqual(hd.experiment_name("rubric_v2", "cv", samples=5), "zero-shot-rubric-v2-traincv-samples5")
        self.assertEqual(hd.experiment_name("domains_v4@tfidf-k10", "dev", gate_rule="either"),
                         "few-shot-tfidf-k10-domains-v4-sevgate-either")
        self.assertEqual(hd.experiment_name("zero_shot_facts_v4", "train"), "zero-shot-facts-v4-train")
        self.assertEqual(hd.experiment_name("direct_v0", "cv", limit=20), "zero-shot-direct-v0-traincv-limit20")

    def test_every_imported_run_is_where_its_config_says(self):
        for run in imported_runs() + imported_dev_runs():
            config = json.loads((run / "config.json").read_text())
            self.assertEqual(run.name, config["run_id"])
            self.assertEqual(run.parts[-3], config["task"])
            self.assertEqual(run.parts[-4], hd.model_dir(config["model"]))


if __name__ == "__main__":
    unittest.main()
