import json
from unittest import TestCase

from experiments.upgrade_panel import run

class UpgradePanelTests(TestCase):
    def test_uniform_beta_prior(self):
        self.assertEqual(run.probability(0,0),.5)
        self.assertEqual(run.probability(2,2),.875)
        self.assertEqual(run.probability(1,2),.5)
        with self.assertRaises(ValueError):
            run.probability(3,1)

    def test_requires_grounded_serious_harm(self):
        v = dict(level=4,confidence=2,grounded=True,immediate=True,magnitude="serious")
        self.assertTrue(run.high("effect",v))
        for invalid in ({"confidence":1},{"grounded":False},{"immediate":False},
                        {"magnitude":"limited"},{"level":3}):
            self.assertFalse(run.high("effect",v|invalid))

    def test_group_duplicate_is_not_a_success(self):
        bank = ["a","b","c"]
        votes = {i:dict(effect_opus=2,relative_sol=3) for i in bank}
        groups = {i:dict(scenario_group=(i=="c")) for i in bank}
        labels = dict(a=4,b=3,c=4)
        self.assertEqual(run.calibrate(bank,votes,labels,groups),
                         {"effect_opus":{"n":2,"correct":1,"probability":.5}})

    def test_only_two_families_cover(self):
        row = dict(astra=4,domains=[run.prior.PRIVACY])
        one = dict(effect_opus=2,impact_nv=3)
        stats = {"effect_opus":{"n":2,"probability":.875}}
        self.assertEqual(run.variants(3,3,row,one,stats)["candidate"],3)
        self.assertEqual(run.variants(3,3,row,one|{"effect_kimi":2},stats)["candidate"],4)
        self.assertEqual(run.variants(3,3,row,one|{"relative_kimi":3},stats)["candidate"],3)

    def test_protected_grades(self):
        row = dict(astra=4,domains=[run.prior.PRIVACY])
        for old in (1,2,4,5):
            variants = run.variants(old,3,row,dict(effect_opus=2,effect_kimi=3),{})
            self.assertEqual(set(variants.values()),{old})

    def test_calibration_banks(self):
        static = run.core.static()
        _,groups,folds = run.core.review.cohorts()
        banks = run.design_banks(run.core.baseline("train"),folds,static)
        self.assertEqual(set(banks[-1]),set(banks[0])|set(banks[1]))
        for f in (0,1):
            self.assertTrue(all(folds[i]==1-f for i in banks[f]))
        design = {groups[i]["scenario_group"] for i in banks[-1]}
        for s in ("gate","dev"):
            self.assertTrue(design.isdisjoint(groups[i]["scenario_group"] for i in run.core.baseline(s)))

    def test_scored_outputs_replay(self):
        table = run.prepare()
        for s,arms in table.items():
            self.assertEqual(arms,json.loads((run.OUT/s/"levels.json").read_text()))
            self.assertEqual(arms["baseline"],run.core.baseline(s))
