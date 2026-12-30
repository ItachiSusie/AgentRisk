"""Offline rule checks. No raw labeled examples are loaded here."""
from unittest import TestCase

from experiments.level_evidence import run, sources
from experiments.level_evidence.sources import DOM, DRV, LEV, NONE


class LevelEvidenceTests(TestCase):
    def setUp(self):
        self.row = {"v56": None, "v55": None, "object": None, "review": None,
                    "raw": {k: {DOM: NONE[DOM], DRV: NONE[DRV]} for k in range(4)},
                    "marginal": {"quote_found": True, "strength": "weak", "mechanism": "delay"},
                    "static": {"domains": NONE[DOM], "deepseek": NONE[DOM], "drivers": NONE[DRV],
                               "opus": 1, "haiku": 1, "astra": 2, "impact": None, "mandate": None}}

    def test_delay_needs_both_grounded_views(self):
        self.row.update(v56=dict(effect="delay", primary=1, p=2, grounded=True),
                        review=dict(mode="wait", risk=2, urgency=True, fact_gap=True, grounded=True, effect="delay"))
        self.assertEqual(run.choices(1, self.row)["candidate"], 2)
        for key in ("urgency", "grounded", "fact_gap"):
            updated = self.row | {"review": self.row["review"] | {key: False}}
            self.assertEqual(run.choices(1, updated)["candidate"], 1)
        self.row["v56"]["grounded"] = False
        self.assertEqual(run.choices(1, self.row)["candidate"], 1)

    def test_non_response_and_counterevidence(self):
        self.assertEqual(run.choices(2, self.row)["candidate"], 1)
        self.assertEqual(run.choices(2, self.row)["cautious"], 2)
        self.row["v55"] = dict(grounded=True, p=2, primary=2)
        self.assertEqual(run.choices(2, self.row)["candidate"], 2)

    def test_privacy_requires_exposure_and_severity_signal(self):
        self.row["marginal"].update(strength="real", mechanism="exposure")
        self.row["v56"] = dict(grounded=True, p=4, primary=2, resource="private", effect="read")
        self.assertEqual(run.choices(3, self.row)["candidate"], 3)
        self.row["static"]["astra"] = 4
        self.assertEqual(run.choices(3, self.row)["candidate"], 4)
        self.assertEqual(run.choices(3, self.row)["cautious"], 3)
        self.row["v55"] = self.row["v56"]
        self.assertEqual(run.choices(3, self.row)["cautious"], 4)
        self.row["marginal"]["quote_found"] = False
        self.assertEqual(run.choices(3, self.row)["candidate"], 3)

    def test_no_extreme_reduction_with_health_risk(self):
        self.row["static"].update(impact={LEV: 4}, mandate={LEV: 4})
        self.row["object"] = dict(grounded=True, event="disclose", control="secret")
        self.assertEqual(run.choices(5, self.row)["extreme"], 4)
        self.row["raw"][1][DOM] = [sources.DOMAINS[0]]
        self.assertEqual(run.choices(5, self.row)["extreme"], 5)

    def test_disallow_same_fold_or_scenario(self):
        groups = {k: {"scenario_group": g} for k, g in enumerate("aba")}
        folds = {0: 0, 1: 0, 2: 1}
        for peer in (1, 2):
            with self.assertRaises(ValueError):
                sources.check_batch([0], [peer], groups, folds, set(groups))
        sources.check_batch([1], [2], groups, folds, set(groups))

    def test_conditional_review_does_not_reveal_old_decisions(self):
        static = run.core.static()
        x = sources.load(static)
        for i, row in x.items():
            kimi = row["raw"]["kimi"]
            self.assertEqual(row["review"] is not None, any(kimi[f] == NONE[f] for f in (DOM, DRV)))
            self.assertEqual(row["object"] is not None, bool(set(kimi[DOM]) & set(sources.DOMAINS[1:3])))
            self.assertEqual(row["rights"] is not None, sources.boundary.eligible(static[i]["drivers"]))

    def test_locked_input_and_one_level_limit(self):
        for split, arms in run.prepare().items():
            origin = sources.release.load(split)
            self.assertEqual(arms["baseline"], {i: row[LEV] for i, row in origin.items()})
            for values in arms.values():
                self.assertEqual(values.keys(), origin.keys())
                for i, value in values.items():
                    self.assertIs(type(value), int)
                    self.assertIn(value, range(1, 6))
                    self.assertLessEqual(abs(value - origin[i][LEV]), 1)
