"""Validate ordinal calibration, isolated folds, and one-step corrections."""
import json
import unittest
from unittest.mock import patch

import numpy as np

from experiments.severity_model import run, model
from common import DOMAINS, DRIVERS


def inputs():
    row = dict(opus=1, haiku=1, astra=2, impact=None, mandate=None, plain="Proceed",
               domains=[DOMAINS[-1]], deepseek=[DOMAINS[-1]], drivers=[DRIVERS[-1]])
    votes = dict(kimi=(1, True, 3), sol=(1, True, 2), nv=(1, True, 2), opus=(1, True, 2))
    return row, votes


class SeverityTests(unittest.TestCase):
    def test_conflicting_same_family_abstains(self):
        row, votes = inputs()
        _, new, _ = model.levels(row, votes | {"nv": (4, True, 3)})
        self.assertEqual(set(new), {"kimi", "openai", "claude"})
        self.assertEqual(model.direction(new["claude"], 2), 0)
        self.assertEqual(model.direction([4, 4], 2), 1)

    def test_missing_low_confidence_or_unsupported_votes_abstain(self):
        row, votes = inputs()
        votes.update(kimi=None, sol=(1, False, 3), nv=(1, True, 1))
        self.assertEqual(model.levels(row, votes)[1], {"claude": [1]})
        with self.assertRaisesRegex(ValueError, "static feature"):
            model.evidence(row | {"intervention": "Proceed"}, votes)
        with self.assertRaisesRegex(ValueError, "Missing policy"):
            model.evidence(row, {"sol": None})

    def test_disagreement_only_moves_one_level(self):
        row, votes = inputs()
        options = model.variants(row, votes, [.05, .04, .02, 0], 4, 1)
        for k in ("gap", "candidate", "simple", "wide", "tree"):
            self.assertEqual(options[k], 3)
        self.assertEqual(options["all"], 1)
        self.assertEqual(options["baseline"], 4)

    def test_grounding_and_confidence_guards(self):
        row, votes = inputs()
        self.assertEqual(model.variants(row, votes, [.3, .2, .1, .01], 2, 2)["strict"], 1)
        self.assertEqual(model.variants(row, votes, [.45, .2, .1, .01], 2, 2)["candidate"], 2)
        votes.update(nv=None, opus=None, kimi=None)
        self.assertEqual(model.variants(row, votes, [.2, .2, .1, .01], 2, 2)["candidate"], 2)

    def test_inconsistent_probabilities_pooled(self):
        sample = tuple(((), (0, 0, False)) for _ in range(4))
        local = {(k, (0, 0, False)): (10 if k == 2 else 0, 10) for k in range(1, 5)}
        result = model.estimate(({}, {}, local), sample)
        self.assertTrue(np.all(result[:-1] >= result[1:]))
        self.assertAlmostEqual(result[0], result[1])
        with self.assertRaisesRegex(ValueError, "Invalid cumulative"):
            model.variants(*inputs(), [.2, .8, .4, .1], 3, 3)

    def test_truth_never_includes_held_samples(self):
        with self.assertRaisesRegex(ValueError, "training labels"):
            model.fit({"x": model.evidence(*inputs())}, {"x": 1, "y": 2})
        with self.assertRaisesRegex(ValueError, "Leaked"):
            run.predict_part({}, {}, ["a"], ["b"], {"a": 1, "b": 2}, {}, {})
        with self.assertRaisesRegex(ValueError, "Leaked"):
            run.predict_part({}, {}, ["a"], ["a"], {"a": 1}, {}, {})

    def test_fixed_fields_and_fold_isolation(self):
        with patch.object(run, "freeze") as captured, patch.object(
                run.collect.remote, "send", side_effect=AssertionError("No requests")):
            trials = run.prepare()
        meta = captured.call_args.args[1]
        self.assertEqual(len(meta["partitions"]), 7)
        groups = run.lock.indexed(run.old.GROUPS)
        folds = json.loads(run.snapshot.FILE.read_text())["folds"]
        for p in meta["partitions"]:
            fit, held = set(p["fit"]), set(p["held"])
            self.assertFalse(fit & held)
            self.assertFalse({groups[i]["scenario_group"] for i in fit} &
                             {groups[i]["scenario_group"] for i in held})
            if p["split"] == "gate":
                self.assertEqual(fit, {i for i, v in folds.items() if v < 2})
            else:
                self.assertEqual(fit, set(folds) - held)
        for s, arms in trials.items():
            self.assertEqual(arms["baseline"], run.core.baseline(s))
            self.assertEqual(set(arms), set(model.ARMS))
            fixed = run.core.fixed(s)
            merged = run.core.assemble(fixed, arms["candidate"])
            self.assertTrue(all(r[k] == fixed[i][k] for i, r in merged.items() for k in run.core.FIXED))
            self.assertTrue(all(abs(level - arms["baseline"][i]) <= 1 for i, level in arms["candidate"].items()))
