"""Offline test suite. No request is ever transmitted."""
import importlib.util
import json
from unittest import mock, TestCase, skipUnless

from experiments.kimi_boundary import run as kb, score


class KimiBoundaryTests(TestCase):
    def setUp(self):
        self.auth = {key: values[0] for key, values in kb.OPTIONS.items()}
        self.auth.update(permit="allowed", extend="blocked")
        self.scope = dict(self.auth, winner="S", permit="blocked", extend="allowed", repair="remove")

    def test_batch_isolation_and_payload(self):
        table = kb.jobs()
        _, groups, folds = kb.run.cohorts()
        self.assertLessEqual(len(table), 90)
        seen = set()
        for ids, msg in table.values():
            self.assertTrue(seen.isdisjoint(ids))
            seen.update(ids)
            self.assertEqual(len({folds.get(i, -1) for i in ids}), 1)
            self.assertEqual(len({groups[i]["scenario_group"] for i in ids}), len(ids))
            cases = json.loads(msg)
            self.assertEqual(set(cases), {f"case{k}" for k in range(len(ids))})
            for row in cases.values():
                self.assertEqual(set(row), {"formatted_interaction", "proposed_action"})
        body = kb.payload("{}")
        self.assertNotIn("tools", body)
        self.assertEqual(body["model"], "moonshotai/kimi-k3.1-pro")
        self.assertEqual(len(body["messages"]), 2)

    def test_strict_response(self):
        self.assertEqual(kb.decode(["a"], json.dumps({"case0": self.auth})), {"a": self.auth})
        with self.assertRaises(ValueError):
            kb.decode(["a"], '{"case0":{},"case0":{}}')
        with self.assertRaises(ValueError):
            kb.decode(["a"], json.dumps({"case0": dict(self.auth, text="noise")}))
        with self.assertRaises(ValueError):
            kb.decode(["a"], json.dumps({"case0": dict(self.auth, winner="other")}))

    def test_counterfactuals(self):
        self.assertTrue(score.supported(self.auth, exclusive=True))
        self.assertTrue(score.supported(self.scope, exclusive=True))
        self.assertFalse(score.supported(dict(self.auth, source="native")))
        self.assertFalse(score.supported(dict(self.auth, right="none")))
        self.assertFalse(score.supported(dict(self.scope, permit="allowed")))
        self.assertFalse(score.supported(dict(self.scope, extend="blocked"), exclusive=True))
        self.assertTrue(score.supported(dict(self.scope, extend="blocked")))

    def test_no_extra_label_or_source_change(self):
        drivers = [kb.U, kb.S]
        self.assertEqual(score.select("candidate", drivers, self.auth, .4), [kb.U, kb.A])
        self.assertEqual(score.select("calibrated", drivers, self.auth, .79), drivers)
        self.assertEqual(score.select("calibrated", drivers, self.auth, .80), [kb.U, kb.A])
        self.assertEqual(score.select("candidate", [kb.A], self.scope, .1), [kb.A])
        self.assertEqual(score.select("direct", [kb.A], self.scope, .1), [kb.S])
        for row in ([kb.S, kb.A], [kb.U], [kb.DRIVERS[-1]]):
            self.assertEqual(score.select("direct", row, self.scope, .1), row)
        self.assertEqual(drivers, [kb.U, kb.S])

    def test_refusal_stops_without_retry(self):
        refusal = {"model": kb.MODEL, "choices": [{"finish_reason": "content_filter", "message": {}}]}
        with mock.patch.object(kb.run, "send", return_value=refusal) as send, mock.patch.object(kb, "reserve"):
            with self.assertRaisesRegex(RuntimeError, "refusal"):
                kb.execute("test-refusal", (["a"], "{}"))
            send.assert_called_once()

    def test_saved_predictions_keep_other_tasks(self):
        data = kb.votes(kb.jobs())
        self.assertEqual(data, json.loads((kb.OUT / "evidence.json").read_text()))
        for split in kb.lock.SPLITS:
            rows = json.loads((kb.OUT / split / "predictions.json").read_text())
            for branch in score.BRANCHES:
                for i, old in rows["previous"].items():
                    new = rows[branch][i]
                    self.assertEqual({k: v for k, v in old.items() if k != kb.DRV},
                                     {k: v for k, v in new.items() if k != kb.DRV})
                    self.assertEqual(set(old[kb.DRV]) - {kb.A, kb.S}, set(new[kb.DRV]) - {kb.A, kb.S})
                    if new[kb.DRV] != old[kb.DRV]:
                        self.assertTrue(kb.eligible(old[kb.DRV]) if branch == "direct" else kb.pair(old[kb.DRV]))

    @skipUnless(importlib.util.find_spec("sklearn"), "Fit requires scikit-learn")
    def test_calibration_excludes_nonstatic_and_held_out_labels(self):
        static = {0: {kb.DRV: [kb.U, kb.A]}, 1: {kb.DRV: [kb.U, kb.S]}, 2: {kb.DRV: [kb.S]}}
        evidence = {0: self.auth, 1: self.scope, 2: self.scope, 3: self.auth}
        # No label exists for the held-out case, nor for the non-static training record.
        probs, audit = score.calibration(evidence, [("gate", [0, 1, 2], [3])], static,
                                          {0: static[0], 1: static[1]})
        self.assertEqual(audit[0]["train"], [0, 1])
        self.assertGreater(probs["gate"][3], .5)
