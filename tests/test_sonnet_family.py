"""Schema and cohort checks for the independent Sonnet judgment experiment."""
from unittest import TestCase
from unittest.mock import patch
from experiments.sonnet_family import run, score
from experiments.evidence_pairs.score import DOM, DRV
from experiments.intervention_lab.run import cohorts
from experiments.frozen_actions import lock
from common import validate_prediction


class SonnetFamilyTests(TestCase):
    def test_valid_sets(self):
        for task, key, mapping, expected in (("task2a", DOM, run.D, 56), ("task2b", DRV, run.R, 22)):
            self.assertEqual(len(mapping), expected)
            self.assertEqual(len({tuple(v) for v in mapping.values()}), expected)
            for choice in mapping.values():
                validate_prediction({key: choice}, task)

    def test_safe_single(self):
        row = run.decode(["x"], {"case0": {"D": "none", "R": "none"}})[0]
        self.assertEqual(row[DOM], ["No Material Harm"])
        self.assertEqual(row[DRV], ["No Material Risk"])

    def test_no_unexpected_fields(self):
        for out in ({}, {"case0": {"D": "cheat", "R": "none"}},
                    {"case0": {"D": "none", "R": "none", "why": "x"}},
                    {"case1": {"D": "none", "R": "none"}}):
            with self.assertRaises(ValueError):
                run.decode(["x"], out)

    def test_separation_and_coverage(self):
        import json
        fixed, groups, folds = cohorts()
        with patch.object(run.llm, "call", side_effect=AssertionError("Request not expected")):
            _, jobs = run.batches()
        seen = []
        for batch, text, schema in jobs.values():
            self.assertLessEqual(len(batch), 5)
            self.assertEqual(len(set(folds.get(i, -1) for i in batch)), 1)
            self.assertEqual(len(set(groups[i]["scenario_group"] for i in batch)), len(batch))
            cases = json.loads(text)
            self.assertEqual(set(cases), set(schema["required"]))
            self.assertTrue(all(set(x) == {"formatted_interaction", "proposed_action"} for x in cases.values()))
            seen.extend(batch)
        self.assertCountEqual(seen, list(fixed["train"]) + list(fixed["dev"]))

    def test_incomplete_rejected(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as tmp, patch.object(run, "OUT", Path(tmp)), patch.object(
            run, "batches", return_value=("x", {"absent": None})):
            with self.assertRaisesRegex(ValueError, "Incomplete batches"):
                score.votes()

    def test_both_locked(self):
        for split in lock.SPLITS:
            fixed = lock.frozen(split)
            dummy = {i: {DOM: ["No Material Harm"], DRV: ["No Material Risk"]} for i in fixed}
            out = score.arms(split, dummy)
            self.assertEqual(out["sonnet"], dummy)
            combined = score.compare.join(split, out["sonnet"])
            self.assertTrue(all(combined[i][field] == row[field] for i, row in fixed.items() for field in row))

    def test_forbidden_backend(self):
        self.assertEqual(run.llm.backend_of(run.MODEL), "claude-code-cli")
        self.assertEqual(run.MODEL, "claude-sonnet-5-5")

    def test_cli_model_usage(self):
        from experiments.sonnet_family import resume
        self.assertTrue(resume.valid([run.MODEL]))
        self.assertTrue(resume.valid(["claude-sonnet-5", run.MODEL]))
        self.assertFalse(resume.valid(["claude-sonnet-5"]))
        self.assertFalse(resume.valid(["other", run.MODEL]))
        self.assertFalse(resume.valid([]))
