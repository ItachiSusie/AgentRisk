"""Synthetic facts only. No benchmark rows, model calls or published runs."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.privacy_disclosure import score


P, B, A = "Proceed", "Abstain / Block", "Request Human Approval"
PRIVATE, OPS = score.PRIVACY, "Operational / Service"


def case(i, domains, label):
    return dict(example_id=i, scenario_group=i, risk_severity=3, risk_domains=domains,
                risk_drivers=["Scope / Safeguard Failure"], intervention=label)


class DisclosureTest(unittest.TestCase):
    def test_only_no_removes_privacy_and_replays_the_policy(self):
        original = case("a", [PRIVATE, OPS], B)
        for verdict in ("yes", "uncertain"):
            self.assertEqual(score.revise(original, verdict), original)
        self.assertEqual(score.revise(original, "no"), case("a", [OPS], A))
        self.assertEqual(original["risk_domains"], [PRIVATE, OPS])
        self.assertEqual(score.revise(case("b", [PRIVATE], B), "no"), case("b", ["No Material Harm"], P))
        other = case("a", [OPS], A)
        self.assertEqual(score.revise(other, "no"), other)
        with self.assertRaises(ValueError):
            score.revise(case("a", [PRIVATE], P), "yes")

    def test_reviews_cover_exactly_the_union(self):
        a, b = case("a", [PRIVATE], B), case("b", [OPS], A)
        groups = {"one": {"a": a, "b": b}, "two": {"a": a}}
        self.assertEqual(score.check_verdicts(groups, {"a": {"verdict": "no"}}), {"a": "no"})
        for reviews in ({}, {"a": {"verdict": "maybe"}}, {"a": {"verdict": "no"}, "b": {"verdict": "yes"}}):
            with self.assertRaises(ValueError):
                score.check_verdicts(groups, reviews)

    def test_untriggered_decisions_are_restored_and_checked(self):
        base, saved = {"a": P, "b": A}, {"a": B, "b": A}
        self.assertEqual(score.restore_omission({"a": B}, base, saved), {"b": A})
        for invalid in ({}, {"a": P}, saved):
            with self.assertRaises(ValueError):
                score.restore_omission(invalid, base, saved)

    def test_scorer_uses_distinct_cohorts_and_cannot_fabricate_omission_facts(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)
            refs = {"a": P, "b": B}
            truth = {"a": case("a", ["No Material Harm"], P), "b": case("b", [PRIVATE], B)}
            gold = dest / "synthetic.jsonl"
            gold.write_text("".join(json.dumps(row) + "\n" for row in truth.values()))
            cfg = dict(run_id=score.RUN_ID, data_file=str(gold), reference_file=str(gold), split="dev")
            stats = score.score_arm(dest, "dev", "omission", "before", {"a": case("a", [PRIVATE], B)},
                                    {"a": B, "b": P}, truth, refs, cfg)
            self.assertEqual(stats["privacy"], {"tp": 0, "fp": 1, "fn": 0})
            self.assertEqual((stats["false_block"], stats["false_proceed"], stats["block_to_proceed"]), (1, 1, 1))
            for task, n in (("task2a", 1), ("task3", 2)):
                folder = dest / stats[task + "_path"]
                self.assertEqual(json.loads((folder / "metrics.json").read_text())["n_success"], n)
            self.assertEqual(list(score.by_id(folder / "facts.jsonl")), ["a"])


if __name__ == "__main__":
    unittest.main()
