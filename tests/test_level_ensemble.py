"""Partition, feature isolation, and ordinal calibration checks."""
import json
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from experiments.level_ensemble import run, model
from experiments.combined_release.run import DOM, DRV
from common import DOMAINS, DRIVERS


def point(level):
    return np.eye(5)[level - 1]


def fixture():
    no_d, no_r = [DOMAINS[-1]], [DRIVERS[-1]]
    x = dict(opus=1, astra=1, haiku=1, domains=no_d, deepseek=no_d,
             drivers=no_r, plain="Proceed", impact=None, mandate=None)
    other = {name: {DOM: no_d, DRV: no_r} for name in model.OTHERS}
    return x, other


class LevelEnsembleTests(TestCase):
    def test_exact_fit_and_evaluation_folds(self):
        folds = {str(k): k for k in range(5)}
        groups = {i: {"scenario_group": i} for i in [*folds, "held"]}
        plan = list(run.partitions(folds, ["held"], groups))
        self.assertEqual(plan[0], ("gate", ["0", "1"], ["2", "3", "4"]))
        for f in range(5):
            split, fit, held = plan[f + 1]
            self.assertEqual((split, held), ("train", [str(f)]))
            self.assertEqual(set(fit), set(folds) - set(held))
        self.assertEqual(plan[-1], ("dev", sorted(folds), ["held"]))

    def test_group_overlap_rejected(self):
        folds = {str(k): k for k in range(5)}
        groups = {i: {"scenario_group": i} for i in folds}
        for key in ("4", "dev"):
            with self.assertRaisesRegex(ValueError, "Group overlap"):
                list(run.partitions(folds, ["dev"], groups | {"dev": {"scenario_group": "dev"}, key: groups["1"]}))

    def test_training_rejects_held_labels_and_target_overlap(self):
        for fit, held, y in ((["a"], ["b"], {"a": 1, "b": 4}), (["a"], ["a"], {"a": 1})):
            with self.assertRaisesRegex(ValueError, "Wrong fit labels"):
                run.predict_part({}, {}, fit, held, {"b": 2}, y)

    def test_static_schema_excludes_fitted_outputs_ids_and_gold(self):
        x, votes = fixture()
        for key in ("example_id", "risk_severity", "risk_domains", "risk_drivers", "intervention", "fold"):
            with self.assertRaisesRegex(ValueError, "Unexpected static input"):
                model.vector(x | {key: "injected"}, votes, "family")
        self.assertEqual(model.vector(x, {}, "facts"), model.vector(x, votes, "facts"))
        with self.assertRaisesRegex(ValueError, "Missing blind vote"):
            model.vector(x, {}, "family")

    def test_majority_median_and_confidence(self):
        self.assertEqual(model.choose([.49, 0, 0, 0, .51], 2, .5), 5)
        self.assertEqual(model.choose([.49, 0, 0, 0, .51], 2, .6), 2)
        self.assertEqual(model.choose([.5, 0, 0, .5, 0], 4, .5), 1)
        with self.assertRaises(ValueError):
            model.choose([0, .1, 0, 0, 0], 2, .5)

    def test_tree_restores_missing_classes(self):
        X = [[0], [1], [2], [3]]
        y = [1, 1, 4, 4]
        p = model.posterior(X, y, [[0], [3]], leaf=1, trees=12)
        self.assertEqual(p.shape, (2, 5))
        self.assertTrue(np.all(p[:, [1, 2, 4]] == 0))
        self.assertTrue(np.allclose(p.sum(axis=1), 1))
        self.assertTrue(np.array_equal(p, model.posterior(X, y, [[0], [3]], leaf=1, trees=12)))

    def test_low_requires_joint_absence_in_multiple_families(self):
        x, other = fixture()
        p = {k: point(2) for k in model.VIEWS}
        out = model.variants(x, other, p, 2)
        self.assertEqual((out["low"], out["candidate"], out["baseline"]), (1, 1, 2))
        for key in model.OTHERS[:2]:
            other[key] = {DOM: [DOMAINS[0]], DRV: [DRIVERS[-1]]}
        self.assertEqual(model.variants(x, other, p, 2)["candidate"], 2)

    def test_boundary_requires_probability_and_independent_action(self):
        x, other = fixture()
        x.update(astra=4, plain="Abstain / Block")
        p = {k: [.0, .0, .6, .4, .0] for k in model.VIEWS}
        out = model.variants(x, other, p, 3)
        self.assertEqual((out["candidate"], out["strict"]), (4, 3))
        self.assertEqual(model.variants(x | {"plain": "Proceed"}, other, p, 3)["candidate"], 3)
        self.assertEqual(model.variants(x, other, {k: point(3) for k in p}, 3)["candidate"], 3)
        self.assertEqual(model.variants(x, other, p, 5)["candidate"], 5)

    def test_real_splits_without_label_access(self):
        snapshot = json.loads(run.snapshot.FILE.read_text())
        folds, ids = snapshot["folds"], snapshot["features"].keys()
        groups = run.lock.indexed(run.GROUPS)
        dev = ids - folds.keys()
        plan = list(run.partitions(folds, dev, groups))
        self.assertEqual((len(plan[0][1]), len(plan[0][2])), (181, 253))
        self.assertEqual((len(plan[-1][1]), len(plan[-1][2])), (434, 143))
        with patch.object(run.family, "send", side_effect=AssertionError("No network")):
            direct, _ = run.blind(ids)
        self.assertEqual(direct.keys(), ids)
        for sources in direct.values():
            self.assertEqual(set(sources), set(model.OTHERS))
            self.assertTrue(all(v.keys() == {DOM, DRV} for v in sources.values()))
