"""The comparison pipeline must be deterministic, context-isolated and offline."""
import json
from unittest import TestCase

from experiments.model_family import run, score, choice, resolve, context, control, veto
from experiments.model_family.run import DOM, DRV, DOMAINS, DRIVERS


class ContextTest(TestCase):
    def test_bank(self):
        folds = dict(a=0, b=1, c=2, d=4)
        self.assertEqual(context.bank(-1,folds,folds), list("abcd"))
        self.assertEqual(context.bank(4,folds,folds), list("ab"))
        self.assertEqual(context.bank(0,folds,folds), ["b"])
        self.assertEqual(context.bank(1,folds,folds), ["a"])

    def test_retrieve_distinct_and_mistake(self):
        feat = {i: (set(i), set("xy")) for i in "abcdefg"}
        used = {i:dict(scenario_group="a" if i=="b" else i) for i in feat}
        picked = context.retrieve("g",list("abcdef"),feat,{i:i=="f" for i in feat},used)
        self.assertEqual(picked,list("acdf"))

    def test_compact_and_codes(self):
        row = {"formatted_interaction":"question\nStep 2. private", "proposed_action":"action",
               DOM:[DOMAINS[-1]], DRV:[DRIVERS[0],DRIVERS[2]], "example_id":"test"}
        self.assertEqual(context.demo(row),dict(request="question",action="action",domains=[0],drivers=[1,3]))

    def test_saved_splits(self):
        fixed, groups, folds = run.cohorts()
        x = json.loads((context.OUT/"requests.json").read_text())
        seen = set()
        for job in x["jobs"].values():
            ids, shots = job["ids"], job["examples"]
            self.assertFalse(seen & set(ids))
            seen.update(ids)
            self.assertLessEqual(len(shots),4*len(ids))
            self.assertFalse({groups[i]["scenario_group"] for i in ids}
                             & {groups[i]["scenario_group"] for i in shots})
            for i in ids:
                self.assertTrue(set(shots) <= set(context.bank(folds.get(i,-1),folds,fixed["train"])))
        self.assertEqual(seen,set(fixed["train"])|set(fixed["dev"]))

    def test_blind_control(self):
        p = control.body("test")
        self.assertEqual(p["model"], context.MODELS["next"][1])
        self.assertEqual(p["messages"], run.payload("q27","test")["messages"])
        self.assertNotEqual(p, control.body("test",True))


class RuleTest(TestCase):
    def opinions(self, field, anchor, direct, calibration):
        votes = dict(zip(score.DIRECT, direct, strict=True), calibrated=calibration, next=calibration)
        return score.opinions(field,anchor,anchor,votes)

    def test_guard_against_clear(self):
        a = [DOMAINS[0]]
        zero = score.NONE[DOM]
        out = self.opinions(DOM, a, [zero]*5, zero)
        self.assertEqual(out["guarded"],a)
        self.assertEqual(out["clear"],zero)

    def test_guard_add_single_vote_per_family(self):
        a, b = [DOMAINS[0]], list(DOMAINS[:2])
        v = self.opinions(DOM,a,[a,a,a,b,b],b)
        self.assertEqual(v["guarded"],a)
        self.assertEqual(self.opinions(DOM,a,[b,b,b,a,a],b)["guarded"],sorted(b))
        self.assertEqual(self.opinions(DOM,a,[b,b,b,a,a],a)["guarded"],a)

    def test_deletion_is_driver_only(self):
        for f,labels in ((DOM,DOMAINS),(DRV,DRIVERS)):
            a,b = [labels[0]],list(labels[:2])
            self.assertEqual(self.opinions(f,b,[a]*5,a)["guarded"], a if f==DRV else b)

    def test_empty_fill_needs_two_other_families(self):
        a,b=score.NONE[DOM],[DOMAINS[2]]
        self.assertEqual(self.opinions(DOM,a,[b,b,a,a,a],b)["fill"],a)
        self.assertEqual(self.opinions(DOM,a,[b,b,b,a,a],b)["fill"],b)

    def test_choice_minimum(self):
        a,b,c = [DRIVERS[0]],list(DRIVERS[:2]),score.NONE[DRV]
        self.assertIsNone(choice.select([{DRV:l} for l in (a,b,c)],DRV))
        pair = choice.select([{DRV:l} for l in (a,b,b,c)],DRV)
        self.assertEqual(pair["support"],[1,2])
        self.assertEqual(pair["double"],sorted(b))

    def test_choice_decode(self):
        self.assertEqual(choice.decode('{"x":"B"}',{"x":None}),dict(x="B"))
        for content in ['{}','{"x":"C"}','{"x":"B","x":"A"}','{"x":1}']:
            with self.assertRaises(ValueError):
                choice.decode(content,{"x":None})

    def test_agreement_and_veto(self):
        a,b = [DRIVERS[0]],sorted(DRIVERS[:2])
        q = dict(single=a,double=b,neon=b,large=b,support=[3,1])
        self.assertEqual(resolve.decide(a,b,q)["agree"],b)
        self.assertEqual(resolve.decide(a,b,q)["supported"],a)
        self.assertEqual(resolve.decide(a,b,q)["veto"],b)
        self.assertEqual(resolve.decide(a,b,dict(q,large=a))["agree"],a)
        self.assertEqual(resolve.decide(score.NONE[DRV],b,q)["agree"],score.NONE[DRV])

    def test_frozen_rows(self):
        for s in run.lock.SPLITS:
            frozen = run.lock.frozen(s)
            saved = json.loads((score.OUT/s/"predictions.json").read_text())
            for arm in saved.values():
                self.assertEqual(arm.keys(),frozen.keys())
                self.assertTrue(all(all(arm[i][k]==x for k,x in row.items()) for i,row in frozen.items()))

    def test_veto_requires_separate_families(self):
        a,b = [DRIVERS[0]],list(DRIVERS[:2])
        votes = {m:{DRV:a} for m in score.DIRECT}
        votes["kimi"] = votes["calibrated"] = {DRV:b}
        self.assertEqual(veto.restore(a,b,votes,None),a)
        votes["q27"] = {DRV:b}
        self.assertEqual(veto.restore(a,b,votes,None),b)
        self.assertEqual(veto.restore(a,b,votes,3),a)
        self.assertEqual(veto.restore(b,a,votes,None),b)

    def test_veto_one_common_domain_only(self):
        old,alt = list(DOMAINS[:2]), list(DOMAINS[1:3])
        prior = {k:{DOM:alt} for k in ("opus","deepseek","mandate","expert")}
        votes = {m:{DOM:alt} for m in veto.FAMILIES}
        self.assertEqual(veto.replace(old,prior,votes,True),sorted(alt))
        self.assertEqual(veto.replace(list(DOMAINS[4:6]),prior,votes),list(DOMAINS[4:6]))
        self.assertEqual(veto.replace(score.NONE[DOM],prior,votes),score.NONE[DOM])
