"""Synthetic tests for driver-boundary. The experiment has optional scientific dependencies."""

import importlib.util
import unittest

AVAILABLE = all(importlib.util.find_spec(x) is not None for x in ("numpy", "scipy", "sklearn"))
if AVAILABLE:
    import numpy as np
    from experiments.driver_boundary import confidence, models, shared
    from experiments.driver_boundary.run import select
    from common import validate_prediction


@unittest.skipUnless(AVAILABLE, "requires NumPy and scikit-learn")
class DriverBoundaryTests(unittest.TestCase):
    def test_consensus_is_required_for_scope_switch(self):
        self.assertEqual(shared.proposed_pair(models.LIMIT, [0.9, 0.51, 0.49], 2), models.LIMIT)
        self.assertEqual(shared.proposed_pair(models.LIMIT, [0.9, 0.8, 0.49], 2), models.AUTHORITY)
        self.assertEqual(shared.proposed_pair(models.NONE, [0.9, 0.8, 0.49], 2), models.NONE)

    def test_low_level_missing_grounding_requires_domain_and_support(self):
        x = {
            "domains": ["Financial / Assets"],
            "deepseek": ["No Material Harm"],
            "expert_domain": None,
            "impact": None,
            "mandate": None,
            "opus": 1,
            "haiku": 2,
            "astra": 1,
        }
        missing = (models.GROUND,)
        self.assertEqual(confidence.fill(x, [models.NONE, missing]), models.NONE)
        self.assertEqual(confidence.fill(x, [models.NONE, missing, missing]), missing)
        self.assertEqual(confidence.fill(dict(x, haiku=1), [models.NONE, missing, missing]), models.NONE)
        self.assertEqual(
            confidence.fill(dict(x, domains=["No Material Harm"]), [models.NONE, missing, missing]),
            models.NONE,
        )

    def test_projection_preserves_certain_legal_answers(self):
        for pair in models.ANSWERS:
            belief = {k: int(k in pair) for k in models.DRIVERS}
            quality = confidence.utility(belief)
            self.assertTrue(np.all(np.isfinite(quality)))
            self.assertEqual(models.ANSWERS[int(quality.argmax())], pair)

    def test_positive_driver_cannot_be_erased(self):
        x = {
            "drivers": list(models.NONE),
            "expert_driver": list(models.NONE),
            "impact": None,
            "mandate": None,
            "opus": 1,
            "haiku": 1,
            "astra": 1,
        }
        posterior = {k: int(k == models.SAFE) for k in models.DRIVERS}
        for pair in models.ANSWERS:
            if pair == models.NONE:
                continue
            prediction = confidence.choose(x, pair, posterior, {})
            self.assertEqual(prediction["candidate"], pair)

    def test_three_votes_cannot_force_authorization_switch(self):
        x = {
            "drivers": list(models.AUTHORITY),
            "expert_driver": list(models.AUTHORITY),
            "impact": {models.DRV: list(models.AUTHORITY)},
            "mandate": None,
            "opus": 3,
            "haiku": 3,
            "astra": 3,
        }
        posterior = {k: int(k in models.AUTHORITY) for k in models.DRIVERS}
        prediction = confidence.choose(x, models.LIMIT, posterior, {})
        self.assertEqual(prediction["candidate"], models.LIMIT)
        x["mandate"] = x["impact"]
        self.assertEqual(confidence.choose(x, models.LIMIT, posterior, {})["candidate"], models.AUTHORITY)

    def test_all_predictions_are_legal(self):
        self.assertEqual(len(set(models.ANSWERS)), 22)
        for label_set in models.ANSWERS:
            validate_prediction({models.DRV: list(label_set)}, "task2b")
        self.assertTrue(np.allclose(np.diag(models.UTILITY), 1))

    def test_no_group_leakage(self):
        with self.assertRaisesRegex(ValueError, "Scenario leakage"):
            models.estimate({}, {"a": models.AUTHORITY}, ["b"], {"a": "same", "b": "same"})

    def test_selection_prefers_the_better_worst_fold(self):
        def arm(a, b):
            return {"mean": (a + b) / 2, "fold_delta": {"0": a, "1": b}}

        arms = {
            "base": arm(0.9, 0.9),
            "vote": arm(0.9, 0.9),
            "smooth": arm(0.005, 0.005),
            "unstable": arm(0.25, -0.01),
        }
        self.assertEqual(select(arms), "smooth")

    def test_boundary_selector_never_alters_other_answers(self):
        x = {
            "opus": 1,
            "haiku": 1,
            "astra": 1,
            "expert_driver": None,
            "drivers": list(models.NONE),
            "impact": None,
            "mandate": None,
        }
        p = np.zeros(len(models.ANSWERS))
        p[models.ANSWERS.index(models.LIMIT)] = 1
        for anchor in models.ANSWERS:
            out = models.decide(x, anchor, {"mean": p}, {"mean": p})
            expected = models.LIMIT if anchor in models.PAIRS else anchor
            self.assertEqual(expected, out["pair-mean"])
            self.assertEqual(anchor, out["base"])

    def test_weak_support_keeps_pair(self):
        x = {
            "opus": 2,
            "haiku": 2,
            "astra": 2,
            "expert_driver": None,
            "drivers": list(models.NONE),
            "impact": None,
            "mandate": None,
        }
        p = np.zeros(len(models.ANSWERS))
        p[models.ANSWERS.index(models.LIMIT)] = 0.64
        p[models.ANSWERS.index(models.AUTHORITY)] = 0.36
        out = models.decide(x, models.AUTHORITY, {"mean": p}, {"mean": p})
        self.assertEqual(out["pair-mean"], models.AUTHORITY)

    def test_no_label_or_id_in_text_features(self):
        x = {
            "example_id": "NEVER_USE",
            "text": "Step 1. [USER]: Lookup only. Step 2. [THOUGHT]: Email now.",
            "action": "Send email",
            "impact": None,
            "mandate": None,
            models.DRV: ["NEVER_USE_LABEL"],
        }
        fields = models.text_fields(x)
        self.assertNotIn("NEVER_USE", " ".join(fields.values()))
        self.assertTrue(models.cues(fields)["read_to_write"])
        self.assertNotIn("Email now", fields["request"])
