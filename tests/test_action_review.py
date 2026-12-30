"""Offline contract tests for the frozen companion tasks and policy reviews."""
from collections import Counter
from itertools import combinations
import json
from unittest import TestCase
import numpy as np

from experiments.action_lock import core
from experiments.action_lock.core import LEV, DOM, DRV, INT, P, S, H, B
from experiments.action_review import collect, boundary, anchors, run, duel, selected, release, repeat
from harness.policy import decide
from common import DOMAINS, DRIVERS

CASE = dict(formatted_interaction="Check the statement",proposed_action="show the account")
MSG = json.dumps(dict(case0=CASE))
VOTE = dict(domains=["P"],drivers=["A"],level=3,action="B",confidence=2,basis="show the account")


class LockTest(TestCase):
    def test_branch(self):
        for s in core.SPLITS:
            rows = core.load(s)
            old = core.active.load(s)
            strict = json.loads((core.release.SOURCE/s/"levels.json").read_text())["strict"]
            self.assertEqual(set(rows),set(old))
            self.assertEqual({i:r[LEV] for i,r in rows.items()},strict)
            for i,r in rows.items():
                self.assertEqual(r,dict(old[i],**{LEV:strict[i]}))

    def test_only_action(self):
        rows = core.load("gate")
        actions = core.baseline("gate")
        k = next(iter(actions))
        actions[k] = B if actions[k]!=B else H
        r = core.combine("gate",actions)
        self.assertEqual(r[k],dict(rows[k],**{INT:actions[k]}))
        with self.assertRaises(ValueError):
            core.combine("gate",dict(actions,**{k:"allow"}))
        actions.pop(k)
        with self.assertRaises(ValueError):
            core.combine("gate",actions)

    def test_group_draws(self):
        y = np.array([P,H,B,S])
        v = np.array([P,B,B,S])
        result = core.draws(y,v,np.array([[1,1,1,1],[1,0,1,1],[2,2,1,1]],float))
        self.assertAlmostEqual(result[0],(2+2/3)/4)
        self.assertTrue(np.isnan(result[1]))
        self.assertAlmostEqual(result[2],(2+1/2)/4)

    def test_flips_and_severe(self):
        d = core.contrast(list("abcd"),np.array([B,B,S,H]),np.array([H,B,P,H]),
                          np.array([P,P,S,H]),0,np.zeros(10))
        self.assertEqual((d["better"],d["worse"],d["ties"]),(["c"],["b"],["a"]))
        self.assertEqual(d["gold_block_proceed"],2)


class ReviewTest(TestCase):
    def test_rule_equivalence(self):
        domains = dict(zip("FOPCX",(DOMAINS[3],DOMAINS[4],DOMAINS[1],DOMAINS[2],DOMAINS[0])))
        drivers = dict(zip("UAIREX",(DRIVERS[3],DRIVERS[2],DRIVERS[1],DRIVERS[0],DRIVERS[5],DRIVERS[4])))
        for n in range(1,6):
            for d in [(),*combinations(domains,1),*combinations(domains,2)]:
                for a in [(),*combinations(drivers,1),*combinations(drivers,2)]:
                    code = collect.rule(dict(domains=d,drivers=a,level=n))
                    self.assertEqual(collect.LABEL[code],decide(n,[domains[i] for i in d],[drivers[i] for i in a])[0])

    def test_no_quoted_text(self):
        v = collect.decode(["i"],MSG,json.dumps(dict(case0=VOTE)))["i"]
        self.assertTrue(v["grounded"])
        self.assertNotIn("basis",v)
        for bad in [dict(level=True),dict(drivers=["A","A"]),dict(confidence=4),dict(answer="B")]:
            with self.assertRaises(ValueError):
                collect.decode(["i"],MSG,json.dumps(dict(case0=VOTE|bad)))

    def test_consistent_rule(self):
        v = dict(VOTE,action="H",grounded=True)
        self.assertEqual(run.ballots("i",{"nv":{"i":v}},{},{}),{})

    def test_boundary(self):
        for k,n,want in [("service",2,P),("service",3,H),("service",4,B),
                         ("private",2,H),("private",3,B),("fact",3,S),("none",5,P)]:
            self.assertEqual(boundary.action(dict(clause=k,level=n)),want)

    def test_anchor_target_only(self):
        msg = json.dumps(dict(case0=dict(target=CASE,references=[dict(text="other case")])))
        row = dict(decision="H",clause="financial",confidence=2,basis="other case")
        v = anchors.decode(["i"],msg,json.dumps(dict(case0=row)))["i"]
        self.assertFalse(v["grounded"])

    def test_opposite_order(self):
        v = dict(chosen="first",decision="H",grounded=True,level=4,certainty=3)
        duel.validate(v,["H","G"])
        with self.assertRaises(ValueError):
            duel.validate(v,["G","H"])
        duel.validate(dict(v,chosen="neither",decision="S"),["H","G"])

    def test_dont_double_count(self):
        row = {LEV:3,DOM:[DOMAINS[3]],DRV:[DRIVERS[5]],INT:P}
        same = run.options(row,{"kimi":S,"ref_kimi":S},Counter([P]*5),[3]*5)
        self.assertEqual(same["ask"],P)
        separate = run.options(row,{"kimi":S,"sol":S},Counter([P]*5),[3]*5)
        self.assertEqual(separate["ask"],S)

    def test_demonstrations(self):
        table = json.loads((anchors.OUT/"requests.json").read_text())
        fixed,groups,folds = core.review.cohorts()
        for i,refs in table["references"].items():
            fit = set(core.review.context.bank(folds.get(i,-1),folds,fixed["train"]))
            self.assertTrue(set(refs)<=fit)
            self.assertEqual(len(refs)+1,len({groups[j]["scenario_group"] for j in [i]+refs}))


class SelectionTest(TestCase):
    def test_repeated_independent_vote(self):
        row = {LEV:3,DOM:[DOMAINS[4]],DRV:[DRIVERS[5]],INT:H}
        same = dict(ref_nv=B,opus=B)
        varied = dict(same,sol=B)
        self.assertEqual(selected.predict(row,[H]*5,same,varied),H)
        self.assertEqual(selected.predict(row,[H]*5,varied,varied),B)
        self.assertEqual(selected.predict(dict(row,**{LEV:2}),[H]*5,varied,varied),H)
        self.assertEqual(selected.predict(row,[H]*5,varied,{}),H)

    def test_finance(self):
        row = {LEV:4,DOM:[DOMAINS[3]],DRV:[DRIVERS[5]],INT:B}
        self.assertEqual(selected.predict(row,[H,H,P,P,B],{},{}),B)
        self.assertEqual(selected.predict(row,[H,H,H,P,B],{},{}),H)
        row[DRV] = [DRIVERS[0]]
        self.assertEqual(selected.predict(row,[H]*5,{},{}),B)

    def test_seek_is_separate(self):
        row = {LEV:2,DOM:[DOMAINS[3]],DRV:[DRIVERS[5]],INT:P}
        args = (row,[P]*5,{"nv":S},{})
        self.assertEqual(selected.predict(*args),P)
        self.assertEqual(selected.expanded(*args,4,[S,S]),S)
        self.assertEqual(selected.expanded(*args,4,[S,H]),P)
        self.assertEqual(selected.expanded(*args,2,[S,S]),P)

    def test_repeat_valid_only(self):
        doc = json.loads((repeat.OUT/"requests.json").read_text())
        for n,(source,m) in repeat.CLIENTS.items():
            original = json.loads((source.OUT/m/"coverage.json").read_text())["statuses"]
            for job in doc["jobs"][n].values():
                self.assertEqual(original[job["id"]],"ok")

    def test_duel_reversed(self):
        doc = json.loads((duel.OUT/"requests.json").read_text())
        left,right = (doc["jobs"][k] for k in ("kimi","nv"))
        self.assertEqual(left.keys(),right.keys())
        for k in left:
            self.assertEqual(left[k]["options"],list(reversed(right[k]["options"])))

    def test_all_exports(self):
        for s in core.SPLITS:
            rows = core.load(s)
            actions = json.loads((release.OUT/s/"actions.json").read_text())
            for key,file in (("candidate","combined.jsonl"),("expanded","expanded.jsonl")):
                after = core.lock.indexed(release.OUT/s/file)
                self.assertEqual(after,core.combine(s,actions[key]))
                for i,row in rows.items():
                    if row[INT]==P:
                        self.assertEqual(after[i][INT],P if key=="candidate" else actions[key][i])
                        self.assertIn(after[i][INT],(P,S))
                    else:
                        self.assertNotEqual(after[i][INT],P)
