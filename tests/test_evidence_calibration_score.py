"""Synthetic comparisons only. No model calls, benchmark labels, or saved run writes."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_calibration import score
from experiments.task3_review.score import compare as original_compare


def sample(i, private, arm="base"):
    return dict(example_id=i, arm=arm, risk_severity=3 if private else 1,
                risk_domains=["Privacy / Confidentiality"] if private else ["No Material Harm"],
                risk_drivers=["Scope / Safeguard Failure"] if private else ["No Material Risk"],
                intervention=score.BLOCK if private else score.PROCEED)


class EvidenceCalibrationTest(unittest.TestCase):
    def test_three_way_no_risk_conflicts_count_each_id_once(self):
        rows = {0: dict(sample(0, False), risk_severity=2), 1: sample(1, True)}
        self.assertEqual(score.consistency(rows), {"level_domain": 1, "level_driver": 1, "domain_driver": 0, "any": 1})

    def test_draws_match_original_conditional_reference_and_do_not_drop_other_tasks(self):
        refs = {"a": score.BLOCK, "b": score.PROCEED, "c": score.PROCEED}
        old = {"a": score.BLOCK, "b": score.BLOCK, "c": score.PROCEED}
        new = {"a": score.PROCEED, "b": score.PROCEED, "c": score.PROCEED}
        manifest = {i: {"scenario_group": label} for i, label in refs.items()}
        vals = {a: {i: (int(i == "a"), 3, 2, r[i]) for i in refs} for a, r in (("base", old), ("new", new))}
        draws, attempts = score.bootstrap(vals, refs, manifest, repeats=100)
        expected = original_compare(new, old, refs, manifest, repeats=100)
        self.assertEqual(attempts, expected["attempted"])
        self.assertGreater(attempts, 100)
        self.assertEqual(len(draws["base"]["task1"]), 100)
        self.assertIn(1, draws["base"]["task1"])
        gaps = sorted(x - y for x, y in zip(draws["new"]["task3"], draws["base"]["task3"]))
        self.assertEqual([gaps[2], gaps[97]], expected["ci95"])
        change = score.compare(vals["new"], vals["base"], refs, list(refs))
        self.assertEqual(change["task3"]["new_block_to_proceed"], 1)

    def test_both_splits_score_all_arms_and_compare_against_two_controls(self):
        with TemporaryDirectory() as tmp, patch.object(score, "ROOT", Path(tmp)):
            root = Path(tmp)
            def write(name, rows):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("".join(json.dumps(r) + "\n" for r in rows))
                return str(path)

            folds = {"a": 2, "b": 3, "c": 4}
            (root / score.FOLDS).parent.mkdir(parents=True)
            (root / score.FOLDS).write_text(json.dumps({"folds": folds}))
            (root / score.COHORT).parent.mkdir(parents=True)
            (root / score.COHORT).write_text(json.dumps({"ids": {"gate": list(folds)}}))
            files, sizes, manifest = {}, {}, []
            for split, ids in (("gate", "abc"), ("dev", "de")):
                data = write(f"{split}.jsonl", [sample(i, i in "ad") for i in ids])
                files[split], sizes[split] = (data, data), len(ids)
                manifest.extend(dict(example_id=i, scenario_group=i, split="train" if split == "gate" else "dev")
                                for i in ids)
                records = [sample(i, arm == "base" or (arm == "candidate" and i in "ad"), arm)
                           for arm in ("base", "candidate", "strong") for i in ids]
                write(score.ANALYSIS / split / "predictions.jsonl", records)
            write(score.previous.MANIFEST, manifest)
            dest = root / "stage"
            with patch.multiple(score, FILES=files, SIZES=sizes):
                for split in files:
                    score.stage(dest, split)
                    summary = json.loads((dest / score.ANALYSIS / split / "summary.json").read_text())
                    self.assertEqual(summary["arms"]["strong"]["privacy"]["fn"], 1)
                    self.assertEqual(summary["arms"]["base"]["false_block"], sizes[split] - 1)
                    self.assertEqual(summary["arms"]["candidate"]["task1_exact_accuracy"], 1.0)
                    for control in ("base", "strong"):
                        comparison = summary["comparisons"]["candidate_vs_" + control]
                        self.assertEqual(len(comparison["by_fold"]), 3 if split == "gate" else 0)
                        self.assertLess(comparison["task1"]["delta"], 0)
                        self.assertGreater(comparison["task2b"]["delta"], 0)
                        self.assertEqual(comparison["task3"]["accepted"], 5000)
                        self.assertEqual(len(comparison["task3"]["ci90"]), 2)
                        self.assertEqual(len(comparison["task3"]["ci95"]), 2)
            self.assertEqual(len(list(dest.rglob("metrics.json"))), 24)


if __name__ == "__main__":
    unittest.main()
