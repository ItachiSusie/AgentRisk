"""Static-only calibration and guarded action updates under illustrative-v1."""
from unittest import TestCase
from unittest.mock import patch
import numpy as np

from experiments.action_calibration import run, model as m
from experiments.action_calibration.model import DOM, DRV, LEV, INT, P, S, R, B
from common import DOMAINS, DRIVERS


def current(action=P, level=1, domains=None, drivers=None):
    return {LEV: level, INT: action, DOM: domains or [DOMAINS[-1]], DRV: drivers or [DRIVERS[-1]]}


def empty_inputs():
    x = dict(opus=1, haiku=1, astra=1, plain=P, impact=None, mandate=None,
             domains=[DOMAINS[-1]], deepseek=[DOMAINS[-1]], drivers=[DRIVERS[-1]])
    direct = {name: {DOM: [DOMAINS[-1]], DRV: [DRIVERS[-1]]} for name in m.OTHERS}
    return x, direct


def panel(actions):
    return m.Evidence(m.fractions(actions), np.array([1.]), tuple(actions), tuple(actions))


class CalibrationTests(TestCase):
    def test_static_only_smoothed_inputs(self):
        x, direct = empty_inputs()
        value = m.features(x, direct)
        self.assertEqual(set(value.observed), {P})
        self.assertTrue(np.allclose(value.prior, [.97, .01, .01, .01]))
        for key in (LEV, INT, DOM, DRV, "fold", "example_id"):
            with self.assertRaisesRegex(ValueError, "Nonstatic"):
                m.features(x | {key: "extra"}, direct)
        with self.assertRaisesRegex(ValueError, "panels"):
            m.features(x, {})

    def test_driver_and_domain_remain_paired(self):
        x, direct = empty_inputs()
        a, b = m.OTHERS[:2]
        direct[a][DOM] = [DOMAINS[3]]
        direct[b][DRV] = [DRIVERS[3]]
        self.assertNotIn(S, m.features(x, direct).direct)
        direct[a][DRV] = direct[b][DRV]
        self.assertEqual(m.features(x, direct).direct.count(S), 1)

    def test_positive_support_even_for_absent_training_classes(self):
        e = m.features(*empty_inputs())
        state = m.fit([e, e], [P, P])
        self.assertLessEqual(max(state[1]), 2.)
        for values in m.probabilities(state, e):
            self.assertTrue(np.all(values > 0))
            self.assertAlmostEqual(float(values.sum()), 1.)
        with self.assertRaises(ValueError):
            m.fit([e], ["invalid"])

    def test_block_change_requires_second_policy_condition(self):
        data = panel([R, B, R, B, R])
        full = current(B, 4, [DOMAINS[1], DOMAINS[3]], [DRIVERS[5]])
        weighted = [.01, .01, .56, .42]
        raw = [.01, .01, .4, .58]
        result = m.variants(full, data, raw, weighted)
        self.assertEqual(result["candidate"], R)
        self.assertEqual(result["unweighted"], B)
        self.assertEqual(result["strict"], B)
        self.assertEqual(m.variants(current(B, 4, [DOMAINS[1]]), data, raw, weighted)["candidate"], B)
        self.assertEqual(m.variants(full, panel([R, B, R, B, B]), raw, weighted)["candidate"], B)

    def test_seek_retained_if_explicit_or_disputed(self):
        p = [.95, .03, .01, .01]
        original = current(S)
        self.assertEqual(m.variants(original, panel([P]*5), p, p)["candidate"], P)
        self.assertEqual(m.variants(original, panel([P]*4 + [S]), p, p)["candidate"], S)
        explicit = current(S, 2, [DOMAINS[3]], [DRIVERS[3]])
        self.assertEqual(m.variants(explicit, panel([P]*5), p, p)["candidate"], S)

    def test_no_direct_block_to_proceed(self):
        p = [.98, .0, .01, .01]
        options = m.variants(current(B), panel([P]*5), p, p)
        self.assertNotIn(P, options.values())

    def test_fit_sees_only_disjoint_static_panel_and_reference(self):
        e = m.features(*empty_inputs())
        data = {"a": e, "b": e}
        locked = {"b": current(S)}
        with patch.object(m, "fit", wraps=m.fit) as fit:
            output = run.predict_part(data, ["a"], ["b"], {"a": P}, locked)
            fit.assert_called_once_with([e], [P])
        self.assertEqual(output["baseline"], {"b": S})
        for held, truth in ((["a"], {"a": P}), (["b"], {"a": P, "b": S})):
            with self.assertRaisesRegex(ValueError, "leakage"):
                run.predict_part(data, ["a"], held, truth, locked)

    def test_full_plan_excludes_held_groups_and_keeps_real_fixed_fields(self):
        groups = run.lock.indexed(run.static.GROUPS)
        with patch.object(run, "freeze") as saved, patch.object(
                run.static.family, "send", side_effect=AssertionError("Offline scoring only")):
            trials = run.prepare()
        jobs = saved.call_args.args[1]["partitions"]
        self.assertEqual(len(jobs), 7)
        self.assertEqual((len(jobs[0]["fit"]), len(jobs[0]["held"])), (181, 253))
        self.assertEqual((len(jobs[-1]["fit"]), len(jobs[-1]["held"])), (434, 143))
        for j in jobs:
            a, b = ({groups[i]["scenario_group"] for i in j[k]} for k in ("fit", "held"))
            self.assertTrue(a.isdisjoint(b))
        for split, arms in trials.items():
            original = run.core.load(split)
            self.assertEqual(arms["baseline"], {i: x[INT] for i, x in original.items()})
            merged = run.core.combine(split, arms["candidate"])
            self.assertTrue(all(merged[i][k] == original[i][k] for i in original for k in (LEV, DOM, DRV)))
            self.assertEqual(set(arms), set(m.ARMS))
