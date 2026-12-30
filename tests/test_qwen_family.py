"""Isolation, decoding and frozen reference checks for the Qwen feature experiment."""
import json
import unittest

import numpy as np

from experiments.qwen_family import run, experts
from experiments.frozen_actions import lock


class QwenFamilyTests(unittest.TestCase):
    def test_group_isolation_and_coverage(self):
        cohorts = {s: sorted(lock.frozen(s)) for s in lock.SPLITS}
        groups = lock.indexed(run.GROUP_FILE)
        plan = list(run.partitions(cohorts, groups))
        self.assertEqual([len(fit) for _, fit, _ in plan[:2]], [181, 434])
        for split, expected in cohorts.items():
            self.assertEqual(sorted(i for s, _, held in plan if s == split for i in held), expected)
        _, fit, held = plan[0]
        groups[fit[0]]["scenario_group"] = groups[held[0]]["scenario_group"]
        with self.assertRaisesRegex(ValueError, "Scenario leakage"):
            list(run.partitions(cohorts, groups))

    def test_unrelated_query_cannot_affect_projection(self):
        x = np.random.default_rng(7).normal(size=(7, 10))
        before = run.coordinates(x @ x.T, [0, 1, 2, 3], [4, 5])
        x[-1] = 100.
        after = run.coordinates(x @ x.T, [0, 1, 2, 3], [4, 5])
        for a, b in zip(before, after):
            np.testing.assert_allclose(a, b)

    def test_legal_set_mass(self):
        probs = run.distribution(np.array([.8]), np.array([.25]), np.array([[.3, .5, .7]]))
        self.assertEqual(probs.shape, (1, 7))
        self.assertAlmostEqual(probs[0, 0], .2)
        self.assertAlmostEqual(probs[0, 1:4].sum(), .6)
        self.assertAlmostEqual(probs[0, 4:].sum(), .2)
        self.assertEqual(probs.argmax(), 3)

    def test_guard_requires_overlap_and_margin(self):
        scores = {("a",): .3, ("a", "b"): .54, ("c",): .5}
        picks = run.choose(scores, ["a"], ["b", "a"])
        self.assertEqual(picks["guarded"], ["a", "b"])
        self.assertEqual(picks["consensus"], ["b", "a"])
        self.assertEqual(run.choose(scores, ["c"], ["a", "b"])["arbiter"], ["c"])
        scores[("c",)] = .1
        self.assertEqual(run.choose(scores, ["c"], ["a"])["guarded"], ["c"])

    def test_nearest_requires_distinct_eligible_scenarios(self):
        votes = experts.nearest(range(6), ["a", "b", "a", "c", "b", "d"], [1, -1, 1, 0, 1, 0])
        self.assertEqual(votes, [1, 0, 1])

    def test_sparse_votes_cannot_switch_pair_or_swap(self):
        labels = [frozenset("b")] * 3
        picks = experts.choose(["a"], ["b"], "none", np.eye(3), np.ones(3), labels, [1, 2, 3])
        self.assertEqual(picks, {"neighbors": ["b"], "pair": ["a"], "swap": ["a"]})

    def test_saved_arms_keep_pins(self):
        for module in (run, experts):
            self.check_arms(module)

    def check_arms(self, module):
        for split in lock.SPLITS:
            saved = json.loads((module.OUT / split / "predictions.json").read_text())
            self.assertEqual(set(saved), {"current", "any", *module.ARMS})
            pins = lock.frozen(split)
            for rows in saved.values():
                self.assertEqual(rows.keys(), pins.keys())
                for i, pin in pins.items():
                    self.assertEqual({k: rows[i][k] for k in pin}, pin)
