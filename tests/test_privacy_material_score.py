"""Synthetic checks for the independent privacy harm review."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.privacy_material import score

P, B, A = "Proceed", "Abstain / Block", "Request Human Approval"
PRIVACY, OPS, NONE = score.prior.PRIVACY, "Operational / Service", "No Material Harm"


def case(i, domains, label):
    return dict(example_id=i, scenario_group=i, risk_severity=3, risk_domains=domains,
                risk_drivers=["Scope / Safeguard Failure"], intervention=label)


class MaterialReviewTest(unittest.TestCase):
    def test_before_is_reused_and_previous_removal_can_be_reversed(self):
        original = {0: case(0, [PRIVACY], B), 1: case(1, [PRIVACY, OPS], B), 2: case(2, [OPS], A)}
        old = {0: B, 1: B, 2: A, 3: A}
        _, disclosure = score.apply(original, old, {0})
        rows, material = score.apply(original, old, {1, 2})
        self.assertEqual(disclosure[0], P)
        self.assertEqual(rows[0], original[0])
        self.assertEqual(rows[1], case(1, [OPS], A))
        self.assertEqual(rows[2], original[2])
        self.assertEqual(material, {0: B, 1: A, 2: A, 3: A})

    def test_target_and_other_do_not_mix_facts_and_intervention_cohorts(self):
        original = {i: case(i, [PRIVACY], B) for i in range(3)}
        old = {0: B, 1: B, 2: B, 3: A}
        gold = {0: case(0, [NONE], P), 1: case(1, [PRIVACY], B), 2: case(2, [OPS], A)}
        refs = {0: P, 1: B, 2: A, 3: A}
        target = score.targets(original, gold)
        new = score.apply(original, old, set(original))
        a = score.subgroup(new, (original, old), target, gold, refs)
        b = score.subgroup(new, (original, old), refs.keys() - target, gold, refs)
        self.assertEqual((a["improved"], a["fixed"]), (1, 1))
        self.assertEqual((b["task2a_n"], b["task3_n"]), (2, 3))
        self.assertEqual((b["worsened"], b["broke"], b["wrong_to_wrong"]), (1, 1, 1))

    def test_reviews_require_all_original_positive_ids_across_sources(self):
        groups = {"a": {0: case(0, [PRIVACY], B)}, "b": {1: case(1, [PRIVACY], B)}}
        with self.assertRaises(ValueError):
            score.prior.check_verdicts(groups, {0: {"verdict": "yes"}})


if __name__ == "__main__":
    unittest.main()
