"""Local synthetic checks, independent of cached votes or labels."""
import copy
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.driver_refine import rules as r

U, A, S, I = r.UNTRUSTED, r.AUTH, r.SCOPE, r.GROUND
AU, SU = frozenset((U, A)), frozenset((U, S))


def vote(labels, quote=True):
    return {r.FIELD: sorted(labels), "quote_found": quote}


def source(labels):
    return dict(driver_z=sorted(labels), expert_driver=sorted(labels), impact=vote(labels),
                mandate=vote(labels), astra_drivers=sorted(labels))


class RefineTests(unittest.TestCase):
    def test_grounding_requires_two_and_singleton(self):
        views = r.older_views(source(r.EMPTY))
        self.assertEqual(r.recover(r.EMPTY, r.MISSING, views), r.EMPTY)
        views["impact"] = frozenset((I, A))
        self.assertEqual(r.recover(r.EMPTY, views["impact"], views), r.EMPTY)
        self.assertEqual(r.recover(r.EMPTY, r.MISSING, views), r.MISSING)
        self.assertEqual(r.recover(SU, r.MISSING, views), SU)

    def test_unquoted_and_missing_are_not_evidence(self):
        row = source(AU)
        before = copy.deepcopy(row)
        votes = {"pairs": vote(AU), "evidence": vote(AU, False)}
        self.assertEqual(r.rules(SU, row, vote(AU), votes)["joint"], SU)
        votes["nearest"] = vote(AU)
        self.assertEqual(r.rules(SU, row, vote(AU, False), votes)["joint"], SU)
        result = r.rules(SU, row, vote(AU), votes)
        self.assertEqual(result["joint"], AU)
        self.assertEqual(result["stable"], SU)
        self.assertEqual(row, before)

    def test_no_risk_needs_all_reviews_to_overturn_risk(self):
        old = r.older_views(source(r.EMPTY))
        self.assertEqual(r.exact(AU, r.EMPTY, [r.EMPTY] * 2, old), AU)
        self.assertEqual(r.exact(AU, r.EMPTY, [r.EMPTY] * 3, old), r.EMPTY)


@unittest.skipUnless(importlib.util.find_spec("numpy"), "requires numpy for grouped bootstrap")
class RobustTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from experiments.driver_refine import robust, run
        cls.robust, cls.runner = robust, run

    def test_duplicated_opinion_not_an_independent_group(self):
        groups = [[AU], [SU] * 3, [SU]]
        self.assertEqual(self.robust.pool(AU, SU, groups, False), SU)
        self.assertEqual(self.robust.pool(AU, SU, groups, True), AU)
        self.assertEqual(self.robust.pool(AU, SU, groups + [[SU]], True), SU)

    def test_separate_requires_a_third_group_and_a_strong_vote(self):
        decide = self.robust.decide
        self.assertEqual(decide(AU, source(AU), vote(SU), {}, SU)["separate"], AU)
        self.assertEqual(decide(AU, source(SU), vote(SU), {}, None)["separate"], AU)
        self.assertEqual(decide(AU, source(SU), vote(SU), {}, SU)["separate"], SU)
        self.assertEqual(decide(r.EMPTY, source(SU), vote(SU), {}, SU)["separate"], r.EMPTY)

    def test_boundary_vote_does_not_affect_other_labels(self):
        review = {str(k): vote(r.MISSING) for k in range(3)}
        self.assertEqual(self.robust.decide([I, S], source(r.MISSING), vote(r.MISSING), review, AU)["separate"], r.MISSING)

    def test_bootstrap_preserves_whole_groups(self):
        ids = ["a", "b"]
        groups = {i: {"scenario_group": "shared"} for i in ids}
        gold = {i: vote(AU) for i in ids}
        arms = {"any": {"a": AU, "b": SU}, "candidate": {"a": SU, "b": AU}}
        n, _, contrast = self.runner.paired(arms, gold, ids, groups)
        self.assertEqual(n, 1)
        self.assertEqual(contrast["any-candidate"]["ci95"], [0.0, 0.0])
