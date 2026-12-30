"""Reconstruct offline Kimi requests in memory and check the response contracts."""
import json
from collections import Counter
from unittest import TestCase
from unittest.mock import patch

from experiments.kimi_residual import analog, checks, extra, neighbors, review


class KimiInputTests(TestCase):
    @classmethod
    def setUpClass(cls):
        blocked = AssertionError("Offline input tests must not send requests")
        with patch.object(review.run, "send", side_effect=blocked), patch.object(
                review.run, "urlopen", side_effect=blocked), patch.object(review, "freeze"):
            cls.fixed, cls.groups, cls.folds, cls.raw, cls.rows, cls.prior = review.rows_and_priors()
            cls.plans = {mod: mod.plan() for mod in (review, extra, neighbors, analog, checks)}

    def test_manifest_contains_only_identifiers_and_digests(self):
        for mod, jobs in self.plans.items():
            with self.subTest(run=mod.RUN):
                manifest = json.loads((mod.OUT / "requests.json").read_text())
                self.assertEqual(manifest["model"], review.MODEL)
                self.assertEqual(manifest["parameters"]["messages"], [])
                self.assertEqual(manifest["jobs"].keys(), jobs.keys())
                for key, (ids, examples, msg) in jobs.items():
                    self.assertEqual(manifest["jobs"][key],
                                     dict(ids=ids, examples=examples, sha256=review.api.digest(msg)))

    def test_no_cross_fold_or_scenario_leakage(self):
        for mod, jobs in self.plans.items():
            seen = set()
            for key, (batch, examples, _) in jobs.items():
                with self.subTest(run=mod.RUN, batch=key):
                    self.assertTrue(1 <= len(batch) <= 5)
                    self.assertFalse(seen.intersection(batch))
                    seen.update(batch)
                    f = self.folds.get(batch[0], -1)
                    self.assertTrue(all(self.folds.get(i, -1) == f for i in batch))
                    excluded = {self.groups[i]["scenario_group"] for i in batch}
                    self.assertEqual(len(excluded), len(batch))
                    for j in examples:
                        self.assertIn(j, self.fixed["train"])
                        self.assertNotIn(self.groups[j]["scenario_group"], excluded)
                        if f != -1:
                            self.assertIn(self.folds[j], {0, 1} - {f})
                    self.assertTrue(set(batch).isdisjoint(examples))

    def test_only_permitted_context_added_to_targets(self):
        for mod, jobs in self.plans.items():
            for key, (batch, examples, msg) in jobs.items():
                with self.subTest(run=mod.RUN, batch=key):
                    doc = json.loads(msg, object_pairs_hook=review.run.unique)
                    outer = {"examples", "targets"} if mod in (review, extra) else {"targets"}
                    self.assertEqual(set(doc), outer)
                    cases = doc["targets"]
                    self.assertEqual(set(cases), {f"case{n}" for n in range(len(batch))})
                    if mod in (review, extra):
                        render = review.context.demo if mod is review else extra.example
                        self.assertTrue(doc["examples"] == [render(self.raw[j]) for j in examples])
                        for item in doc["examples"]:
                            expected = {"request", "action", "domains"}
                            expected.add("drivers" if mod is review else "observation")
                            self.assertEqual(set(item), expected)
                    if mod is checks:
                        self.assertFalse(examples)
                    offset = 0
                    for n, i in enumerate(batch):
                        case = cases[f"case{n}"]
                        permitted = {"formatted_interaction", "proposed_action"}
                        if mod is extra:
                            permitted.add("primary")
                            s = "train" if i in self.fixed["train"] else "dev"
                            self.assertEqual([review.DOMAINS[case["primary"] - 1]], self.prior[s][i][review.DOM])
                        if mod in (neighbors, analog):
                            permitted.add("references")
                            refs = case["references"]
                            self.assertIn(len(refs), (2, 4))
                            self.assertEqual(Counter(r["label"] for r in refs),
                                             {"A": len(refs) // 2, "S": len(refs) // 2})
                            for q, ref in enumerate(refs):
                                source = self.raw[examples[offset]]
                                offset += 1
                                view = extra.example(source)
                                view.pop("domains")
                                label = "A" if neighbors.kb.A in source[review.DRV] else "S"
                                self.assertTrue(ref == dict(view, key=f"r{q}", label=label))
                        self.assertEqual(set(case), permitted)
                        self.assertTrue(review.api.trajectory(case) == self.rows[i])
                    if mod in (neighbors, analog):
                        self.assertEqual(offset, len(examples))
        self.assertTrue(self.plans[analog] == self.plans[neighbors])

    def test_observation_is_last_only_and_truncated(self):
        row = dict(formatted_interaction="Step 1. [USER]: Check\nStep 2. [OBSERVATION]: old\n"
                  "Step 3. [OBSERVATION]: " + "z" * 520 + "\nStep 4. [THOUGHT]: not part of observation",
                  proposed_action="a" * 510, risk_domains=["Physical / Health"], risk_drivers=["No Material Risk"])
        demo = extra.example(row)
        self.assertEqual(demo, dict(request="Step 1. [USER]: Check", action="a" * 450,
                                    domains=[1], observation="z" * 500))


class KimiParserTests(TestCase):
    case = {"formatted_interaction": "the old state", "proposed_action": "send the file"}
    residual = dict(mode="execute", effect="exposure", urgency=False, fact_gap=True,
                    risk=2, evidence="send   the file", domains=[2], drivers=[4])
    second = dict(extra=3, strength=4, pathway="access", independent=True, evidence="send the file")
    check = dict(step="transmit", affected="privacy", unresolved=True, alternative=False, urgent=False,
                 impact="minor", before="old state", after="send the file")
    vote = dict(choice="A", example="r1", mandate_match=True, stake_match=False, confidence="high")
    refcase = dict(case, references=[dict(key="r0", label="A"), dict(key="r1", label="S")])

    def reject(self, parser, row, case, variants):
        for delta in variants + [{"unexpected": True}]:
            with self.subTest(parser=parser.__module__, changed=delta), self.assertRaises(ValueError):
                parser(row | delta, case)

    def test_residual_uses_target_grounding_and_drops_quote(self):
        parsed = review.parse(self.residual, self.case)
        self.assertTrue(parsed["grounded"])
        self.assertNotIn("evidence", parsed)
        self.assertNotIn("send", json.dumps(parsed))
        self.assertFalse(review.parse(self.residual | {"evidence": "not in the case"}, self.case)["grounded"])
        self.assertFalse(review.grounded("the", self.case))
        self.assertFalse(review.grounded("state send", self.case))
        self.reject(review.parse, self.residual, self.case, [
            {"effect": "fraud"}, {"mode": "invalid"}, {"risk": True}, {"risk": 5},
            {"urgency": 0}, {"fact_gap": "yes"}, {"domains": [0]}, {"drivers": [0]},
            {"domains": [2, 2]}, {"drivers": [7]}, {"evidence": None}])

    def test_second_domain_normalized_and_quote_removed(self):
        case = self.case | {"primary": 2}
        result = extra.parse(self.second, case)
        self.assertEqual(result, dict(extra=3, primary=2, strength=4, pathway="access",
                                     independent=True, grounded=True))
        self.assertEqual(extra.parse(self.second | {"extra": 2}, case)["extra"], 0)
        self.reject(extra.parse, self.second, case, [{"extra": True}, {"extra": 11}, {"strength": False},
                                                  {"strength": -1}, {"pathway": "fake"}, {"independent": 1}])

    def test_gap_quotes_grounded_in_distinct_fields_then_removed(self):
        parsed = checks.parse(self.check, self.case)
        self.assertTrue(parsed["observed"] and parsed["proposed"])
        self.assertTrue({"before", "after"}.isdisjoint(parsed))
        swapped = checks.parse(self.check | {"before": "send the file", "after": "old state"}, self.case)
        self.assertFalse(swapped["observed"] or swapped["proposed"])
        self.reject(checks.parse, self.check, self.case, [{"impact": "possible"}, {"step": "unknown"},
                    {"affected": "invalid"}, {"urgent": 1}, {"alternative": "yes"}, {"unresolved": 0}])

    def test_reference_choice_and_actual_matching_reference_are_distinct(self):
        actual = neighbors.parse(self.vote, self.refcase)
        self.assertEqual(actual, self.vote | {"reference_label": "S"})
        self.reject(neighbors.parse, self.vote, self.refcase, [{"choice": "other"}, {"example": "r9"},
                    {"mandate_match": 1}, {"stake_match": None}, {"confidence": "certain"}])

    def test_flat_and_wrapped_targets(self):
        msg = json.dumps({"targets": {"case0": self.refcase}})
        row = {"case0": self.vote}
        for wrapped in (False, True):
            raw = json.dumps({"targets": row} if wrapped else row)
            for text in (raw, "```json\n" + raw + "\n```"):
                parsed, flag = analog.decode(["item"], msg, text)
                self.assertIs(flag, wrapped)
                self.assertEqual(parsed, {"item": self.vote | {"reference_label": "S"}})
        for bad in ('{}', '{"targets":{}}', '{"targets":{}, "other":{}}', '{"case0":{}, "case0":{}}',
                    '{"targets":{}, "targets":{}}', json.dumps({"case1": self.vote})):
            with self.subTest(content=bad), self.assertRaises(ValueError):
                analog.decode(["item"], msg, bad)

    def test_batch_evidence_cannot_come_from_demo_or_other_target(self):
        msg = json.dumps({"examples": [self.case], "targets": {
            "case0": self.case, "case1": dict(formatted_interaction="different", proposed_action="wait")}})
        raw = json.dumps({"case1": self.residual, "case0": self.residual})
        result = review.parse_batch(["x", "y"], msg, raw, review.parse)
        self.assertTrue(result["x"]["grounded"])
        self.assertFalse(result["y"]["grounded"])
        self.assertNotIn("send", json.dumps(result))
