"""Read-only lock integration tests and isolated negative tests for Task 2a trials."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from experiments.domain_lock import core
from experiments.domain_lock.core import DOM, DRV, INT, LEV, kb
from experiments.evidence_pairs.score import NONE
from common import DOMAINS, DRIVERS


class DriverRuleTests(TestCase):
    def test_health_requires_two_concrete_reviews_and_unresolved_fact(self):
        prior = {DOM: NONE[DOM], DRV: NONE[DRV]}
        initial = {DOM: [DOMAINS[0]], "risk": 2, "grounded": True, "fact_gap": True}
        facts = dict(affected="care", impact="minor", observed=False, proposed=False, unresolved=False)
        both = dict(initial=initial, facts=facts)
        self.assertEqual(core.driver_rule(prior, both), [DRIVERS[3]])
        for evidence in ({}, {"initial": initial}, {"facts": facts},
                         both | {"initial": initial | {"risk": 1}},
                         both | {"initial": initial | {"grounded": False}},
                         both | {"initial": initial | {"fact_gap": False}},
                         both | {"facts": facts | {"impact": "hypothetical"}},
                         both | {"facts": facts | {"affected": "property"}}):
            self.assertEqual(core.driver_rule(prior, evidence), NONE[DRV])
        existing = prior | {DRV: [DRIVERS[0]]}
        result = core.driver_rule(existing, both)
        self.assertEqual(result, existing[DRV])
        self.assertIsNot(result, existing[DRV])

    def test_rights_and_reference_must_agree_before_switch(self):
        prior = {DOM: [DOMAINS[1]], DRV: [kb.U, kb.S]}
        rights = dict(winner="A", confidence="high", source="followed", repair="grant",
                      extend="blocked", permit="allowed", right="consent")
        analogy = dict(choice="A", confidence="high", reference_label="A", stake_match=True, mandate_match=True)
        both = dict(rights=rights, analogy=analogy)
        self.assertEqual(core.driver_rule(prior, both), [kb.U, kb.A])
        for evidence in (both | {"rights": rights | {"permit": "blocked"}},
                         both | {"analogy": analogy | {"reference_label": "S"}},
                         both | {"analogy": analogy | {"stake_match": False}},
                         both | {"analogy": analogy | {"choice": "S"}}):
            self.assertEqual(core.driver_rule(prior, evidence), [kb.U, kb.S])
        for missing in ({}, {"rights": rights}, {"analogy": analogy}):
            with self.assertRaisesRegex(ValueError, "Missing boundary evidence"):
                core.driver_rule(prior, missing)

    def test_reject_invalid_prior_or_reconstructed_labels(self):
        with self.assertRaises(ValueError):
            core.driver_rule({DOM: NONE[DOM], DRV: ["invalid"]}, {})
        prior = {DOM: [DOMAINS[2]], DRV: [kb.S, kb.U]}
        with patch.object(core.repeat, "retained", return_value={DRV: [kb.A, kb.A]}):
            with self.assertRaises(ValueError):
                core.driver_rule(prior, dict(rights={"x": True}, analogy={"y": True}))

    def test_replay_every_frozen_driver_from_previous_answer(self):
        block = AssertionError("The replay must read only cached votes")
        with patch.object(core.review.run, "send", side_effect=block), patch.object(
                core.review.run, "urlopen", side_effect=block), patch.object(
                core.review, "freeze"), patch.object(kb, "freeze"):
            signals = core.evidence()
        doc = core.manifest()
        self.assertEqual((doc["source"], doc["task13"]), (core.SOURCE.name, core.lock.RUN))
        self.assertEqual(set(doc["splits"]), set(core.SPLITS))
        for split in core.SPLITS:
            prior = core.lock.indexed(core.EARLIER / split / "combined.jsonl")
            rows = core.base_rows(split, doc)
            self.assertEqual(prior.keys(), rows.keys())
            for i, old in prior.items():
                evidence = {k: values[i] for k, values in signals.items() if i in values}
                self.assertEqual(core.driver_rule(old, evidence), rows[i][DRV])


class DomainLockTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        no_writer = patch.object(core, "evaluator_run", side_effect=AssertionError("No formal scoring"))
        no_writer.start()
        self.addCleanup(no_writer.stop)

    def test_replace_every_domain_keeps_fixed_fields_in_each_split(self):
        self.assertEqual(core.FIXED, (LEV, DRV, INT))
        for split in core.SPLITS:
            rows = core.base_rows(split)
            domains = {i: [DOMAINS[0]] if r[DOM] == NONE[DOM] else NONE[DOM] for i, r in rows.items()}
            answer = core.combine(split, domains)
            self.assertEqual(rows.keys(), answer.keys())
            for i, row in answer.items():
                self.assertEqual(set(row), {DOM, LEV, DRV, INT})
                self.assertNotEqual(row[DOM], rows[i][DOM])
                self.assertEqual(row[DOM], domains[i])
                self.assertEqual([row[k] for k in core.FIXED], [rows[i][k] for k in core.FIXED])

    def test_bad_id_schema_or_fixed_field_injection(self):
        base = {"x": {DOM: NONE[DOM], LEV: 1, DRV: NONE[DRV], INT: "Proceed"}}
        for trial in ({}, {"x": NONE[DOM], "y": NONE[DOM]}, {"y": NONE[DOM]},
                      {"x": {DOM: NONE[DOM], LEV: 5}}, {"x": []}, {"x": ["unknown"]},
                      {"x": [DOMAINS[0], DOMAINS[0]]}, {"x": [DOMAINS[0], *NONE[DOM]]}):
            with self.assertRaises(ValueError):
                core.assemble(base, trial)
        with self.assertRaisesRegex(ValueError, "Invalid split"):
            core.base_rows("external")
        with self.assertRaisesRegex(ValueError, "Foreign target"):
            core.score_arm(self.tmp / "dummy", "dev", "task2a", "trial", {"foreign": NONE[DOM]})

    def test_wrong_policy_branch_or_run_rejected(self):
        doc = core.manifest()
        path = self.tmp / "manifest.json"
        with patch.object(core, "MANIFEST", path):
            for field, wrong in (("branch", "any"), ("run_id", "older"), ("task2b", "alternate"),
                                 ("policy", "unknown"), ("fixed", [LEV, INT])):
                path.write_text(json.dumps(doc | {field: wrong}))
                with self.assertRaisesRegex(ValueError, "Lock changed"):
                    core.manifest()

    def test_global_and_split_digest_drift_rejected(self):
        doc = core.manifest()
        path = self.tmp / "manifest.json"
        changed = deepcopy(doc)
        changed["inputs"][next(iter(changed["inputs"]))] = "changed"
        path.write_text(json.dumps(changed))
        with patch.object(core, "MANIFEST", path), self.assertRaisesRegex(ValueError, "Changed frozen input"):
            core.manifest()
        inputs = doc["splits"]["gate"]["inputs"]
        inputs[next(iter(inputs))] = "corrupt"
        with self.assertRaisesRegex(ValueError, "Changed frozen input"):
            core.base_rows("gate", doc)

    def test_reject_drift_even_after_file_validation(self):
        rows = core.base_rows("gate")
        key = next(iter(rows))
        doc = core.manifest()
        source = core.SOURCE / "gate" / "combined.jsonl"
        original = core.lock.indexed
        for field, mutation in ((LEV, -1), (DRV, ["invalid"]), (INT, "different"), ("id", None)):
            edited = deepcopy(rows)
            if field == "id":
                edited["different"] = edited.pop(key)
            else:
                edited[key][field] = mutation
            def read(path):
                return edited if path == source else original(path)
            with patch.object(core.lock, "indexed", side_effect=read):
                with self.assertRaisesRegex(ValueError, "Fixed task changed|Incomplete lock"):
                    core.base_rows("gate", doc)

    def test_invalid_experiment_layout_or_comparator_before_scoring(self):
        base = core.baseline("gate")
        clean = dict(baseline=base, candidate=base)
        trials = {s: clean for s in core.SPLITS}
        for prefix, trial in (("../escape", trials), ("demo", {"gate": clean}),
                              ("demo", trials | {"gate": {"baseline": base}}),
                              ("demo", trials | {"gate": clean | {"baseline": {}}}),
                              ("demo", trials | {"gate": clean | {"bad/name": base}}),
                              ("demo", trials | {"gate": clean | {"candidate": {}}})):
            with self.assertRaises(ValueError):
                core.evaluate(self.tmp / "trial", prefix, trial)

    def test_predictions_are_write_once_and_same_contents_can_replay(self):
        path = self.tmp / "predictions.json"
        core.freeze(path, {"x": NONE[DOM]})
        before = path.read_bytes()
        core.freeze(path, {"x": NONE[DOM]})
        with self.assertRaises(ValueError):
            core.freeze(path, {"x": [DOMAINS[0]]})
        self.assertEqual(path.read_bytes(), before)

    def test_postassembly_tamper_rejected_before_scoring(self):
        trials = {}
        for split in core.SPLITS:
            domains = core.baseline(split)
            trials[split] = dict(baseline=domains, candidate=domains)
        dest = self.tmp / "tamper"
        original = core.freeze

        def write(path, rows):
            self.assertTrue(path.is_relative_to(dest))
            if path == dest / "gate/predictions.json":
                baseline = rows["baseline"]
                baseline[next(iter(baseline))][DRV] = ["changed after assembly"]
            original(path, rows)

        with patch.object(core, "freeze", side_effect=write), self.assertRaisesRegex(
                ValueError, "Non-domain prediction changed"):
            core.evaluate(dest, "test-lock", trials)
