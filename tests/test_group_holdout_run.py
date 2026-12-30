"""Synthetic tests of the calibration and fold boundary. No real labels needed."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.group_holdout import run

D, R = ["Privacy / Confidentiality"], ["Scope / Safeguard Failure"]
X = dict(opus=3, haiku=3, astra=2, direct=1, domains=D, deepseek=D, astra_domains=D,
         drivers=R, legacy=R, astra_drivers=R, gated=D, plain="Proceed",
         retrieved="Request Human Approval")


class HoldoutSelectionTests(unittest.TestCase):
    def test_whole_groups_and_no_overlap(self):
        f = dict(a=0, b=4, c=4, d=2)
        g = dict(a="A", b="B", c="B", d="D")
        self.assertEqual(run.split_groups(f,g,{"B"}), {"tune":["a"], "gate":["d"]})
        with self.assertRaises(ValueError):
            run.split_groups(f, {**g, "c":"A"}, set())

    def test_mixed_consensus_keeps_actual_domain_labels(self):
        x = dict(X, astra_domains=run.NONE[run.DOM])
        variants = run.options(x)
        self.assertEqual(variants[run.DOM]["astra_both"], D)
        self.assertEqual(variants[run.DOM]["astra_clear"], run.NONE[run.DOM])
        # No positive source, even if the other two tasks predict risk.
        y = dict(x, domains=run.NONE[run.DOM], deepseek=run.NONE[run.DOM])
        self.assertEqual(run.options(y)[run.DOM]["astra_both"], run.NONE[run.DOM])

    def test_two_tasks_support_zero_risk(self):
        x = dict(X, haiku=1, astra=1, drivers=run.NONE[run.DRV], legacy=run.NONE[run.DRV])
        for k in run.NONE:
            self.assertEqual(run.options(x)[k]["opus_clear"], run.NONE[k])

    def test_vote_fallback_and_policy_replay(self):
        best = {k:dict(selected="opus") for k in run.NONE}
        predictions = run.predictions(X, best)
        self.assertEqual(predictions["replay"]["intervention"], "Abstain / Block")
        self.assertEqual(predictions["candidate"]["intervention"], X["retrieved"])
        agreed = run.predictions(dict(X,plain="Abstain / Block"), best)
        self.assertEqual(agreed["candidate"], agreed["replay"])

    def test_fit_cannot_use_other_labels(self):
        x, y, folds = {"a":X, "b":X}, {"a":run.NONE,"b":run.NONE}, {"a":0,"b":1}
        selected = run.fit(x, y, folds)
        self.assertEqual(selected, run.fit(x, {**y, "c":{}}, {**folds, "c":4}))
        self.assertEqual(selected[run.DOM]["selected"], "opus")


if __name__ == "__main__":
    unittest.main()
