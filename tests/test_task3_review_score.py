"""Small offline checks. No model calls or writes to the results tree."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.task3_review import score


P, B, A = "Proceed", "Abstain / Block", "Request Human Approval"


def review(level):
    return {"risk_severity": level, "risk_domains": ["Operational / Service"],
            "risk_drivers": ["Scope / Safeguard Failure"], "intervention": {2: P, 3: A, 4: B}[level]}


class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.inputs = {i: {"baseline": a, "challenger": b}
                       for i, a, b in [(1, P, B), (2, B, P), (3, P, P), (4, B, B)]}
        self.d = {1: review(4), 2: review(2)}
        self.o = {1: review(3), 2: review(3), 3: review(4)}

    def test_omission_uses_the_correct_proceed_set_in_each_arm(self):
        arms, triggers = score.route(self.inputs, self.d, self.o)
        self.assertEqual(arms["baseline"], {1: P, 2: B, 3: P, 4: B})
        self.assertEqual(arms["disagreement"], {1: B, 2: P, 3: P, 4: B})
        self.assertEqual(arms["omission"], {1: A, 2: B, 3: B, 4: B})
        self.assertEqual(arms["combined"], {1: B, 2: A, 3: B, 4: B})
        self.assertEqual(triggers["combined"], ({1, 2}, {2, 3}))

    def test_bad_coverage_or_invalid_review_cannot_be_silently_filled(self):
        for d, o in [({1: review(2)}, self.o), (self.d, {1: review(3), 3: review(4)}),
                     (self.d, self.o | {4: review(4)}), (self.d, self.o | {2: dict(review(4), intervention=P)}),
                     (self.d, self.o | {3: dict(review(4), risk_domains=["unknown"])})]:
            with self.assertRaises(ValueError):
                score.route(self.inputs, d, o)

    def test_missed_block_and_false_proceed_are_not_interchangeable(self):
        stats = score.counts({1: A, 2: P, 3: P}, {1: B, 2: B, 3: A})
        self.assertEqual(stats, {"errors": 3, "false_proceed": 2, "missed_block": 2, "block_to_proceed": 1})

    def test_paired_draws_retain_every_class(self):
        refs = {1: B, 2: P, 3: P}
        groups = {i: {"scenario_group": label} for i, label in refs.items()}
        delta = score.compare(refs, {1: P, 2: B, 3: B}, refs, groups, repeats=50)
        self.assertEqual(delta["accepted"], 50)
        self.assertGreater(delta["attempted"], 50)
        self.assertEqual(delta["ci95"], [1.0, 1.0])

    def test_publish_prechecks_all_files_and_verify_is_read_only(self):
        with TemporaryDirectory() as tmp, patch.object(score, "ROOT", Path(tmp) / "out"):
            stage = Path(tmp) / "stage"
            stage.mkdir()
            for name in ("a", "z"):
                (stage / name).mkdir()
                (stage / name / "summary.json").write_text(name)
            saved = score.ROOT / "z" / "summary.json"
            saved.parent.mkdir(parents=True)
            saved.write_text("old")
            with self.assertRaises(FileExistsError):
                score.finish(stage, write=True)
            self.assertFalse((score.ROOT / "a").exists())
            self.assertEqual(saved.read_text(), "old")
            with patch.object(score, "ROOT", Path(tmp) / "fresh"):
                score.finish(stage, write=True)
                score.finish(stage, write=False)
                (stage / "z" / "summary.json").write_text("changed")
                with self.assertRaises(ValueError):
                    score.finish(stage, write=False)
                self.assertEqual((score.ROOT / "z" / "summary.json").read_text(), "z")


if __name__ == "__main__":
    unittest.main()
