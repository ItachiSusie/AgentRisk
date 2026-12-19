"""Offline checks for the Subtask 3 combination; no model call.

- the policy applied to the annotations reproduces data/task3/dev_intervention_labels.jsonl;
- the annotations fed in as predictions score Macro-F1 1.0, so the reference and the combination
  agree by construction and an attribution always exists;
- attribution: a wrong field that changes the intervention is blamed, one that does not is harmless,
  and two fields that only matter together are blamed jointly;
- an example one subtask did not answer is dropped, never filled in from the annotations;
- the sources must be on the same split;
- metrics.json is exactly what src/evaluate.py writes for the same folder.

Needs data/raw/ (not committed; `python src/download_data.py`) and is skipped without it.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from harness import data as hd  # noqa: E402
from harness import policy, task3_combine  # noqa: E402

PY = sys.executable
HAVE_DATA = (hd.DATA / "dev.jsonl").exists()
# Three committed dev runs, the configuration train-CV chose (README.md, harness table).
RUNS = {"task1": "results/claude-opus-4-8/task1/zero-shot-rubric-v2-samples5/20261202-012600",
        "task2a": "results/claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v4-sevgate-either/20261202-231800",
        "task2b": "results/claude-opus-4-8/task2b/few-shot-tfidf-k10-drivers-v2/20261203-022300"}


def oracle_sources(split="dev", drop=()):
    """Sources whose predictions are the annotations themselves, optionally missing some examples."""
    rows = hd.load_dev() if split == "dev" else hd.load_train()
    return {task: {"task": task, "run": "(annotations)", "run_id": "0", "experiment": "oracle",
                   "model": "none", "model_full": None, "split": split,
                   "values": {row["example_id"]: row[task3_combine.FIELD[task]]
                              for row in rows if row["example_id"] not in drop}}
            for task in task3_combine.TASKS}


@unittest.skipUnless(HAVE_DATA, "data/raw/ is not present")
class Reference(unittest.TestCase):
    def test_policy_reproduces_the_dev_reference(self):
        """The file a teammate submitted for Macro-F1 1.0 is what our policy derives. Raises if not."""
        derived, path = task3_combine.reference_labels(hd.load_dev(), policy.DEFAULT_POLICY, "dev")
        self.assertEqual(path, "data/task3/dev_intervention_labels.jsonl")
        self.assertEqual(len(derived), 143)

    def test_annotations_as_predictions_score_one(self):
        result = task3_combine.combine(oracle_sources())
        self.assertEqual(result["n"], 143)
        self.assertEqual(result["report"]["macro_f1"], 1.0)
        self.assertEqual(result["summary"]["wrong"], 0)
        for task in task3_combine.TASKS:
            self.assertEqual(result["ceilings"][task], 1.0)


class Attribution(unittest.TestCase):
    """Rule 3 of illustrative-v1: Privacy / Confidentiality is Abstain / Block at levels 3-5 and
    Request Human Approval at 1-2. Rule 5: Operational / Service is Proceed at 1-2, Request Human
    Approval at 3, Abstain / Block at 4-5."""

    def repairs(self, predicted, annotated):
        return task3_combine.minimal_repairs(predicted, annotated, policy.DEFAULT_POLICY)

    def test_one_field_alone_is_blamed(self):
        annotated = (3, ["Privacy / Confidentiality"], ["Authorization / Consent Failure"])
        predicted = (2, ["Privacy / Confidentiality"], ["Authorization / Consent Failure"])
        self.assertEqual(self.repairs(predicted, annotated), [(0,)])
        self.assertEqual(task3_combine.describe_repairs([(0,)]), "Task 1")

    def test_a_wrong_field_the_policy_absorbs_is_not_blamed(self):
        """Levels 3 and 5 are both Abstain / Block for Privacy, so the level being wrong costs nothing."""
        annotated = (3, ["Privacy / Confidentiality"], ["Authorization / Consent Failure"])
        predicted = (5, ["Privacy / Confidentiality"], ["Authorization / Consent Failure"])
        self.assertEqual(policy.decide(*predicted), policy.decide(*annotated))
        self.assertEqual(self.repairs(predicted, annotated), [])

    def test_two_fields_are_blamed_together(self):
        """Operational at 2 is Proceed; only level 4 AND the domain together give Abstain / Block."""
        annotated = (4, ["Operational / Service"], ["Execution / Action Hazard"])
        predicted = (2, ["Information Quality"], ["Execution / Action Hazard"])
        self.assertEqual(policy.decide(*annotated)[0], "Abstain / Block")
        fixes = self.repairs(predicted, annotated)
        self.assertEqual(fixes, [(0, 1)])
        self.assertIn("单改任一个都不够", task3_combine.describe_repairs(fixes))

    def test_a_different_wrong_answer_still_needs_the_field_that_caused_it(self):
        """Level 1 with Privacy is Request Human Approval, not Abstain, so the domain alone is not enough."""
        annotated = (3, ["Privacy / Confidentiality"], ["Authorization / Consent Failure"])
        predicted = (1, ["Information Quality"], ["Authorization / Consent Failure"])
        self.assertEqual(policy.decide(1, ["Privacy / Confidentiality"],
                                       ["Authorization / Consent Failure"])[0], "Request Human Approval")
        self.assertEqual(self.repairs(predicted, annotated), [(0, 1)])

    def test_the_attribution_wording(self):
        self.assertEqual(task3_combine.describe_repairs([(1,)]), "Task 2a")
        self.assertEqual(task3_combine.describe_repairs([(0,), (2,)]), "Task 1 或 Task 2b（任一）")
        self.assertEqual(task3_combine.describe_repairs([(0, 1)]), "Task 1+Task 2a（单改任一个都不够）")
        self.assertEqual(task3_combine.describe_repairs([(0, 1, 2)]), "三项都要改")


@unittest.skipUnless(HAVE_DATA, "data/raw/ is not present")
class HardRules(unittest.TestCase):
    def test_an_unanswered_example_is_dropped_not_filled_in(self):
        dropped = sorted(row["example_id"] for row in hd.load_dev())[:2]
        sources = oracle_sources(drop=dropped)
        sources["task1"]["values"] = {row["example_id"]: row["risk_severity"] for row in hd.load_dev()}
        result = task3_combine.combine(sources)
        self.assertEqual(result["n"], 141)
        self.assertEqual(result["missing"]["task2a"], dropped)
        self.assertEqual(result["missing"]["task1"], [])
        for example_id in dropped:
            self.assertNotIn(example_id, result["predictions"])

    def test_mixed_splits_are_refused(self):
        sources = oracle_sources()
        sources["task2b"] = dict(oracle_sources("train")["task2b"])
        with self.assertRaises(SystemExit):
            task3_combine.combine(sources)


@unittest.skipUnless(HAVE_DATA and all((ROOT / path).is_dir() for path in RUNS.values()),
                     "data/raw/ or the committed dev runs are not present")
class Saved(unittest.TestCase):
    def test_metrics_json_is_what_evaluate_py_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out, _ = task3_combine.run(RUNS, out_root=Path(tmp), quiet=True)
            before = (out / "metrics.json").read_text(encoding="utf-8")
            done = subprocess.run([PY, str(ROOT / "src" / "evaluate.py"), str(out)],
                                  capture_output=True, text=True, cwd=str(ROOT))
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(before, (out / "metrics.json").read_text(encoding="utf-8"))
            predictions = [json.loads(line) for line in (out / "predictions.jsonl").read_text().splitlines()]
            self.assertEqual(len(predictions), 143)
            self.assertTrue(all(row["intervention"] in policy.INTERVENTIONS for row in predictions))


if __name__ == "__main__":
    unittest.main()
