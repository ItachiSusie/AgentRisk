"""The learned classifiers cannot read upstream retrieval predictions or held-out labels."""
import importlib.util
import unittest

import numpy as np

from experiments.family_crossfit import run as r


class FamilyFeaturesTests(unittest.TestCase):
    def setUp(self):
        self.votes = {key: {} for key in (*r.NEW, "opus", "deepseek")}
        for source in self.votes:
            for i in range(13):
                self.votes[source][i] = {f: list(s.answers[i % 3]) for f, s in r.SPACE.items()}
        self.fit = list(range(12))
        self.labels = {i: self.votes["opus"][i] for i in self.fit}

    def test_allowed_sources_and_partitions(self):
        fixed, plan, _ = r.static_votes()
        self.assertEqual(set(fixed), {"opus", "deepseek"})
        self.assertEqual([len(fit) for _, fit, _ in plan[:2]], [181, 434])
        self.assertEqual([len(held) for _, _, held in plan[:2]], [253, 143])
        self.assertEqual(len({i for _, _, held in plan[2:] for i in held}), 434)
        for f in r.SPACE:
            self.assertEqual(r.sources(f, "blind"), r.NEW)
            for mode in r.MODELS:
                self.assertLessEqual(set(r.sources(f, mode)), set(self.votes))

    def test_no_held_labels(self):
        labels = {**self.labels, 12: self.votes["opus"][12]}
        with self.assertRaisesRegex(ValueError, "Unexpected training IDs"):
            r.predict(self.votes, self.fit, [12], labels, "coupled", r.DOM)
        with self.assertRaisesRegex(ValueError, "Unexpected training IDs"):
            r.predict(self.votes, self.fit, [0], self.labels, "coupled", r.DOM)

    def test_opposite_only_in_coupled(self):
        separate = r.matrix(self.votes, [0], r.DOM, "separate")
        coupled = r.matrix(self.votes, [0], r.DOM, "coupled")
        self.votes["kimi"][0][r.DRV] = list(r.SPACE[r.DRV].answers[1])
        self.votes["previous"] = {0: None}
        for a, b in zip(separate, r.matrix(self.votes, [0], r.DOM, "separate")):
            np.testing.assert_array_equal(a, b)
        self.assertFalse(np.array_equal(coupled[0], r.matrix(self.votes, [0], r.DOM, "coupled")[0]))

    def test_set_order_invariant_and_expected_reward(self):
        for space in r.SPACE.values():
            a, b = space.answers[-1]
            self.assertEqual(space.encode([[b, a]])[0], len(space.answers) - 1)
            self.assertEqual(space.payoff[-1, space.index[frozenset([a])]], .5)
            np.testing.assert_array_equal(np.diag(space.payoff), 1.)

    def test_guard_requires_three_and_margin(self):
        space = r.SPACE[r.DRV]
        utility = np.zeros(len(space.answers))
        old, proposal = list(space.answers[1]), list(space.answers[0])
        utility[0] = .34
        self.assertEqual(r.guard(self.votes, 0, r.DRV, old, utility), old)
        utility[0] = .36
        self.assertEqual(r.guard(self.votes, 0, r.DRV, old, utility), proposal)
        for name in r.NEW[:2]:
            self.votes[name][0][r.DRV] = old
        self.assertEqual(r.guard(self.votes, 0, r.DRV, old, utility), old)

    def test_saved_independent_outputs_and_pins(self):
        frozen = r.json.loads((r.OUT / "independent.json").read_text())
        for split in r.lock.SPLITS:
            self.assertEqual(set(frozen[split]), set(r.MODELS))
            saved = r.json.loads((r.OUT / split / "predictions.json").read_text())
            self.assertEqual(set(saved), {*r.MODELS, "guard", "previous", "any"})
            for mode in r.MODELS:
                self.assertEqual(r.compare.join(split, frozen[split][mode]), saved[mode])
            self.assertEqual(r.compare.join(split, r.previous(split)), saved["previous"])

    @unittest.skipUnless(importlib.util.find_spec("scipy"), "SciPy is only required to fit the classifier")
    def test_synthetic_classifier(self):
        for field in r.SPACE:
            row = r.predict(self.votes, self.fit, [12], self.labels, "coupled", field)[0]
            self.assertEqual(np.argmax(row), 0)
            self.assertTrue(np.all((row >= 0) & (row <= 1)))
