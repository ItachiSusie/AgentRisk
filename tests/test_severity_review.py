import unittest

from experiments.severity_review import adjudicate, frontier, interval, match, release, stable
from experiments.severity_review.release import core, read


class SeverityReviewTests(unittest.TestCase):
    def test_locked_record_schema(self):
        fixed = {"sample":{core.DOM:[],core.DRV:[],core.INT:"Proceed"}}
        for invalid in ({},{"sample":1,"other":2},{"sample":True},{"sample":1.0}):
            with self.assertRaises(ValueError):
                core.assemble(fixed,invalid)
        row = core.assemble(fixed,{"sample":2})["sample"]
        row[core.DOM].append("test")
        self.assertEqual(fixed["sample"][core.DOM],[])

    def test_reference_groups_and_allowed_folds(self):
        fixed,groups,folds = core.review.cohorts()
        manifest = read(match.OUT/"requests.json")
        for i,refs in manifest["references"].items():
            self.assertEqual(len(refs),4)
            self.assertEqual(len({groups[j]["scenario_group"] for j in [i,*refs]}),5)
            f = folds.get(i,-1)
            self.assertTrue(set(refs)<=set(core.review.context.bank(f,folds,fixed["train"])))
        for job in manifest["jobs"].values():
            targets = {groups[i]["scenario_group"] for i in job["ids"]}
            for i in job["ids"]:
                self.assertTrue(targets.isdisjoint(groups[j]["scenario_group"] for j in manifest["references"][i]))

    def test_order_and_coverage(self):
        spec = read(interval.OUT/"requests.json")
        jobs = spec["jobs"]
        self.assertEqual(jobs["sol"].keys(),jobs["opus"].keys())
        self.assertEqual({s["ids"][0] for s in jobs["sol"].values()},
                         set().union(*spec["masks"].values()))
        for k,job in jobs["sol"].items():
            other = jobs["opus"][k]
            self.assertEqual(job["ids"],other["ids"])
            self.assertEqual(job["pair"],other["pair"][::-1])
            self.assertEqual(len(set(job["pair"])),2)

    def test_only_supported_opinions(self):
        v = dict(level=1,confidence=2,grounded=True)
        self.assertTrue(frontier.eligible(v))
        for field in ({"grounded":False},{"confidence":1},{"consistent":False}):
            self.assertFalse(frontier.eligible(v|field))

    def test_cost_must_be_explicit(self):
        def correct(explicit):
            cost = dict(level=2,explicit=explicit,cost="delay")
            old = {core.LEV:1}
            return frontier.low(old,[1,2,2],{"a":cost},{},[],{"minimal":1,"gap":1})["residual"]
        self.assertEqual(correct(False),1)
        self.assertEqual(correct(True),2)

    def test_two_step_requires_both_judges_and_first_step(self):
        row = {core.LEV:4,core.DOM:[]}
        def result(pair,step):
            prior = dict(candidate=step,matched_high=4,extreme=4,step=step,matched_only=4)
            return adjudicate.variants(row,[2,4],prior,{},pair,{})["full_step"]
        self.assertEqual(result({"a":2,"b":1},3),2)
        self.assertEqual(result({"a":2,"b":3},3),3)
        self.assertEqual(result({"a":2},3),3)
        self.assertEqual(result({"a":2,"b":1},4),4)

    def test_selected_exports_and_loss(self):
        proof = read(release.OUT/"verification.json")
        core.lock.verify_paths(proof["files"])
        for s in core.SPLITS:
            old = core.load(s)
            source = read(stable.OUT/s/"levels.json")
            meta = read(release.OUT/s/"summary.json")
            for name,dest in (("candidate","combined.jsonl"),("expanded","expanded.jsonl")):
                rows = core.lock.indexed(release.OUT/s/dest)
                self.assertEqual(rows.keys(),old.keys())
                for i,r in rows.items():
                    self.assertEqual(r,dict(old[i],**{core.LEV:source[release.BRANCHES[name]][i]}))
                loss = meta["vs_baseline"][name]["total"]
                self.assertAlmostEqual(meta["scores"][name],loss/len(old))
            self.assertLess(meta["scores"]["candidate"],meta["scores"]["baseline"])
            if s!="train":
                self.assertFalse(meta["vs_baseline"]["candidate"]["worse"])

    def test_blind_retry_does_not_replace_valid_answers(self):
        valid = read(release.independent.OUT/"deep/coverage.json")["statuses"]
        retry = read(release.short.OUT/"deep/coverage.json")["statuses"]
        self.assertEqual(set(retry),{i for i,status in valid.items() if status!="ok"})
        for s in core.SPLITS:
            diag = read(release.OUT/s/"diagnostic.json")
            self.assertEqual({i for i,v in diag.items() if v["short"]},set(diag)&set(retry))

    def test_fixed_leaderboard_entries(self):
        report = read(release.OUT/"rank-estimate.json")
        for k in ("task2a","task2b","task3"):
            self.assertEqual(report["candidate"]["per_task"][k],report["baseline"]["per_task"][k])
        self.assertLess(report["candidate"]["per_task"]["task1"]["estimated"]["rank"],
                        report["baseline"]["per_task"]["task1"]["estimated"]["rank"])
