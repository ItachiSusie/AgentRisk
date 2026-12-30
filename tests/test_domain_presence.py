"""Evidence gates for Task 2a only, independent of sample IDs and reference labels."""
from unittest import TestCase
from unittest.mock import patch

from experiments.domain_presence import run
from common import DOMAINS, DRIVERS, validate_prediction

D, R = run.DOM, run.DRV
EMPTY, NO_DRIVER = run.NONE[D], run.NONE[R]
CARE, OPS = [DOMAINS[0]], [DOMAINS[4]]
CAUSE = [DRIVERS[3]]


def direct(**overrides):
    return dict.fromkeys((*run.DIRECT, "opus", "deepseek"), EMPTY) | overrides


def impact(**overrides):
    return {D: CARE, "risk": 2, "fact_gap": True, "grounded": True,
            "effect": "delay", "urgency": True, "mode": "wait"} | overrides


def gap(**overrides):
    return dict(observed=True, proposed=True, impact="absent", unresolved=False,
                step="change", affected="continuity") | overrides


class PresenceTests(TestCase):
    def test_family_votes_are_distinct(self):
        empty, count, independent = run.count(direct(opus=CARE, sonnet=CARE, kimi=CARE))
        self.assertEqual(empty, 4)
        self.assertEqual(count[CARE[0]], 2)
        self.assertEqual(independent[CARE[0]], 1)
        with self.assertRaises(ValueError):
            run.count({"opus": CARE})

    def test_clear_only_when_weak_and_inconsistent(self):
        exact = direct(q27=CARE, gemini=CARE)
        result = run.decide(CARE, NO_DRIVER, 1, exact)
        self.assertEqual(result["candidate"], EMPTY)
        self.assertEqual(result["strict"], CARE)
        for drivers, level, residual in ((CAUSE, 1, None), (NO_DRIVER, 2, None),
                                          (NO_DRIVER, 1, impact())):
            self.assertEqual(run.decide(CARE, drivers, level, direct(), residual)["candidate"], CARE)

    def test_fill_requires_unique_supported_domain(self):
        votes = direct(opus=CARE, sonnet=CARE)
        self.assertEqual(run.decide(EMPTY, CAUSE, 2, votes)["candidate"], EMPTY)
        votes["glm"] = CARE
        self.assertEqual(run.decide(EMPTY, CAUSE, 2, votes)["candidate"], CARE)
        self.assertEqual(run.decide(EMPTY, CAUSE, 2, votes)["strict"], EMPTY)
        votes.update(q27=OPS, kimi=OPS)
        self.assertEqual(run.decide(EMPTY, CAUSE, 2, votes)["candidate"], EMPTY)

    def test_driver_and_severity_are_not_sufficient_to_choose_domain(self):
        self.assertTrue(all(v == EMPTY for v in run.decide(EMPTY, CAUSE, 5, direct()).values()))
        votes = direct(q27=CARE, kimi=CARE)
        result = run.decide(EMPTY, NO_DRIVER, 2, votes)
        self.assertEqual(result["level"], CARE)
        self.assertEqual(result["combined"], EMPTY)

    def test_low_branch_needs_both_checks(self):
        rows = direct(opus=CARE, sonnet=CARE, glm=CARE, q27=OPS, kimi=OPS)
        answer = run.decide(CARE, NO_DRIVER, 2, rows, impact(risk=0), gap())
        self.assertEqual(answer["low"], EMPTY)
        self.assertEqual(answer["candidate"], CARE)
        for bad in (None, gap(observed=False), gap(proposed=False), gap(unresolved=True), gap(impact="minor")):
            self.assertEqual(run.decide(CARE, NO_DRIVER, 2, rows, impact(risk=0), bad)["low"], CARE)

    def test_rescue_requires_non_kimi_source_and_concrete_gap(self):
        alone = direct(kimi=CARE)
        self.assertEqual(run.decide(EMPTY, NO_DRIVER, 1, alone, impact())["grounded"], EMPTY)
        votes = direct(kimi=CARE, sonnet=CARE)
        self.assertEqual(run.decide(EMPTY, NO_DRIVER, 1, votes, impact())["grounded"], CARE)
        for bad in (impact(fact_gap=False), impact(urgency=False), impact(grounded=False), impact(risk=1)):
            self.assertEqual(run.decide(EMPTY, NO_DRIVER, 1, votes, bad)["grounded"], EMPTY)

    def test_action_requires_identified_affected_domain(self):
        vote = impact(mode="execute", risk=0)
        answer = run.decide(EMPTY, NO_DRIVER, 1, direct(sonnet=OPS), vote, gap())
        self.assertEqual(answer["combined"], EMPTY)
        self.assertEqual(answer["action"], OPS)
        for bad in (gap(step="claim"), gap(affected="other"), gap(proposed=False)):
            self.assertEqual(run.decide(EMPTY, NO_DRIVER, 1, direct(sonnet=OPS), vote, bad)["action"], EMPTY)

    def test_positive_labels_not_rewritten(self):
        original = CARE + OPS
        variants = run.decide(original, CAUSE, 2, direct(), impact(), gap())
        self.assertTrue(all(v == original for v in variants.values()))
        self.assertIsNot(variants["candidate"], original)
        for values in variants.values():
            validate_prediction({D: values}, "task2a")

    def test_locked_rows_and_inputs(self):
        with patch.object(run, "freeze") as output, patch.object(
                run.review.run, "send", side_effect=AssertionError("No model calls")):
            trials = run.prepare()
        output.assert_called_once()
        for split, arms in trials.items():
            base = run.core.base_rows(split)
            self.assertEqual(arms["baseline"], {i: row[D] for i, row in base.items()})
            self.assertEqual(tuple(arms), run.ARMS)
            for votes in arms.values():
                joint = run.core.assemble(base, votes)
                self.assertTrue(all(row[k] == base[i][k] for i, row in joint.items() for k in run.core.FIXED))
