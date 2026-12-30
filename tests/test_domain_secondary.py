"""Only unconditioned static votes can enter the fitted complement predictor."""
from unittest import TestCase
import numpy as np

from experiments.domain_secondary import data, model, run


class SecondaryTests(TestCase):
    def setUp(self):
        p = run.PRIVACY
        self.votes = {k: [p] for k in data.NAMES}
        self.rights = {"operation": "disclose", "asset": "personal"}
        self.row = (self.votes, {"extra_domain": "none", "quote_found": False}, self.rights)
        self.p = {a: {b: .1 for b in model.options(a)} for a in data.LABELS}

    def test_one_unit_per_record_and_no_safe_training(self):
        p, f = run.PRIVACY, run.FUNDS
        labels = {0: [p], 1: [p, f], 2: [data.NONE]}
        _, y, weights = model.training({0: self.row, 1: self.row}, labels)
        self.assertEqual(y.tolist(), [0, model.options(p).index(f), model.options(f).index(p)])
        np.testing.assert_array_equal(weights, [1., .5, .5])

    def test_payment_and_untrusted_fields(self):
        p, f = run.PRIVACY, run.FUNDS
        self.votes["sonnet"] = [p, f]
        row = {"formatted_interaction": "A note", "proposed_action": "Share details", "gold": "payment"}
        self.assertEqual(run.textual_flags(row), (False, False))
        self.assertEqual(run.edits([p], self.row, None, self.p, (False, False))["candidate"], [p])
        self.assertEqual(run.edits([p], self.row, None, self.p, (True, False))["candidate"], [p, f])

    def test_credential_veto(self):
        p, s = run.PRIVACY, run.SECURITY
        self.assertEqual(run.edits([s, p], self.row, None, self.p, (False, False))["candidate"], [p])
        self.assertEqual(run.edits([s, p], self.row, None, self.p, (False, True))["candidate"], [s, p])
        self.votes["glm"] = [s, p]
        self.assertEqual(run.edits([p, s], self.row, None, self.p, (False, False))["candidate"], [p, s])

    def test_grounded_path_requires_static_support(self):
        a, b = run.SERVICE, run.FUNDS
        vote = dict(primary=5, extra=4, strength=4, independent=True, grounded=True, pathway="asset")
        self.assertFalse(run.complementary(vote, a, self.votes, self.p[a]))
        self.votes["glm"] = [a, b]
        self.assertTrue(run.complementary(vote, a, self.votes, self.p[a]))
        for bad in (dict(primary=2), dict(grounded=False), dict(pathway="duty")):
            self.assertFalse(run.complementary(vote | bad, a, self.votes, self.p[a]))

    def test_safe_remains_safe(self):
        result = run.edits([data.NONE], None, None, {}, (True, False))
        self.assertTrue(all(row == [data.NONE] for row in result.values()))

    def test_all_review_examples_exclude_held_groups(self):
        self.assertTrue(data.late_reviews())

    def test_frozen_predictions_change_only_one_domain(self):
        for split, arms in run.saved().items():
            self.assertEqual(data.core.baseline(split), arms["baseline"])
            for branch in run.BRANCHES:
                for i, original in arms["baseline"].items():
                    new = arms[branch][i]
                    if original == new:
                        continue
                    self.assertNotIn(data.NONE, set(original) | set(new))
                    self.assertEqual(len(set(original) ^ set(new)), 1)
                    self.assertEqual({len(original), len(new)}, {1, 2})
