"""Test inference contracts and the sealed comparisons without reading model caches."""
from pathlib import Path
import json
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.domain_refine import model, pairs, run

H, P, S, F = model.DOMAINS[:4]
NONE = model.SAFE


def load(p):
    return json.loads(p.read_text())


class DomainRefineTests(unittest.TestCase):
    def setUp(self):
        self.v = [[P], [P], [P, F], [P, F], [P], [P, F], [P]]
        self.old = frozenset([P])
        self.new = frozenset([P, F])
        self.nn = np.zeros(model.N)

    def test_hidden_dynamic_columns(self):
        x = dict(domain_z=[P], ds_z=[P], expert_domain=None, static_views=False,
                 domains=[F], deepseek=[F], gated=[S], impact={run.DOM: [F]}, mandate={run.DOM: [S]})
        self.assertEqual(run.static_row(x, [P], [P]), [[P], [P], [], [], [], [P], [P]])

    def test_absent_is_different_from_a_negative_answer(self):
        a = model.design(self.v, self.nn, "candidate")
        self.v[2] = []
        b = model.design(self.v, self.nn, "candidate")
        self.assertNotEqual(a[0].tolist(), b[0].tolist())

    def test_neighbor_excludes_same_scenario(self):
        kernel = np.eye(4)
        kernel[0, 1] = .99
        labels = {0: [S], 1: [F], 2: [H]}
        result = model.neighbors(kernel, ["x", "x", "y", "z"], labels, [0, 1, 2], [0])
        np.testing.assert_array_equal(result[0], model.indicators([H]))

    def test_training_excludes_query(self):
        with self.assertRaises((ValueError, AssertionError, RuntimeError)):
            run.train_split(None, {}, [], {"a": "x"}, {}, ["a"], ["a"], {"a": [P]})

    def test_exact_utility(self):
        logits = np.full(model.N, -40.)
        logits[[1, 3]] = 40.
        each = model.expected(logits)
        self.assertAlmostEqual(each[model.SETS.index(self.old)], .5)
        self.assertAlmostEqual(each[model.SETS.index(self.new)], 1.)

    def test_family_count_excludes_repeat_prompts(self):
        self.v[5] = [P]
        self.assertEqual(model.families(self.v, F), {"astra"})
        self.assertFalse(model.permitted(self.old, self.new, 2, self.v, self.nn))
        self.assertEqual(model.legacy(self.old, 3, self.v, True), self.old)

    def test_near_tie_rejected(self):
        values = np.zeros(len(model.SETS))
        values[model.SETS.index(self.new)] = .119
        self.assertEqual(model.guard(self.old, values, 3, self.v, self.nn), self.old)
        values[model.SETS.index(self.new)] = .121
        self.assertEqual(model.guard(self.old, values, 3, self.v, self.nn), self.new)

    def test_block_unsafe_level_flip(self):
        self.assertFalse(pairs.compatible(self.old, frozenset([NONE]), 3))
        self.assertFalse(pairs.compatible(frozenset([NONE]), self.old, 1))
        self.assertEqual(model.legacy(frozenset([NONE]), 1, self.v, False), {NONE})

    def test_candidate_sets_legal(self):
        self.v[2] = [NONE]
        for v in pairs.alternatives(self.v):
            self.assertIn(v, model.SETS)

    def test_paired_examples_are_symmetric_and_normalized(self):
        examples = list(pairs.training_pairs(self.v, self.nn, self.new, True))
        self.assertAlmostEqual(sum(z for _, _, z in examples), 1.)
        for (a, y, z), (b, y2, z2) in zip(examples[::2], examples[1::2]):
            np.testing.assert_array_equal(a, -b)
            self.assertEqual(y + y2, 1)
            self.assertEqual(z, z2)
        self.assertFalse(list(pairs.training_pairs([[P]] * 7, self.nn, self.old, True)))

    def test_secondary_requires_current_primary(self):
        self.assertEqual(pairs.secondary(self.old, self.v), self.new)
        self.v[2] = self.v[3] = [F, P]
        self.assertEqual(pairs.secondary(self.old, self.v), self.old)

    def test_pair_requires_exact_confirmation_for_replacement(self):
        self.v[1] = [F]
        self.assertEqual(pairs.accept(self.old, frozenset([F]), self.v, 3, 8), self.old)
        self.v[2] = [F]
        self.assertEqual(pairs.accept(self.old, frozenset([F]), self.v, 3, 8), {F})

    def test_scenario_draws_move_together(self):
        groups = {i: {"scenario_group": g} for i, g in enumerate(["x", "x", "y"])}
        matrix = run.weights(list(groups), groups)
        np.testing.assert_array_equal(matrix[:, 0], matrix[:, 1])
        np.testing.assert_allclose(matrix.sum(axis=1), 1.)

    def test_anchors_and_seal(self):
        for folder in (pairs.OUT, run.OUT):
            for name, h in load(folder / "sealed.json").items():
                self.assertEqual(run.digest(folder / name), h)
            for split in run.SPLITS:
                raw = load(ROOT / "results/analysis/cross-task" / run.ANCHOR / split / "predictions.json")
                pred = load(folder / (split + "-predictions.json"))
                self.assertEqual(pred.keys(), raw["any"].keys())
                for i, row in pred.items():
                    for name in ("any", "prior"):
                        self.assertEqual(row[name], raw[name][i][run.DOM])
                    for labels in row.values():
                        self.assertIn(frozenset(labels), model.SETS)
