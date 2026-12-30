"""Check upstream-example isolation, evidence requirements and immutable task boundaries."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from threading import Event

from experiments.rationale_refine import run, score
from experiments.rationale_refine.run import D, R, L, NONE
from common import DOMAINS, DRIVERS

H, J = DOMAINS[:2]
X, Y = DRIVERS[:2]


class RationaleRefineTests(TestCase):
    def setUp(self):
        self.raw = dict(domain_z=[H], ds_z=[H], expert_domain=None, driver_z=[X],
                        astra_domains=[H], astra_drivers=[X], expert_driver=None)

    def test_trigger_disagreement_only_on_material(self):
        row = {D:[H], R:[X], L:3}
        self.assertFalse(run.disputed(row, self.raw))
        self.assertTrue(run.disputed(row, dict(self.raw, driver_z=[Y])))
        self.assertTrue(run.disputed({**row,L:1}, dict(self.raw, expert_domain=[J])))
        self.assertFalse(run.disputed({D:NONE[D],R:NONE[R],L:1}, self.raw))

    def test_no_reference_or_id_in_rendered_targets(self):
        data = {"q":dict(example_id="secretid", formatted_interaction="user content", proposed_action="act",
                         risk_domains=["hidden"],risk_drivers=["hidden"], risk_severity=5)}
        msg, schema = run.render("instructions", data, ["q"], {}, [])
        payload = json.loads(msg.splitlines()[-1])
        self.assertEqual(set(payload["test"]["slot0"]), {"formatted_interaction","proposed_action"})
        self.assertEqual(set(schema["properties"]), {"slot0"})
        self.assertNotIn("secretid", msg)
        self.assertNotIn("hidden", msg)

    def test_exclude_even_indirect_training_overlap(self):
        tune = dict.fromkeys(range(11))
        folds = {i:int(i>0) for i in tune}
        groups = {i:i for i in tune}
        shots = list(range(1,11))
        self.assertTrue(run.eligible(0, shots, tune, folds, groups))
        self.assertFalse(run.eligible(0, shots[:-1]+[98], tune, folds, groups))
        self.assertFalse(run.eligible(0, shots[:-1]+[1], tune, folds, groups))
        self.assertFalse(run.eligible(0, shots, tune, {**folds, 3:0}, groups))
        self.assertFalse(run.eligible(0, shots, tune, folds, {**groups, 3:0}))

    def test_batches_disjoint_and_no_repeated_scenarios(self):
        ids = [str(i) for i in range(18)]
        base = {i:{D:[H],R:[X]} for i in ids}
        groups = {i:int(i)//3 for i in ids}
        batches = list(run.partition(ids,base,groups))
        self.assertCountEqual([i for rows in batches for i in rows], ids)
        for b in batches:
            self.assertLessEqual(len(b), 5)
            self.assertEqual(len(b),len({groups[i] for i in b}))

    def test_inactive_and_absent_quote(self):
        for field, old in ((D,[H]), (R,[X])):
            untouched = score.decide(field, old, self.raw, None)
            self.assertTrue(all(v == old for v in untouched.values()))
            raw = {field:NONE[field],"quote_found":True}
            out = score.decide(field, old, self.raw, raw)
            self.assertEqual(out["direct"], NONE[field])
            self.assertEqual(out["supported"], old)
        no_quote = score.decide(D, [J], self.raw, {D:[H],"quote_found":False})
        self.assertEqual(no_quote["supported"],[J])

    def test_only_preexisting_independent_support_and_no_mutation(self):
        prior = deepcopy(self.raw)
        guess = {D:[H],R:[X],"quote_found":True}
        out = score.decide(R, [Y], self.raw, guess)
        self.assertEqual(out["agreed"],[X])
        self.assertEqual(out["expand"],[Y])
        no = score.decide(R, [Y], dict(self.raw, driver_z=[Y], expert_driver=[X]), guess)
        self.assertEqual(no["agreed"],[Y])
        self.assertEqual(no["supported"],[Y])
        self.assertEqual(self.raw, prior)

    def test_expand_and_partial_support(self):
        raw = dict(self.raw, domain_z=[H,J])
        out = score.decide(D, [H], raw, {D:[J,H],"quote_found":True})
        self.assertEqual(out["supported"], [J,H])
        self.assertEqual(out["expand"], [J,H])
        self.assertEqual(out["agreed"], [H])

    def test_abort_skips_further_calls(self):
        with patch.object(run.cli.ABORT, "is_set", return_value=True), patch.object(run.cli, "call") as call:
            self.assertEqual(run.collect("unused", None, {}), "stopped")
            call.assert_not_called()

    def test_limit_aborts_and_never_stores_provider_text(self):
        with TemporaryDirectory() as tmp, patch.object(run, "OUT", Path(tmp)), \
                patch.object(run.cli, "ABORT", Event()), \
                patch.object(run.cli, "call", side_effect=RuntimeError("usage limit private text")) as call:
            (Path(tmp)/"attempts").mkdir()
            job = ({"sha256":"sample"}, "private text", {})
            self.assertEqual(run.collect("first", job, {}), "limit")
            self.assertTrue(run.cli.ABORT.is_set())
            self.assertEqual(run.collect("second", job, {}), "stopped")
            call.assert_called_once()
            self.assertTrue(all("private text" not in p.read_text() for p in Path(tmp).rglob("*.json")))

    def test_selected_baseline_has_frozen_level_and_intervention(self):
        for s in run.SIZES:
            base = run.by_id(run.VERIFY/s/"selected.jsonl")
            pins = score.lock.frozen(s)
            self.assertEqual(base.keys(), pins.keys())
            self.assertTrue(all(base[i][k] == v for i,p in pins.items() for k,v in p.items()))

    def test_manifest_and_available_votes(self):
        votes, planned, info = score.read_votes(True)
        self.assertEqual(info["planned"],27)
        self.assertEqual({s:len(v) for s,v in planned.items()},dict(gate=89,dev=45))
        for s in planned:
            self.assertLessEqual(votes[s].keys(),planned[s])
