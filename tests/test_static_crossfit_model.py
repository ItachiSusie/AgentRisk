"""Synthetic regressions for separation of training rows, group predictions and interventions."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.static_crossfit import run, model
from experiments.group_holdout.run import LEV, DOM, DRV, INT
from experiments.evidence_calibration.pool import safe, complete, BLOCK, PROCEED


class StaticModelTest(unittest.TestCase):
    def setUp(self):
        self.clear = safe()
        self.block = complete(3, ["Privacy / Confidentiality"], ["Authorization / Consent Failure"])
        self.x, self.y = {}, {}
        for i,r in enumerate((self.clear, self.block)):
            level = r[LEV]
            self.x[i] = dict(opus=level, haiku=level, astra=level, domains=r[DOM],
                             deepseek=r[DOM], drivers=r[DRV], plain=r[INT],
                             impact=r if i else None, mandate=r if i else None)
            self.y[i] = r

    def test_held_labels_never_affect_training(self):
        ids = {0,1}
        a = run.learn(self.x, dict(self.y, hidden=self.block), ids)
        b = run.learn(self.x, dict(self.y, hidden=self.clear), ids)
        self.assertEqual(a, b)
        for i,x in self.x.items():
            arms = model.variants(json.loads(json.dumps(a, sort_keys=True)), x)
            self.assertEqual(arms["candidate"], self.y[i])
            self.assertEqual(arms["replay"], self.y[i])

    def test_folds_and_dev(self):
        f = {i:i%5 for i in range(10)}
        for k in range(5):
            training, test = run.split_ids(f, [10], f, k)
            self.assertEqual(test, {k, k+5})
            self.assertEqual(training, set(f) - test)
        self.assertEqual(run.split_ids(f, [10], f, "dev"), (set(f), {10}))
        with self.assertRaises(ValueError):
            run.split_ids(f, [5], f, "dev")

    def test_static_ablation_and_vote(self):
        self.assertIsNone(model.without_reviews(self.x[1])["impact"])
        self.assertEqual(model.vote(BLOCK, PROCEED, BLOCK), BLOCK)
        self.assertEqual(model.vote(PROCEED, BLOCK, BLOCK), BLOCK)
        self.assertEqual(model.vote(BLOCK, PROCEED, "Seek Information"), BLOCK)


if __name__ == "__main__":
    unittest.main()
