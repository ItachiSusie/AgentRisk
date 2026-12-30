"""Regression tests for supported additions, action constraints and paired analysis."""
from itertools import product
import unittest

import numpy as np

from experiments.evidence_pairs import audit, consistent, protect, selected, supplement
from experiments.evidence_pairs.score import LEV, DOM, DRV, INT, NONE, P, B, RARE
from experiments.intervention_lab.pairs import F, G, R, S
from common import DOMAINS, DRIVERS


class SupplementTests(unittest.TestCase):
    def test_extension_never_erases_material_label(self):
        for field, labels in [(DOM, DOMAINS), (DRV, DRIVERS)]:
            a, b = labels[:2]
            self.assertEqual(supplement.extra(field, [a], NONE[field]), [a])
            self.assertEqual(supplement.extra(field, [a], [b]), [a])
            self.assertEqual(supplement.extra(field, [a], [b, a]), [b, a])
            self.assertEqual(supplement.extra(field, NONE[field], [b]), [b])

    def test_repeat_is_order_insensitive(self):
        a, b = DRIVERS[:2]
        offers = protect.drivers([a], [a, b], [a], [b, a])
        self.assertEqual(set(offers["repeated"]), {a, b})
        self.assertEqual(protect.drivers([a], [a, b], [a], [b])["repeated"], [a])

    def test_action_table(self):
        for orig, vote in product((P, S, R, B), repeat=2):
            result = supplement.intermediate(orig, vote)
            if orig == B:
                self.assertEqual(result, B)
            elif vote in RARE:
                self.assertEqual(result, vote)
            else:
                self.assertEqual(result, orig)
            self.assertFalse(result == P and orig != P)

    def test_unique_families_only(self):
        views = [("a", [F], [G]), ("a", [F], [G]), ("b", [F], [G])]
        self.assertEqual(consistent.support([F], views), {(G,): 2})
        self.assertEqual(consistent.support([F], views[:2]), {(G,): 1})

    def test_conditional_fill(self):
        item = {LEV: 1, DOM: [F], DRV: NONE[DRV]}
        evidence = [("a", [F], [G])]
        self.assertEqual(consistent.choose(item, item, evidence, "candidate"), NONE[DRV])
        self.assertEqual(consistent.choose(item, item, evidence, "any"), [G])
        self.assertEqual(consistent.choose({**item, LEV: 2}, item, evidence, "candidate"), [G])
        self.assertEqual(consistent.choose(item, item, [("a", [DOMAINS[0]], [G])], "any"), NONE[DRV])
        self.assertEqual(consistent.choose(item, item, evidence + [("b", [F], [DRIVERS[0]])], "any"), NONE[DRV])

    def test_no_fill_without_domain_or_on_existing_label(self):
        evidence = [("a", [F], [G])]
        for item in ({LEV: 3, DOM: NONE[DOM], DRV: NONE[DRV]}, {LEV: 3, DOM: [F], DRV: [DRIVERS[0]]}):
            self.assertEqual(consistent.choose(item, item, evidence, "any"), item[DRV])

    def test_resampling_respects_groups(self):
        ref = np.array([[1, 0], [1, 0], [0, 1]], dtype=float)
        original, conditioned, _, _ = audit.design(["x", "x", "y"], ref)
        self.assertTrue((original[:, 0] == original[:, 1]).all())
        self.assertTrue(((original @ ref) == 0).any())
        self.assertTrue(((conditioned @ ref) > 0).all())

    def test_exact_swap(self):
        left = np.array([[2., 2.], [2., 2.]])
        right = np.array([[0., 1.], [0., 1.]])
        self.assertEqual(audit.swap_test(left, right, np.array([0, 1]), 2)["p"], 0.5)
        self.assertEqual(audit.swap_test(left, right, np.array([0, 0]), 1)["p"], 1.0)

    def test_end_to_end_without_new_model_requests(self):
        import json
        for split in audit.SPLITS:
            saved = json.loads((consistent.OUT / split / "predictions.json").read_text())
            for branch in ("any", "candidate"):
                self.assertEqual(selected.reconstruct(split, branch), saved[branch])
