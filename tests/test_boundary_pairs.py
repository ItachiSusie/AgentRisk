import json
import unittest

from experiments.boundary_pairs import run


def example(domain, astra, grade=3):
    return dict(domains=[domain],astra=astra,opus=grade,haiku=grade,
                impact={run.LEV:grade},mandate={run.LEV:grade})


class BoundaryPairsTests(unittest.TestCase):
    def test_family_conflicts_abstain_and_repetitions_do_not_add_support(self):
        votes = dict(match_opus=3,anchor_nv56=4,impact_nv=3,policy_kimi=3,
                     anchor_kimi=3,blind_neon=2)
        self.assertEqual(run.family_votes(votes),{3:1})

    def test_ineligible_evidence_is_ignored(self):
        v = dict(grounded=True,inside=True,strength=2,side=3)
        self.assertEqual(run.eligible(v),3)
        for change in (dict(grounded=False),dict(inside=False),dict(strength=1)):
            self.assertIsNone(run.eligible(v|change))

    def test_interval_view_respects_cohort_mask(self):
        views = dict(pair_sol={"a":3},match_kimi={"a":4})
        masks = dict(gate=set(),train={"a"})
        self.assertEqual(run.evidence(views,masks,"gate","a"),dict(match_kimi=4))
        self.assertEqual(run.evidence(views,masks,"train","a"),dict(match_kimi=4,pair_sol=3))

    def test_asymmetric_primary_requires_support(self):
        high = example(run.PRIVACY,4)
        self.assertEqual(run.variants(3,high,{})["candidate"],3)
        self.assertEqual(run.variants(3,high,dict(anchor_kimi=4))["candidate"],4)
        low = example(run.SECURITY,3,4)
        self.assertEqual(run.variants(4,low,dict(match_opus=3))["candidate"],3)
        low["domains"].append(run.PRIVACY)
        self.assertEqual(run.variants(4,low,dict(match_opus=3))["candidate"],4)

    def test_no_change_outside_boundary(self):
        for old in (1,2,5):
            trial = run.variants(old,example(run.PRIVACY,4,4),
                                 dict(match_opus=4,blind_neon=4,blind_large=4))
            self.assertEqual(set(trial.values()),{old})

    def test_references_outside_design_rejected(self):
        groups = {i:dict(scenario_group=i) for i in ("a","b","c")}
        folds = dict(a=3,b=0,c=4)
        fixed = {"train":list(groups)}
        run.references(dict(references=dict(a=["b"])),fixed,groups,folds)
        with self.assertRaises(ValueError):
            run.references(dict(references=dict(a=["c"])),fixed,groups,folds)
        groups["b"]["scenario_group"] = "a"
        with self.assertRaises(ValueError):
            run.references(dict(references=dict(a=["b"])),fixed,groups,folds)

    def test_predictions_reproduce_and_respect_boundaries(self):
        trials = run.prepare()
        for s,arms in trials.items():
            self.assertEqual(arms,json.loads((run.OUT/s/"levels.json").read_text()))
            old = run.core.baseline(s)
            self.assertEqual(arms["baseline"],old)
            for values in arms.values():
                self.assertEqual(values.keys(),old.keys())
                self.assertTrue(all(v==old[i] or {old[i],v}=={3,4} for i,v in values.items()))
