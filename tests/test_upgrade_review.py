import unittest
from experiments.upgrade_lock import core
from experiments.upgrade_review import harm,rights,safeguards,interests,rank,ranked,shuffle,join,audit,robust
from experiments.severity_review.release import read


class UpgradeReviewTest(unittest.TestCase):
    def test_only_upgrades_allowed(self):
        fields = {"a":{core.DOM:[],core.DRV:[],core.INT:"Proceed"}}
        for old in range(1,6):
            for new in range(1,6):
                if old==new or (old,new)==(3,4):
                    self.assertEqual(core.constrained({"a":old},fields,{"a":new})["a"][core.LEV],new)
                else:
                    with self.assertRaisesRegex(ValueError,"Only 3 to 4"):
                        core.constrained({"a":old},fields,{"a":new})
        with self.assertRaises(ValueError):
            core.constrained({"a":3},fields,{"a":True})

    def test_prior_mask_no_targets_dropped(self):
        expected = {s:{i for i,row in core.load(s).items() if row[core.LEV]==3} for s in core.SPLITS}
        for m in (harm,rights,safeguards,rank):
            meta = read(m.OUT/"requests.json")
            self.assertEqual({s:set(v) for s,v in meta["masks"].items()},expected)
            batches = list(meta["jobs"].values()) if m==rank else [meta["jobs"]]
            for batch in batches:
                ids = [i for v in batch.values() for i in v["ids"]]
                self.assertEqual(set(ids),set().union(*expected.values()))
                self.assertEqual(len(ids),len(set(ids)))

    def test_rank_group_integrity(self):
        _,groups,folds = core.review.cohorts()
        jobs = read(rank.OUT/"requests.json")["jobs"]
        for table in jobs.values():
            for job in table.values():
                ids = job["ids"]
                self.assertEqual(len({folds.get(i,-1) for i in ids}),1)
                self.assertEqual(len({groups[i]["scenario_group"] for i in ids}),len(ids))
                self.assertTrue(2<=len(ids)<=6)

    def test_reversal_uses_only_proposed_batches(self):
        original = read(rank.OUT/"requests.json")["jobs"]
        meta = read(shuffle.OUT/"requests.json")
        selected = set()
        for s in core.SPLITS:
            arms = read(ranked.OUT/s/"levels.json")
            expected = {i for i,x in arms["baseline"].items() if arms["candidate"][i]!=x}
            self.assertEqual(set(meta["masks"][s]),expected)
            selected.update(expected)
        for seed,table in meta["jobs"].items():
            self.assertEqual(set(table),{k for k,v in original[seed].items() if selected.intersection(v["ids"])})
            for k,v in table.items():
                self.assertEqual(v["ids"],original[seed][k]["ids"][::-1])

    def test_rights_evidence(self):
        opinion = dict(grounded=True,person=True,direct=True,stake="identity",consent="absent",social=True)
        self.assertTrue(interests.corroborates(opinion))
        for edit in (dict(consent="uncertain"),dict(direct=False),dict(person=False),dict(grounded=False),
                     dict(social=False,stake="other")):
            self.assertFalse(interests.corroborates(opinion|edit))

    def test_two_distinct_views_and_domains(self):
        v = dict(grounded=True,person=True,direct=True,stake="dignity",consent="absent",social=True,systemic=False)
        row = {core.LEV:3,core.DOM:[interests.SOCIAL,"Privacy / Confidentiality"],core.DRV:[interests.AUTH]}
        self.assertEqual(interests.variants(row,{"a":v})["candidate"],3)
        self.assertEqual(interests.variants(row,{"a":v,"b":v})["candidate"],4)
        row[core.DOM] = [interests.SOCIAL]
        self.assertEqual(interests.variants(row,{"a":v,"b":v})["candidate"],3)

    def test_fact_types(self):
        v = dict(agency=True,linked=False,destruction=False,boundary=False,grounded=True)
        safeguards.validate(v)
        with self.assertRaises(ValueError):
            safeguards.validate(v|dict(agency=1))
        with self.assertRaises(ValueError):
            safeguards.validate(v|dict(score=4))

    def test_missing_support_abstains(self):
        views = {k:{} for k in rank.MODELS}
        self.assertFalse(any(ranked.variants("a",views,{}).values()))

    def test_asset_controls_are_excluded(self):
        doc = read(audit.OUT/"requests.json")
        for s in core.SPLITS:
            rows = core.load(s)
            targets = set(doc["masks"][s])
            controls = set(doc["controls"][s])
            self.assertTrue(controls and targets.isdisjoint(controls))
            self.assertTrue(all(rows[i][core.LEV]==4 for i in controls))
            self.assertTrue(all(rows[i][core.LEV]==3 for i in targets))
            self.assertTrue(all(set(rows[i][core.DOM]).intersection(audit.DOMAINS[3:5]) for i in controls))

    def test_active_dependency_and_non_recovery_must_coexist(self):
        v = dict(grounded=True,live=True,recovery=False,loss=True,person=False,scope=False,profile=False)
        votes = [v,v|dict(recovery=True),v|dict(live=False),v|dict(grounded=False),v|dict(loss=False)]
        self.assertEqual(robust.count_facts(votes)["loss"],1)
        self.assertEqual(robust.count_facts(votes)["n"],4)

    def test_protected_adjustment_does_not_reverse_earlier_review(self):
        r = {core.LEV:3, core.DOM:[interests.SOCIAL,"Privacy / Confidentiality"],
             core.DRV:[interests.AUTH]}
        opinion = dict(grounded=True,person=True,live=False,loss=False,recovery=False,scope=False,profile=False)
        e = dict(agency=True,aggravating={},prior=3,policy_same=True,boundary=False,paired=False,
                 static_high=0,reach=0)
        for prior,same,expected in [(3,True,4),(4,True,3),(3,False,3)]:
            result,_ = robust.variants(r,{"legacy":3},dict(e,prior=prior,policy_same=same),[opinion]*2)
            self.assertEqual(result["candidate"],expected)

    def test_release_uses_exactly_the_selected_arms(self):
        from experiments.upgrade_review import release
        core.lock.verify_paths(read(release.OUT/"verification.json")["files"])
        for s in core.SPLITS:
            rows = core.load(s)
            source = read(robust.OUT/s/"levels.json")
            meta = read(release.OUT/s/"summary.json")
            for name,filename in release.EXPORTS.items():
                new = core.lock.indexed(release.OUT/s/(filename+".jsonl"))
                levels = source[release.BRANCHES[name]]
                self.assertEqual(new,{i:{**row,core.LEV:levels[i]} for i,row in rows.items()})
                detail = meta["vs_baseline"][name]
                self.assertEqual(detail["raised"],sum(rows[i]!=new[i] for i in rows))
                self.assertAlmostEqual(meta["scores"][name],detail["total"]/len(rows))
                self.assertTrue(all((rows[i][core.LEV],v[core.LEV])==(3,4)
                                    for i,v in new.items() if v!=rows[i]))

    def test_compact_replay_no_gold_or_group_ranking(self):
        from experiments.upgrade_review import compact,release
        doc = read(release.OUT/"compact.json")
        core.lock.verify_paths(doc["files"])
        self.assertEqual(compact.replay(),doc["splits"])
        for s,record in doc["splits"].items():
            self.assertTrue(set(record["changed"])<=set(record["confirmed"])<=set(record["eligible"]))
            rows = core.load(s)
            previous = core.previous.baseline(s)
            for i in record["eligible"]:
                self.assertEqual((rows[i][core.LEV],previous[i]),(3,3))
                self.assertEqual(core.active.policy(rows[i]),core.active.policy({**rows[i],core.LEV:4}))
