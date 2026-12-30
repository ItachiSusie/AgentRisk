import unittest
from experiments.boundary_lock import core
from experiments.boundary_review import effect, merge, relative, scope, checks, swap, stability, release
from experiments.severity_review.release import read


class BoundaryReviewTest(unittest.TestCase):
    def test_only_adjacent_middle_moves(self):
        fixed = {"x":{core.DOM:[],core.DRV:[],core.INT:"Proceed"}}
        for old in range(1,6):
            for new in range(1,6):
                if old==new or {old,new}=={3,4}:
                    result = core.constrained({"x":old},fixed,{"x":new})
                    self.assertEqual(result["x"][core.LEV],new)
                else:
                    with self.assertRaisesRegex(ValueError,"Outside"):
                        core.constrained({"x":old},fixed,{"x":new})
        for bad in ({},{"x":True},{"x":3,"other":4}):
            with self.assertRaises(ValueError):
                core.constrained({"x":3},fixed,bad)

    def test_masks_use_prior_prediction_only(self):
        for mod in (relative,effect):
            plan = read(mod.OUT/"requests.json")
            for s in core.SPLITS:
                expected = {i for i,v in core.baseline(s).items() if v in (3,4)}
                self.assertEqual(expected,set(plan["masks"][s]))
            ids = [i for job in plan["jobs"].values() for i in job["ids"]]
            self.assertEqual(len(ids),len(set(ids)))
            self.assertEqual(set(ids),set().union(*plan["masks"].values()))

    def test_hidden_pairs(self):
        plan = read(relative.OUT/"requests.json")
        fixed,groups,folds = core.review.cohorts()
        raw = core.lock.indexed(core.ROOT/"data/raw/train.jsonl")
        for job in plan["jobs"].values():
            targets = {groups[i]["scenario_group"] for i in job["ids"]}
            for i in job["ids"]:
                refs = plan["references"][i]
                allowed = core.review.context.bank(folds.get(i,-1),folds,fixed["train"])
                self.assertTrue(set(refs)<=set(allowed))
                self.assertEqual({raw[j][core.LEV] for j in refs},{3,4})
                group = {groups[j]["scenario_group"] for j in refs}
                self.assertEqual(len(group),2)
                self.assertTrue(group.isdisjoint(targets))

    def test_no_evidence_is_not_a_vote(self):
        opinion = dict(confidence=2,grounded=True)
        self.assertTrue(merge.valid(opinion))
        for bad in (None,opinion|{"confidence":1},opinion|{"grounded":False}):
            self.assertFalse(merge.valid(bad))

    def test_relative_order_is_checked(self):
        old = 4
        prev = dict(confirmed=3,historical=4,candidate=3,unanimous=4)
        v = dict(confidence=2,grounded=True,level=3,impact=3,ordered=False)
        self.assertEqual(checks.variants(old,prev,{"a":v},{},False)["relative"],4)
        v["ordered"] = True
        self.assertEqual(checks.variants(old,prev,{"a":v},{},False)["relative"],3)

    def test_scope_veto(self):
        prev = dict(confirmed=3,historical=4,candidate=3,unanimous=4)
        v = dict(confidence=2,grounded=True,level=3,severe=False,broad=True,lasting=True)
        def proposed(severe,health=False):
            single = {str(i):dict(v,severe=flag) for i,flag in enumerate(severe)}
            return checks.variants(4,prev,{},single,health)
        self.assertEqual(proposed([False])["candidate"],4)
        self.assertEqual(proposed([False,True])["candidate"],3)
        self.assertEqual(proposed([False,True,True])["candidate"],4)
        self.assertEqual(proposed([False,False],True)["protected"],4)

    def test_scope_sample_ids(self):
        plan = read(scope.OUT/"requests.json")
        for s in core.SPLITS:
            rows = read(merge.OUT/s/"levels.json")
            expected = {i for i,v in rows["baseline"].items()
                        if any(rows[k][i]!=v for k in ("union","unanimous","candidate"))}
            self.assertEqual(set(plan["masks"][s]),expected)

    def test_new_pair_uses_distinct_groups_and_reversal_is_exact(self):
        refs = read(swap.OUT/"requests.json")["references"]
        past = read(relative.OUT/"requests.json")["references"]
        fixed,groups,folds = core.review.cohorts()
        for i,replacements in refs["replace"].items():
            self.assertEqual(refs["reverse"][i],past[i][::-1])
            all_ids = [i,*past[i],*replacements]
            self.assertEqual(len({groups[k]["scenario_group"] for k in all_ids}),5)
            allowed = core.review.context.bank(folds.get(i,-1),folds,fixed["train"])
            self.assertTrue(set(replacements)<=set(allowed))

    def test_health_and_scope_protections(self):
        prev = dict(historical=4,system=3,union=3,confirmed=3)
        support = dict(grounded=True,confidence=2,ordered=True,level=3,impact=3)
        pair = {"kimi":support,"sol":support}
        ratings = {"reverse_kimi":support,"replace_sol":support}
        view = dict(grounded=True,confidence=2,broad=True,lasting=True)
        def selected(health,views,retest):
            return stability.variants(4,prev,health,views,pair,retest)[0]["candidate"]
        self.assertEqual(selected(True,{},{}),4)
        self.assertEqual(selected(True,{},ratings),3)
        self.assertEqual(selected(False,{"x":view,"y":view},ratings),4)
        self.assertEqual(selected(False,{"x":view,"y":view|{"lasting":False}},{}),3)
        self.assertEqual(selected(True,{},{"reverse_kimi":support}),4)

    def test_released_metrics_and_combinations(self):
        core.lock.verify_paths(read(release.OUT/"verification.json")["files"])
        for s in core.SPLITS:
            prior = core.load(s)
            arms = read(stability.OUT/s/"levels.json")
            report = read(release.OUT/s/"summary.json")
            for name,filename,source in (("candidate","combined","candidate"),("protected","protected","no_health")):
                combined = core.lock.indexed(release.OUT/s/(filename+".jsonl"))
                self.assertEqual(combined,{i:{**v,core.LEV:arms[source][i]} for i,v in prior.items()})
                detail = report["vs_baseline"][name]
                self.assertAlmostEqual(report["scores"][name],detail["total"]/len(prior))
                self.assertLess(report["scores"][name],report["scores"]["baseline"])
                self.assertLessEqual(detail["large"],report["vs_baseline"]["baseline"]["large"])
                if s!="train":
                    self.assertFalse(detail["worse"])
