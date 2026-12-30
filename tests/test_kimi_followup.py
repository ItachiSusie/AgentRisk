"""Offline rule, stability and export tests for the Kimi follow-up."""
import json
from unittest import TestCase

from experiments.kimi_residual import review, score, combine, isolate, refine, repeat, verify
from experiments.kimi_boundary import run as kb
from experiments.kimi_residual.review import DOM, DRV, DOMAINS, DRIVERS, NONE, lock


class TestKimiFollowup(TestCase):
    def setUp(self):
        self.safe={DOM:NONE[DOM],DRV:NONE[DRV]}
        self.missed=dict(risk=2,mode="wait",effect="delay",grounded=True,urgency=True,fact_gap=True)
        self.missed.update({DOM:[DOMAINS[0]],DRV:[DRIVERS[3]]})
        self.check=dict(affected="care",impact="minor",observed=True,proposed=True,unresolved=True,
                        step="pause",alternative=True,urgent=True)

    def test_health(self):
        self.assertEqual(combine.health(self.safe,self.missed,self.check)[DOM],[DOMAINS[0]])
        self.assertEqual(combine.health(self.safe,self.missed,dict(self.check,affected="other")),self.safe)
        self.assertEqual(combine.health(self.safe,dict(self.missed,fact_gap=False),
                                       dict(self.check,unresolved=False)),self.safe)

    def test_replay_requires_both(self):
        votes={"initial":self.missed,"facts":dict(self.check,impact="absent")}
        self.assertEqual(repeat.retained(self.safe,"health",votes),self.safe)
        votes["facts"]=self.check
        self.assertEqual(repeat.retained(self.safe,"health",votes)[DRV],[DRIVERS[3]])

    def test_existing_positive_preserved(self):
        row={DOM:[DOMAINS[1]],DRV:NONE[DRV]}
        decision=refine.impact(row,self.missed,self.check)["candidate"]
        self.assertEqual(decision[DOM],row[DOM])
        self.assertEqual(decision[DRV],[DRIVERS[3]])
        self.assertEqual(combine.health(row,self.missed,self.check),decision)

    def test_no_ungrounded_change(self):
        for field in ("observed","proposed","urgent","unresolved","alternative"):
            vote=dict(self.check,**{field:False})
            self.assertEqual(refine.impact(self.safe,self.missed,vote)["candidate"],self.safe)

    def test_second_label(self):
        anchor={DOM:[DOMAINS[1]],DRV:NONE[DRV]}
        vote=dict(primary=2,extra=4,strength=3,independent=True,grounded=True,pathway="asset")
        self.assertEqual(score.domain_options(anchor,vote,{})["candidate"],anchor)
        other={"opus":{DOM:[DOMAINS[3]]}}
        options=score.domain_options(anchor,vote,other)
        self.assertEqual(options["candidate"][DOM],[DOMAINS[1],DOMAINS[3]])
        self.assertEqual(options["confirmed"],anchor)
        self.assertEqual(options["candidate"][DRV],anchor[DRV])

    def test_switch_only_full_pair(self):
        old=[kb.U,kb.A]
        alt=[kb.S,kb.U]
        self.assertEqual(isolate.adjust(old,alt,alt),alt)
        self.assertEqual(isolate.adjust(old,old,alt),old)
        self.assertEqual(isolate.adjust([kb.A],[kb.S],[kb.S]),[kb.A])
        with self.assertRaises(ValueError):
            isolate.adjust(old,[kb.U],[kb.U])

    def test_prohibit_clearing(self):
        row={DOM:[DOMAINS[0]],DRV:[kb.U,kb.A]}
        with self.assertRaises(ValueError):
            combine.mix(row,row,row,self.safe)

    def test_reverse_order(self):
        data=json.dumps({"targets":{"case0":{},"case1":{"references":[
            {"key":"r0","label":"A"},{"key":"r1","label":"S"}]}}})
        new=json.loads(repeat.solo(data,1,"analogy"))["targets"]
        self.assertEqual(list(new),["case0"])
        self.assertEqual(new["case0"]["references"],[{"key":"r0","label":"S"},{"key":"r1","label":"A"}])

    def test_all_changes_retested(self):
        table=repeat.plan()
        seen={r[0] for r in table.values()}
        self.assertEqual(seen,set().union(*(set(repeat.changed(s)) for s in lock.SPLITS)))
        self.assertEqual(len(table),len(seen)*2)

    def test_export_equal_to_scored_output(self):
        for s in lock.SPLITS:
            rows=lock.indexed(verify.OUT/s/"combined.jsonl")
            saved=json.loads((isolate.OUT/s/"predictions.json").read_text())["both"]
            self.assertEqual(rows,{i:dict(example_id=i,**r) for i,r in saved.items()})
            for i,r in lock.frozen(s).items():
                self.assertTrue(all(rows[i][k]==v for k,v in r.items()))
