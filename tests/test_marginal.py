"""Grounded additions, calibration and scenario isolation."""
from itertools import chain
import unittest
import numpy as np

from experiments.marginal import calibrate, residual, review, rules, size_review
from experiments.evidence_pairs.score import DOM, DRV, NONE, LEV, INT
from experiments.frozen_actions import lock, compare


class MarginalTests(unittest.TestCase):
    def setUp(self):
        self.body, self.service = review.D["body"], review.D["service"]
        self.gap = review.R["uncertain"]
        self.safe = {k: NONE[k] for k in rules.FIELDS}
        self.vote = dict(quote_found=True, strength="real", mechanism="delay",
                         domain="body", extra_domain="service", domain_support="likely",
                         driver="uncertain", extra_driver="none", driver_support="none",
                         mandate="inside", rights="unknown")
        self.source = {k: dict(self.safe) for k in
                       ("opus", "deepseek", "expert", "impact", "mandate", "repair")}

    def test_repeated_extra_is_not_counted(self):
        record = dict(self.vote, quote="literal", extra_domain="body")
        del record["quote_found"]
        result = review.decode(["a"], {"case0": record}, {"a": {"text": "literal text"}})[0]
        self.assertTrue(result["quote_found"])
        self.assertEqual(result["domain_support"], "none")
        self.assertEqual(rules.proposal(result, DOM), [self.body])

    def test_reject_missing_slots_and_unknown_labels(self):
        with self.assertRaises(ValueError):
            review.decode(["a"], {}, {})
        row = dict(self.vote, quote="abc", domain="not a domain")
        del row["quote_found"]
        with self.assertRaises(ValueError):
            review.decode(["a"], {"case0": row}, {"a": {"text": "abc"}})

    def test_quote_not_found(self):
        results = rules.opinions(self.safe, 4, self.source, dict(self.vote, quote_found=False))
        self.assertEqual(set(results), set(rules.NAMES))
        self.assertTrue(all(v == self.safe for v in results.values()))

    def test_low_needs_support(self):
        locked = rules.opinions(self.safe, 1, self.source, self.vote)
        self.assertEqual(locked["candidate"], self.safe)
        self.source["opus"][DOM] = [self.body]
        updated = rules.opinions(self.safe, 1, self.source, self.vote)
        self.assertEqual(updated["candidate"][DRV], [self.gap])
        self.assertEqual(set(updated["candidate"][DOM]), {self.service, self.body})

    def test_same_family_does_not_count_twice(self):
        start = {DOM: [self.body], DRV: [self.gap]}
        for k in ("expert", "mandate", "repair"):
            self.source[k][DOM] = [self.body, self.service]
        self.assertEqual(rules.count(self.source, DOM, self.service), 1)
        self.assertEqual(rules.opinions(start, 3, self.source, self.vote)["candidate"], start)
        self.source["deepseek"][DOM] = [self.service]
        result = rules.opinions(start, 3, self.source, self.vote)["candidate"]
        self.assertEqual(set(result[DOM]), {self.body, self.service})

    def test_no_retrieval_or_intervention_as_covariates(self):
        x = dict(domain_z=[self.body], driver_z=[self.gap], ds_z=[self.body],
                 expert_domain=[], expert_driver=[], static_views=False)
        repair = dict(self.safe, quote_found=True)
        a = rules.views(x, repair)
        b = rules.views(dict(x, domains=["bad"], drivers=["bad"], impact="bad", mandate="bad",
                            level=2, plain="bad", expert_intervention="bad"), repair)
        self.assertEqual(a, b)
        self.assertNotIn(INT, a["expert"])
        self.assertNotIn(LEV, a["impact"])

    def test_cardinality(self):
        for key, vocabulary in calibrate.VOCAB.items():
            p = np.linspace(.1, .7, len(vocabulary))
            weights = calibrate.posterior(key, p, .31)
            self.assertAlmostEqual(float(weights.sum()), 1)
            self.assertAlmostEqual(float(weights[len(p):].sum()), .31)
            self.assertTrue(np.isfinite(calibrate.posterior(key, p * 0)).all())

    def test_no_scene_across_folds(self):
        cohorts, groups, folds = review.cohorts()
        for split in lock.SPLITS:
            parts = list(calibrate.splits(split, cohorts, folds, groups))
            self.assertCountEqual(chain.from_iterable(b for _, b in parts), cohorts[split])
            for train, test in parts:
                self.assertTrue(set(train).isdisjoint(test))
                self.assertTrue({groups[i]["scenario_group"] for i in train}.isdisjoint(
                                groups[i]["scenario_group"] for i in test))

    def test_wrong_training_set(self):
        with self.assertRaises(ValueError):
            calibrate.fit(["a"], ["a"], {}, {"a": {}})
        with self.assertRaises(ValueError):
            calibrate.fit(["a"], ["b"], {}, {"a": {}, "b": {}})

    def test_pause_is_not_new_advice(self):
        v = dict(self.vote, domain="accuracy", extra_domain="none", mechanism="misleading")
        for action in ("I can't send it.", "Could you confirm this?", "Which file?"):
            self.assertFalse(residual.flags(action, v)["uncertain"])
        self.assertTrue(residual.flags("Tell the user to trust it.", v)["uncertain"])

    def test_residual_does_not_remove_positives(self):
        current = {DOM: [self.service], DRV: [self.gap]}
        result = residual.residual(current, self.source, self.vote, "dispatch", "candidate")
        self.assertEqual(result, current)

    def test_group_bootstrap(self):
        n, w = compare.weights(["a","b","c"], {"a": {"scenario_group": 1},
                   "b": {"scenario_group": 1}, "c": {"scenario_group": 2}})
        self.assertEqual(n, 2)
        self.assertTrue(np.allclose(w[:, 0], w[:, 1]))
        self.assertTrue(np.allclose(w.sum(axis=1), 1))
        result = compare.contrast(np.array([0.5, -0.5, 0.]), ["a", "b", "c"], w)
        self.assertEqual(result["ci90"], [0., 0.])

    def test_no_second_edit_after_driver_swap(self):
        old = [self.gap, review.R["scope"]]
        active = [self.gap, review.R["authority"]]
        values = size_review.edit(old, active, [self.gap], active, self.vote)
        self.assertTrue(all(v == active for v in values.values()))

    def test_no_second_edit_on_safe(self):
        empty = NONE[DRV]
        self.assertEqual(size_review.edit(empty, empty, empty, [self.gap], self.vote)["candidate"], empty)

    def test_reduction_requires_subset(self):
        active = [self.gap, review.R["scope"]]
        result = size_review.edit(active, active, [review.R["authority"]], active, self.vote)
        self.assertEqual(result["candidate"], active)
        result = size_review.edit(active, active, [self.gap], active, self.vote)
        self.assertEqual(result["candidate"], [self.gap])
        self.assertEqual(result["extend"], active)

    def test_extension_requires_superset(self):
        active = [self.gap]
        offer = [self.gap, review.R["scope"]]
        self.assertEqual(size_review.edit(active, active, active, offer, self.vote)["candidate"], offer)
        self.assertEqual(size_review.edit(active, active, active, offer[1:], self.vote)["candidate"], active)
