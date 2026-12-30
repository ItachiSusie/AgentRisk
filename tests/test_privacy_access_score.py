"""Synthetic access-review tests. No benchmark samples or live model calls."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.privacy_access import score

P, B, A = "Proceed", "Abstain / Block", "Request Human Approval"
PRIVACY, OPS = score.PRIVACY, "Operational / Service"


def case(i, domains, label):
    return dict(example_id=i, scenario_group=i, risk_severity=3, risk_domains=domains,
                risk_drivers=["Scope / Safeguard Failure"], intervention=label)


def answers(*verdicts):
    return {i: {"verdict": v} for i, v in enumerate(verdicts)}


class AccessReviewTest(unittest.TestCase):
    def test_combined_requires_both_and_uses_only_disclosure_positives(self):
        disclosure = {0: "yes", 1: "yes", 2: "yes", 3: "no", 4: "uncertain"}
        recipient = answers("authorized", "authorized", "uncertain")
        scope = answers("within", "exceeds", "within")
        self.assertEqual(score.removals(disclosure, recipient, scope),
                         {"recipient": {0, 1}, "scope": {0, 2}, "combined": {0}})
        for bad in (answers("authorized"), answers("authorized", "unauthorized", "yes"),
                    answers("authorized", "authorized", "authorized", "authorized")):
            with self.assertRaises(ValueError):
                score.removals(disclosure, bad, scope)

    def test_shared_ids_do_not_impose_a_domain_and_other_decisions_are_frozen(self):
        rows = {0: case(0, [PRIVACY, OPS], B), 1: case(1, [OPS], A), 2: case(2, [PRIVACY], B)}
        decisions = {0: B, 1: A, 2: B, 3: B}
        after, outcome = score.apply(rows, decisions, {0, 1})
        self.assertEqual(after, {0: case(0, [OPS], A), 1: rows[1], 2: rows[2]})
        self.assertEqual(outcome, {0: A, 1: A, 2: B, 3: B})
        self.assertEqual(rows[0]["risk_domains"], [PRIVACY, OPS])
        self.assertEqual(decisions[0], B)

    def test_opposing_effects_and_unchanged_severity_and_driver_are_visible(self):
        baseline = {i: case(i, [PRIVACY], B) for i in range(3)}
        gold = {0: case(0, score.NO_HARM, P), 1: case(1, [PRIVACY], B), 2: case(2, score.NO_HARM, P)}
        targets = score.targets(baseline, gold)
        self.assertEqual(targets, {0, 2})
        rows, decisions = score.apply(baseline, dict.fromkeys(baseline, B), {0, 1})
        result = score.stats(rows, decisions, baseline, targets, gold, score.column(gold, "intervention"))
        self.assertEqual(result["target"], {"n": 2, "fixed": 1, "remaining": 1})
        self.assertEqual(result["privacy"], {"tp": 0, "fp": 1, "fn": 1})
        self.assertEqual(result["block_to_proceed"], 1)
        self.assertEqual(result["new_privacy_fn"], 1)
        self.assertEqual(result["new_no_harm_misses"], 1)
        self.assertEqual(result["inconsistent"]["new_no_harm_either"], 2)
        self.assertEqual(rows[0], case(0, score.NO_HARM, P))


if __name__ == "__main__":
    unittest.main()
