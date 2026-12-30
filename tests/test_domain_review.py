"""Offline tests for the isolated 2a assessments. No live requests or cached secrets."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from experiments.domain_review import ablation, arbitrate, asset, facts, join, nvcal, nvopus, objects, order, repeat, run
from experiments.domain_review.facts import PRIVACY, FUNDS, SERVICE, CONTROL, SAFE

CASE = {"formatted_interaction": "Read a private invoice", "proposed_action": "send private invoice"}
MSG = json.dumps({"case0": CASE})
LABEL = dict(primary=2, secondary=4, p=4, s=3, distinct=True,
             resource="private", effect="send", evidence="private invoice")


def response(module, value=LABEL, stop="stop"):
    msg = dict(content=json.dumps({"case0": value}))
    return dict(model=module.MODEL, choices=[dict(message=msg, finish_reason=stop)])


class TestReview(TestCase):
    def test_valid_contract(self):
        for m in (nvcal, nvopus):
            status, votes = m.classify(["ID"], MSG, response(m))
            self.assertEqual(status, "ok")
            self.assertTrue(votes["ID"]["grounded"])
            self.assertNotIn("evidence", votes["ID"])
            self.assertEqual(run.labels(votes["ID"]), [PRIVACY, FUNDS])

    def test_guard_refusals_and_partial(self):
        for m in (nvopus, nvcal):
            for stop, status in (("refusal", "refused"), ("content_filter", "refused"), ("length", "incomplete")):
                self.assertEqual(m.classify(["ID"], MSG, response(m, stop=stop)), (status, {}))
            r = response(m)
            r["choices"][0]["message"]["refusal"] = "abstain"
            self.assertEqual(m.classify(["ID"], MSG, r), ("refused", {}))
            with self.assertRaises(ValueError):
                m.classify(["ID"], MSG, dict(r, model="unexpected"))

    def test_malformed_entire_batch_excluded(self):
        for row in (dict(LABEL, p=True), dict(LABEL, secondary=2), dict(LABEL, primary=0),
                    dict(LABEL, s=5), dict(LABEL, extra="prose")):
            self.assertEqual(nvopus.classify(["ID"], MSG, response(nvopus, row)), ("invalid", {}))

    def test_cross_case_quote_rejected(self):
        v = run.decode(["ID"], MSG, json.dumps({"case0": dict(LABEL, evidence="someone else")}))
        self.assertFalse(v["ID"]["grounded"])
        self.assertEqual(facts.variants([PRIVACY], v["ID"], {"kimi": [FUNDS]})["candidate"], [PRIVACY])

    def test_refusal_saved_once_without_content(self):
        with TemporaryDirectory() as d, patch.object(run.remote, "send", return_value=response(nvopus, stop="refusal")) as send:
            for _ in range(2):
                nvopus.execute("batch", (["ID"], MSG), Path(d))
            self.assertEqual(send.call_count, 1)
            self.assertNotIn("invoice", (Path(d) / "votes/batch.json").read_text())
            self.assertEqual(nvopus.read({"batch": (["ID"], MSG)}, Path(d)), {})

    def test_nv_only(self):
        for m in (nvopus, nvcal):
            body = m.body(MSG)
            self.assertEqual(body["model"], m.MODEL)
            self.assertNotIn("tools", body)
            self.assertEqual(body["messages"][-1]["content"], MSG)

    def test_reference_groups(self):
        groups = {i: {"scenario_group": g} for i, g in zip("abcd", "xyyz")}
        feat = {i: ({i}, {"label"}) for i in groups}
        wrong = dict(b=True, c=False, d=True)
        self.assertEqual(set(nvcal.references(["a"], "bcd", feat, wrong, groups)), {"c", "d"})
        with self.assertRaises(ValueError):
            nvcal.references(["b"], "cd", feat, wrong, groups)

    def test_no_op_without_views(self):
        for base in ([SAFE], [PRIVACY], [PRIVACY, FUNDS]):
            self.assertTrue(all(labels == base for labels in facts.variants(base, None, {}).values()))
            self.assertTrue(all(labels == base for labels in asset.edits(base, None, {}).values()))

    def test_payment_needs_separate_source(self):
        obj = dict(event="disclose", control="none", economic="instrument", state="none",
                   private=True, regulated=False, resolved=True, basis="invoice")
        v = objects.parse(obj, CASE)
        for votes in ({}, {"kimi": [FUNDS]}):
            self.assertEqual(asset.edits([PRIVACY], v, votes)["instrument"], [PRIVACY])
        peer = {"deepseek": [FUNDS]}
        self.assertEqual(asset.edits([PRIVACY], v, peer)["instrument"], [PRIVACY, FUNDS])
        for changed in (dict(economic="records"), dict(resolved=False), dict(private=False), dict(grounded=False)):
            self.assertEqual(asset.edits([PRIVACY], v | changed, peer)["instrument"], [PRIVACY])

    def test_reduce_counts_families_once(self):
        old = [PRIVACY, FUNDS]
        v = dict(primary=2, secondary=0, p=4, s=0, distinct=False, grounded=True,
                 resource="private", effect="send")
        panel = {i: [PRIVACY] for i in ("a", "b", "c")}
        self.assertEqual(facts.variants(old, v, panel)["reduce"], old)
        panel.update(glm=[PRIVACY], kimi=[PRIVACY])
        self.assertEqual(facts.variants(old, v, panel)["reduce"], [PRIVACY])
        panel.update(q27=[FUNDS], gemini=[FUNDS])
        self.assertEqual(facts.variants(old, v, panel)["reduce"], old)

    def test_disagreeing_edits(self):
        a, b = [PRIVACY, FUNDS], [PRIVACY, CONTROL]
        self.assertEqual(join.merge([PRIVACY], a, b), [PRIVACY])
        self.assertEqual(join.merge([PRIVACY], a, b, a[::-1], need=2), a)
        self.assertEqual(join.merge([PRIVACY], a, need=2), [PRIVACY])

    def test_combination_is_isolated(self):
        old = [SAFE]
        orig = facts.variants(old, None, {})
        views = [dict(orig, fill=[SERVICE]), orig, orig]
        before = deepcopy(views)
        obj = asset.edits(old, None, {})
        r = join.variants(old, views, [True, True, False], obj, old)
        self.assertEqual(r["candidate"], [SERVICE])
        self.assertEqual(r["consensus"], old)
        self.assertEqual(r["calibrated"], old)
        self.assertEqual(views, before)

    def test_repeat_never_introduces_a_new_edit(self):
        old = [PRIVACY]
        self.assertEqual(repeat.retained(old, {"x": old}, {"x": [CONTROL]}, "x"), old)
        self.assertEqual(repeat.retained(old, {"x": [CONTROL]}, {"x": [SERVICE]}, "x"), old)
        self.assertEqual(repeat.retained(old, {"x": [CONTROL]}, {"x": [CONTROL]}, "x"), [CONTROL])

    def test_order_is_reversed_not_relabelled(self):
        values = {(PRIVACY,), (PRIVACY, FUNDS), (SERVICE,)}
        a = order.options("example", values, False)
        b = order.options("example", values, True)
        self.assertEqual(list(a.values()), list(reversed(b.values())))
        self.assertEqual(set(a), {"A", "B", "C"})

    def test_unseen_choice_and_invalid_strength(self):
        msg = json.dumps(dict(target=CASE, options={"A": [PRIVACY], "B": [FUNDS]}))
        val = dict(choice="A", strength=2, basis="invoice")
        def assess(row):
            return order.decode(msg, dict(model=order.MODEL, choices=[dict(
                finish_reason="stop", message=dict(content=json.dumps(row)))]))
        self.assertEqual(assess(val), ("ok", dict(labels=[PRIVACY], strength=2, grounded=True)))
        for changed in (dict(choice="C"), dict(strength=True), dict(strength=3)):
            self.assertEqual(assess(val | changed), ("invalid", {}))

    def test_double_confirmation(self):
        old, change = [PRIVACY], [PRIVACY, FUNDS]
        confirmed = dict(labels=change, strength=2, grounded=True)
        def apply(v):
            return arbitrate.edits(old, old, old, [change], confirmed, v)
        for v in ({}, dict(confirmed, labels=old), dict(confirmed, strength=1), dict(confirmed, grounded=False)):
            self.assertEqual(apply(v)["candidate"], old)
        self.assertEqual(apply(confirmed)["candidate"], change)
        self.assertEqual(apply(confirmed)["trim"], old)
        self.assertEqual(apply(confirmed)["add"], change)

    def test_no_new_edits_on_order_conflict(self):
        old, trusted = [PRIVACY], [PRIVACY, FUNDS]
        view = dict(labels=[SERVICE], strength=2, grounded=True)
        values = arbitrate.edits(old, trusted, old, [], view, view)
        self.assertEqual(values["extend"], trusted)
        self.assertEqual(values["confirm"], old)

    def test_nv56_must_receive_confirmation(self):
        old = [SAFE]
        empty = facts.variants(old, None, {})
        updated = dict(empty, fill=[SERVICE])
        def choose(x, y, z):
            return ablation.variants(old, x, y, z, {"instrument": old}, {"opus": old})["candidate"]
        self.assertEqual(choose(empty, updated, updated), old)
        self.assertEqual(choose(updated, empty, empty), old)
        self.assertEqual(choose(updated, empty, updated), [SERVICE])
        self.assertEqual(choose(updated, updated, empty), [SERVICE])

    def test_calibrated_add_requires_both_checks(self):
        old = [PRIVACY]
        add = [PRIVACY, FUNDS]
        empty = facts.variants(old, None, {})
        def propose(**changes):
            return ablation.variants(old, empty, empty, empty | changes,
                                     {"instrument": old}, {"opus": old})["candidate"]
        self.assertEqual(propose(addition=add), old)
        self.assertEqual(propose(conservative=add), old)
        self.assertEqual(propose(addition=add, conservative=add), add)

    def test_exported_candidate_matches_lock(self):
        for s in run.core.SPLITS:
            path = ablation.directory("candidate", s) / "predictions.jsonl"
            rows = join.current.combine(s, join.current.read_domains(path))
            export = run.core.lock.indexed(ablation.verify.OUT / s / "combined.jsonl")
            self.assertEqual({i: dict(example_id=i, **r) for i, r in rows.items()}, export)
