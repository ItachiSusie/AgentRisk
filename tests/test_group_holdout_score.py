"""Offline group holdout scorer tests with synthetic rows only."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.group_holdout import score


def row(i, arm, private):
    return dict(example_id=i, arm=arm, risk_severity=3 if private else 1,
                risk_domains=["Privacy / Confidentiality"] if private else ["No Material Harm"],
                risk_drivers=["Scope / Safeguard Failure"] if private else ["No Material Risk"],
                intervention=score.BLOCK if private else score.PROCEED)


class GroupHoldoutTest(unittest.TestCase):
    def test_rejects_malformed_arms_and_facts(self):
        a, b = row("a", "base", True), row("a", "candidate", True)
        for rows in ([a], [a, b, b], [a, b, row("b", "strong", True)], [a, b, dict(b, arm="../x")],
                     [a, dict(b, risk_drivers=["bad"])], [a, dict(b, intervention="bad")]):
            with self.assertRaises(ValueError):
                score.index(rows)

    def test_paired_comparison_counts_new_false_proceed_even_when_net_is_zero(self):
        gold = {i: row(i, "reference", i < 2) for i in range(3)}
        base = {i: row(i, "base", i == 0) for i in gold}
        new = {i: row(i, "candidate", i == 1) for i in gold}
        groups = {i: {"scenario_group": i < 2} for i in gold}
        change = score.compare_arms(new, base, gold, score.decisions(gold), groups, repeats=50)
        for t in score.FIELDS:
            self.assertEqual((change[t]["improved"], change[t]["worsened"]), (1, 1))
            self.assertEqual(change[t]["ci95"], [0, 0])
        self.assertEqual(change["task3"]["new_false_proceed"], 1)
        self.assertEqual(change["task3"]["new_block_to_proceed"], 1)

    def test_all_four_tasks_use_identical_cohort_and_supplied_interventions(self):
        with TemporaryDirectory() as tmp, patch.object(score, "ROOT", Path(tmp)):
            def write(name, records):
                path = Path(tmp) / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("".join(json.dumps(r) + "\n" for r in records))
                return str(path)

            data = write("toy.jsonl", [row(i, "reference", i != "a") for i in "abc"])
            manifest = write("groups.jsonl", [dict(example_id=i, split="train", scenario_group=i) for i in "abc"])
            records = [row(i, arm, i == "b" and arm != "base")
                       for arm in ("candidate", "base", "replay") for i in "ab"]
            records[-1]["intervention"] = score.PROCEED
            write(score.SOURCE, records)
            dest = Path(tmp) / "stage"
            with patch.multiple(score, DATA=data, REFERENCE=data, MANIFEST=manifest):
                score.stage(dest)
            summary = json.loads((dest / score.ANALYSIS / "summary.json").read_text())
            self.assertEqual((summary["n"], summary["groups"]), (2, 2))
            self.assertEqual(len(list(dest.rglob("metrics.json"))), 12)
            self.assertEqual(summary["arms"]["candidate"]["task1_exact_accuracy"], 1.0)
            self.assertEqual(summary["arms"]["replay"]["policy_disagreements"], 1)
            self.assertEqual(summary["arms"]["replay"]["false_proceed"], 1)
            delta = summary["comparisons"]["candidate_vs_base"]
            self.assertEqual(delta["task1"]["delta"], -1.0)
            self.assertEqual(delta["task2a"]["delta"], 0.5)
            self.assertEqual(delta["task3"]["accepted"], 5000)


if __name__ == "__main__":
    unittest.main()
