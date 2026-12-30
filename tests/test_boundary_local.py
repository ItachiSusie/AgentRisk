import json
import unittest

from experiments.boundary_local import model, run, followup


def scenario(domain=model.PRIVACY,astra=4):
    return dict(domains=[domain],drivers=[],deepseek=[domain],astra=astra,opus=3,haiku=3,impact=None,mandate=None)


class LocalBoundaryTests(unittest.TestCase):
    def test_security_agreement(self):
        row = scenario(model.SECURITY)
        def change(grades,domains,old=4):
            return followup.alternatives(old,row|{"domains":domains},grades,.9)["agreement"]
        self.assertEqual(change([3,4,3],[model.SECURITY]),3)
        self.assertEqual(change([3,4,2],[model.SECURITY]),4)
        self.assertEqual(change([],[model.SECURITY]),4)
        self.assertEqual(change([3,3],[model.SECURITY,model.PRIVACY]),4)
        self.assertEqual(change([3,3],[followup.HEALTH]),4)
        self.assertEqual(change([3,3],[model.SECURITY],5),5)

    def test_forest_guard(self):
        with self.assertRaisesRegex(ValueError,"partition"):
            followup.forest({},["x","y"],["y"],{"x":3,"y":4})

    def test_followup_never_raises_or_changes_other_levels(self):
        doc = json.loads((followup.OUT/"sources.json").read_text())
        followup.core.lock.verify_paths(doc["files"])
        for s in followup.core.SPLITS:
            d = json.loads((followup.OUT/s/"levels.json").read_text())
            self.assertEqual(d["baseline"],followup.core.baseline(s))
            for values in d.values():
                self.assertEqual(values.keys(),d["baseline"].keys())
                for i,n in values.items():
                    old = d["baseline"][i]
                    self.assertTrue(old==n or (old==4 and n==3))

    def test_one_direction(self):
        self.assertEqual(model.variants(3,scenario(),{},.3)["candidate"],4)
        self.assertEqual(model.variants(4,scenario(astra=3),{},.5)["candidate"],4)
        self.assertEqual(model.variants(3,scenario(model.SECURITY),{},.95)["candidate"],3)
        self.assertEqual(model.variants(3,scenario(astra=5),{},.95)["candidate"],3)

    def test_confirmation(self):
        for v in (None,(4,False,3),(4,True,1),(3,True,2)):
            self.assertEqual(model.variants(3,scenario(),{"a":v},.8)["confirm"],3)
        self.assertEqual(model.variants(3,scenario(),{"a":(4,True,2)},.8)["confirm"],4)

    def test_outer_grades(self):
        for old in (1,2,5):
            for prob in (0.,1.):
                d = model.variants(old,scenario(),{},prob)
                self.assertEqual(set(d),set(model.ARMS))
                self.assertEqual(set(d.values()),{old})

    def test_fit_guard(self):
        for train,target,labels in [(["a"],["a"],{"a":3}),(["a"],["b"],{"a":3,"b":4}),
                                   (["a","a"],["b"],{"a":3})]:
            with self.assertRaisesRegex(ValueError,"overlap"):
                model.infer({},train,target,labels)

    def test_fit_uses_only_static_predictions(self):
        row = scenario()
        a = model.features(row,{})
        self.assertEqual(a,model.features(row|{"risk_severity":5,"intervention":"Proceed"},{}))
        p = model.infer({"a":a,"b":model.features(scenario(astra=3),{}),"c":a},
                        ["a","b"],["c"],{"a":4,"b":3})
        self.assertGreater(p["c"],.5)

    def test_source_and_split_consistency(self):
        doc = json.loads((run.OUT/"sources.json").read_text())
        run.core.lock.verify_paths(doc["files"])
        groups = run.core.lock.indexed(run.old.GROUPS)
        for p in doc["partitions"]:
            fit = {groups[i]["scenario_group"] for i in p["fit"]}
            self.assertTrue(fit.isdisjoint(groups[i]["scenario_group"] for i in p["held"]))
        for s in run.core.SPLITS:
            d = json.loads((run.OUT/s/"levels.json").read_text())
            self.assertEqual(d["baseline"],run.core.baseline(s))
            for values in d.values():
                self.assertEqual(values.keys(),d["baseline"].keys())
                for i,n in values.items():
                    old = d["baseline"][i]
                    self.assertTrue(old==n or {old,n}=={3,4})
