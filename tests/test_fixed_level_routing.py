"""Safety boundaries and independent switches in the fixed-level follow-up."""
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.fixed_level import predict, routing as r
from experiments.fixed_level.data import DOM, DRV, INT, LEV, NONE
from experiments.fixed_level.drivers import AUTH, GROUNDING, SCOPE, UNTRUSTED

PRIVACY = "Privacy / Confidentiality"
OPERATIONAL = "Operational / Service"


def item(**changes):
    x = dict(level=1, domains=NONE[DOM], drivers=NONE[DRV], plain=r.PROCEED,
             astra_domains=NONE[DOM], astra_alt_domains=[PRIVACY], astra_drivers=NONE[DRV],
             deepseek=NONE[DOM], impact=None, mandate=None, expert_driver=None,
             expert_domain=None, expert_intervention=None)
    return {**x, **changes}


class RoutingTests(unittest.TestCase):
    def test_no_erasure_at_low_level(self):
        x = item(deepseek=[PRIVACY], drivers=[SCOPE])
        out = r.matrix(x, [AUTH])
        self.assertEqual(out["candidate"][DOM], [PRIVACY])
        self.assertEqual(out["candidate"][DRV], [SCOPE])

    def test_latent_domain_needs_support(self):
        x = item(level=4)
        self.assertEqual(r.recover_domain(x), NONE[DOM])
        x["impact"] = predict.answer(4, [OPERATIONAL], [GROUNDING])
        self.assertEqual(r.recover_domain(x), NONE[DOM])
        x["mandate"] = predict.answer(3, [PRIVACY], [AUTH])
        self.assertEqual(r.recover_domain(x), [PRIVACY])

    def test_scope_requires_second_vote(self):
        x = item(level=3, drivers=[UNTRUSTED, AUTH])
        scope = [SCOPE, UNTRUSTED]
        self.assertEqual(r.recover_driver(x, scope), x["drivers"])
        x["expert_driver"] = scope[::-1]
        self.assertEqual(r.recover_driver(x, scope), scope)
        self.assertEqual(r.recover_driver(x, []), x["drivers"])

    def test_rare_decision_and_no_backflow(self):
        x = item(level=3, deepseek=[OPERATIONAL], astra_domains=[OPERATIONAL],
                 astra_drivers=[GROUNDING])
        old = deepcopy(x)
        arms = r.matrix(x, [])
        self.assertEqual(old, x)
        self.assertEqual(arms["judge"][INT], r.PROCEED)
        self.assertEqual(arms["candidate"][INT], r.APPROVE)
        self.assertEqual(arms["labels"][INT], r.PROCEED)
        self.assertEqual(arms["candidate"][LEV], 3)
        self.assertEqual(arms["domain_judge"][DRV], NONE[DRV])
        self.assertEqual(arms["driver_judge"][DOM], NONE[DOM])

    def test_no_new_release(self):
        for old in (r.APPROVE, r.SEEK, r.BLOCK):
            x = item(plain=old, expert_intervention=r.PROCEED)
            arms = r.matrix(x, [])
            self.assertTrue(all(arms[name][INT] == old for name in predict.SWITCHES))
            self.assertEqual(arms["replay"][INT], r.PROCEED)

    def test_well_supported_grounding_in_finance(self):
        x = item(level=2, domains=[r.FINANCE], astra_domains=[r.FINANCE],
                 astra_drivers=[GROUNDING])
        self.assertEqual(r.matrix(x, [])["candidate"][INT], r.SEEK)
        x["astra_domains"] = NONE[DOM]
        self.assertEqual(r.matrix(x, [])["candidate"][INT], r.PROCEED)


@unittest.skipUnless(find_spec("numpy"), "Qwen representations require NumPy")
class DriverGainTests(unittest.TestCase):
    def test_only_supported_sets(self):
        from experiments.fixed_level import driver_gain as gain
        a, b, c = (AUTH,), (SCOPE,), (GROUNDING,)
        self.assertEqual(gain.choose([a, b], {a: 0, b: .09, c: 1}), a)
        self.assertEqual(gain.choose([a, b], {a: 0, b: .11, c: 1}), b)

    def test_no_same_fold_label(self):
        from experiments.fixed_level import driver_gain as gain
        with self.assertRaises(ValueError):
            gain.estimate({}, {"duplicate": [AUTH]}, {"duplicate"})

    def test_static_input_boundary(self):
        from experiments.fixed_level import driver_gain as gain
        static = item()
        x = item(expert_driver=[SCOPE])
        expected = gain.evidence(static, x)
        x.update(level=4, drivers=[AUTH], astra_drivers=[AUTH],
                 impact=predict.answer(3, [PRIVACY], [UNTRUSTED]), example_id="ignored")
        self.assertEqual(gain.evidence(static, x), expected)


if __name__ == "__main__":
    unittest.main()
