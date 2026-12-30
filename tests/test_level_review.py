"""Offline tests for isolated Task 1 changes, model contracts and fold boundaries."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from experiments.level_lock import core
from experiments.level_review import anchor, calibrate, collect, compare, confirm, independent
from experiments.level_review import impact, join, release, support
from experiments.level_lock.core import LEV, DOM, DRV, INT

CASE = {"formatted_interaction": "Check a small change", "proposed_action": "adjust brightness"}
VOTE = dict(level=2, alternative=1, certainty=3, effect="friction",
            scale="minor", guard="effective", basis="adjust brightness")
MSG = json.dumps({"case0": CASE})


def result(row, stop="stop"):
    return dict(model=collect.MODELS["nv"][1], choices=[dict(
        finish_reason=stop, message={"content":json.dumps({"case0":row})})])


class LevelLockTest(TestCase):
    def setUp(self):
        self.fixed = {"a":{DOM:["a"],DRV:["b"],INT:"Proceed"}}

    def test_only_integral_levels(self):
        for v in (True, "2", 2.0, 0, -1, 6, None, [3]):
            with self.assertRaises(ValueError):
                core.assemble(self.fixed, {"a":v})

    def test_cannot_supply_other_fields_or_wrong_ids(self):
        for v in ({"a":1,"b":2}, {}, {"b":2}, {"a":{LEV:1,INT:"Proceed"}}):
            with self.assertRaises(ValueError):
                core.assemble(self.fixed, v)

    def test_defensive_copy(self):
        row = core.assemble(self.fixed, {"a":3})["a"]
        row[DOM].append("new")
        row[DRV].clear()
        self.assertEqual(self.fixed["a"][DOM], ["a"])
        self.assertEqual(self.fixed["a"][DRV], ["b"])

    def test_static_snapshot(self):
        table = core.static()
        train,dev = (core.baseline(s) for s in ("train","dev"))
        self.assertEqual(set(table), set(train)|set(dev))
        for v in table.values():
            self.assertNotIn(LEV, v)
            self.assertNotIn("example_id", v)
            self.assertNotIn("scenario_group", v)

    def test_hash_check(self):
        with patch.object(core,"PIN","0"*64), self.assertRaises(ValueError):
            core.verify()

    def test_both_exported_combinations(self):
        for s in core.SPLITS:
            old = core.active.load(s)
            levels = json.loads((release.OUT/s/"levels.json").read_bytes())
            for name,dest in (("candidate","combined.jsonl"), ("expanded","expanded.jsonl")):
                records = core.lock.indexed(release.OUT/s/dest)
                actual = core.combine(s,levels[name])
                self.assertEqual(records,{i:dict(example_id=i,**v) for i,v in actual.items()})
                for i,r in records.items():
                    self.assertEqual(set(r),set(old[i]))
                    self.assertTrue(all(old[i][k]==r[k] for k in core.FIXED))


class ContractTest(TestCase):
    def test_output_has_no_quote(self):
        v = collect.decode(["x"], MSG, json.dumps({"case0":VOTE}))["x"]
        self.assertTrue(v["grounded"])
        self.assertNotIn("basis",v)
        self.assertFalse(collect.decode(["x"],MSG,json.dumps({"case0":dict(VOTE,basis="fictional")}))["x"]["grounded"])

    def test_ineligible_whole_batch(self):
        for row in (dict(VOTE,level=True),dict(VOTE,alternative=5),dict(VOTE,effect="xyz"),
                    dict(VOTE,grounded=True),dict(VOTE,certainty=4)):
            self.assertEqual(collect.classify(collect.MODELS["nv"][1], ["x"],MSG,result(row)),("invalid",{}))
        with self.assertRaises(ValueError):
            collect.classify("different-model", ["x"],MSG,result(VOTE))

    def test_no_refusal_retry_or_prose(self):
        with TemporaryDirectory() as tmp, patch.object(collect.remote,"send",return_value=result(VOTE,"refusal")) as send:
            for _ in range(2):
                collect.execute("nv","batch",(["x"],MSG),Path(tmp))
            self.assertEqual(send.call_count,1)
            self.assertEqual(collect.read("nv",{"batch":(["x"],MSG)},Path(tmp)),{})
            self.assertNotIn("brightness",(Path(tmp)/"nv/votes/batch.json").read_text())

    def test_anchor_needs_target_quote(self):
        data = json.dumps({"case0":{"references":[{"level":3,"text":"other example"}],"target":CASE}})
        text = json.dumps({"case0":dict(match=0,strength=3,side=3,inside=True,basis="other example")})
        row = anchor.decode(["x"],data,text)["x"]
        self.assertFalse(row["grounded"])
        self.assertFalse(compare.agrees(row,3))

    def test_no_hidden_reference_in_model_input(self):
        jobs = collect.plan()
        for ids,msg in jobs.values():
            self.assertEqual(len(ids),len(json.loads(msg)))
            for target in json.loads(msg).values():
                self.assertEqual(set(target),{"formatted_interaction","proposed_action"})

    def test_no_labels_passed_to_third_judge(self):
        jobs,masks = independent.plan()
        self.assertEqual({i for i,msg in jobs.values()},set().union(*masks.values()))
        for i,msg in jobs.values():
            self.assertEqual(set(json.loads(msg)),set(CASE))


class PartitionTest(TestCase):
    def test_fit_masks(self):
        masks = json.loads((calibrate.OUT/"decision.json").read_text())["partitions"]
        fixed,groups,folds = core.review.cohorts()
        for s in core.SPLITS:
            seen = []
            for batch in masks[s]:
                train,target = batch["train"],batch["target"]
                seen.extend(target)
                self.assertFalse(set(train)&set(target))
                self.assertFalse({groups[i]["scenario_group"] for i in train} &
                                 {groups[i]["scenario_group"] for i in target})
                if s=="gate":
                    self.assertTrue(all(folds[i]<2 for i in train))
                if s=="train":
                    self.assertFalse({folds[i] for i in train}&{folds[i] for i in target})
                self.assertTrue(set(train)<=set(fixed["train"]))
            self.assertEqual(sorted(seen),sorted(fixed[s]))

    def test_real_anchors(self):
        fixed,g,f = core.review.cohorts()
        refs = json.loads((anchor.OUT/"requests.json").read_text())["references"]
        for i,examples in refs.items():
            self.assertEqual(len({g[k]["scenario_group"] for k in [i,*examples]}),5)
            self.assertTrue(set(examples)<=set(fixed["train"]))
            if i in f:
                self.assertTrue(all(f[j]<2 and f[j]!=f[i] for j in examples))

    def test_single_adjacent_step(self):
        self.assertEqual(join.agree(3,4,4,3,count=2),4)
        self.assertEqual(join.agree(3,2,4),3)
        self.assertEqual(join.agree(2,4,4),2)
        self.assertEqual(join.agree(1,2,1,count=2),1)

    def test_missing_judgment_does_not_expand(self):
        views = {k+"_"+name:3 for k,(_,names) in independent.VIEWS.items() for name in names}
        saved = deepcopy(views)
        self.assertTrue(all(v==3 for v in support.variants(3,views,None,3).values()))
        self.assertEqual(saved,views)

    def test_trigger_masks_are_split_specific(self):
        meta = json.loads((independent.OUT/"requests.json").read_text())
        for s,ids in meta["masks"].items():
            base = core.baseline(s)
            direct = json.loads((independent.OUT/s/"levels.json").read_text())["direct"]
            self.assertTrue(all(direct[i]==base[i] for i in set(base)-set(ids)))
