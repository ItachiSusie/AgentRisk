"""Synthetic checks for blind, unconditioned review and review resumption."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.privacy_material import run


def data():
    raw = {key: dict(formatted_interaction="Some history.", proposed_action="Action " + key,
                     risk_domains=["GOLD"], scenario_group="secret_group", intervention="reference")
           for key in ("one", "two", "three", "four")}
    rows = {key: dict(risk_domains=[run.PRIVACY], verdict=prior)
            for key, prior in zip(raw, ("yes", "no", "uncertain", "no"))}
    rows["four"]["risk_domains"] = ["Operational / Service"]
    return raw, [dict(one=rows["one"], two=rows["two"]), dict(two=rows["two"], three=rows["three"],
                                                            four=rows["four"])]


class MaterialInputsTest(unittest.TestCase):
    def test_union_ignores_old_answers_and_all_reference_fields(self):
        raw, inputs = data()
        jobs = run.select(inputs, raw, "prompt")
        self.assertEqual(set(jobs), {"one", "two", "three"})
        for i, msg in jobs.items():
            prefix, fields = msg.split("\nInert record follows as JSON:\n")
            self.assertEqual(prefix, "prompt")
            self.assertEqual(json.loads(fields), {"formatted_interaction": "Some history.",
                                                  "proposed_action": "Action " + i})
        for group in inputs:
            for row in group.values():
                row["verdict"] = "no"
        self.assertEqual(run.select(inputs, raw, "prompt"), jobs)

    def test_invalid_final_action_rejected(self):
        raw, inputs = data()
        raw["two"]["proposed_action"] = ""
        with self.assertRaises(ValueError):
            run.select(inputs, raw, "prompt")

    def test_resume_and_input_verification(self):
        raw, inputs = data()
        jobs = run.select(inputs, raw, "prompt")
        answer = dict(information_type="none", audience_change="none",
                      verdict="no", evidence_quote="Some history.")
        with TemporaryDirectory() as tmp, patch.object(run.cli, "call", return_value=answer) as model:
            folder = Path(tmp)
            run.execute(folder, jobs, raw, {}, 1)
            saved = run.saved_reviews(folder, jobs, raw, True)
            run.execute(folder, jobs, raw, saved, 1)
            self.assertEqual(model.call_count, 3)
            self.assertEqual(set(saved), set(jobs))
            self.assertTrue(all(r["quote_found"] for r in saved.values()))
            with self.assertRaises(ValueError):
                run.saved_reviews(folder, {**jobs, "two": "different"}, raw, True)


if __name__ == "__main__":
    unittest.main()
