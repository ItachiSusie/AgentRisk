"""Exercise the blind two-task runner without network, real credentials, or experiment writes."""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import call, patch
from urllib.error import HTTPError

from experiments.model_family import run


class ModelFamilyTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for mock in (patch.object(run, "OUT", self.root / "out"),
                     patch.object(Path, "home", return_value=self.root),
                     patch.object(run, "urlopen", side_effect=AssertionError("No network in tests")),
                     patch.object(run.time, "sleep")):
            mock.start()
            self.addCleanup(mock.stop)
        self.name, self.key = "qwen", "train-0-001"
        self.service, self.model = run.MODELS[self.name]
        self.path = run.OUT / self.name / (self.key + ".json")
        self.job = (["example-x"], '{"case0":{"formatted_interaction":"private-text","proposed_action":"act"}}')
        self.table = {self.key: self.job}
        self.valid = '{"case0":{"domains":[2,3],"drivers":[0]}}'
        self.expected = {"example-x": {run.DOM: ["Privacy / Confidentiality", "Security / System Integrity"],
                                       run.DRV: ["No Material Risk"]}}

    def test_jobs_only_visible_fields_same_fold_unique_groups(self):
        fixed, groups, folds = run.cohorts()
        raw = {s: run.lock.indexed(run.ROOT / "data/raw" / (s + ".jsonl")) for s in ("train", "dev")}
        table = run.jobs()
        self.assertEqual(len(table), 131)
        seen = []
        for key, (ids, text) in table.items():
            split = key.split("-")[0]
            self.assertTrue(1 <= len(ids) <= 5)
            self.assertEqual(len({groups[i]["scenario_group"] for i in ids}), len(ids))
            self.assertEqual(len({folds.get(i, -1) for i in ids}), 1)
            self.assertTrue(key.startswith(f"{split}-{folds.get(ids[0], -1)}-"))
            self.assertTrue(all(i in fixed[split] for i in ids))
            expected = {f"case{n}": {k: raw[split][i][k] for k in ("formatted_interaction", "proposed_action")}
                        for n, i in enumerate(ids)}
            self.assertTrue(json.loads(text, object_pairs_hook=run.unique) == expected)
            seen.extend(ids)
        self.assertEqual(len(seen), 577)
        self.assertCountEqual(seen, [*fixed["train"], *fixed["dev"]])

    def test_group_collision_blocked(self):
        fixed, groups, folds = run.cohorts()
        first, second = list(fixed["train"])[:2]
        fake = (fixed, {**groups, second: groups[first]}, folds)
        with patch.object(run, "cohorts", return_value=fake), patch.object(
                run.repairs, "batches", return_value=[[first, second]]):
            with self.assertRaisesRegex(ValueError, "Group collision"):
                run.jobs()

    def test_messages_and_provider_options(self):
        for name, (service, model) in run.MODELS.items():
            with self.subTest(model=name):
                body = run.payload(name, self.job[1], cap=32)
                self.assertEqual(body["messages"], [{"role": "system", "content": run.PROMPT.read_text()},
                                                    {"role": "user", "content": self.job[1]}])
                self.assertEqual((body["model"], body["temperature"], body["max_tokens"]), (model, 0, 32))
                self.assertNotIn("example-x", json.dumps(body))
                if service == run.OR:
                    self.assertEqual(body["reasoning"], {"effort": "minimal", "exclude": True})
                    self.assertNotIn("chat_template_kwargs", body)
                else:
                    self.assertEqual(body["chat_template_kwargs"], {"enable_thinking": False})
                    self.assertNotIn("reasoning", body)

    def test_decode_code_boundaries_and_reordered_cases(self):
        obj = {"case1": {"domains": [10], "drivers": [1, 6]}, "case0": {"domains": [0], "drivers": [0]}}
        expected = {"x": {run.DOM: ["No Material Harm"], run.DRV: ["No Material Risk"]},
                    "y": {run.DOM: ["Environmental"], run.DRV: ["Risky Requested Outcome", "Execution / Action Hazard"]}}
        fence = chr(96) * 3
        for content in (json.dumps(obj), fence + "JSON\n" + json.dumps(obj) + "\n" + fence):
            self.assertEqual(run.decode(["x", "y"], content), expected)

    def test_decode_bad_shape_and_duplicate_fields(self):
        row = '{"domains":[1],"drivers":[3]}'
        for content in ("[]", "{}", "invalid", '{"case0":[]}', '{"case1":' + row + '}',
                        '{"case0":' + row + ',"case0":' + row + '}',
                        '{"case0":{"drivers":[1],"drivers":[2],"domains":[3]}}',
                        '{"case0":{"domains":[1],"drivers":[0],"reasoning":"x"}}',
                        '{"case0":{"domains":[2]}}', self.valid + ' trailing'):
            with self.subTest(content=content), self.assertRaises(ValueError):
                run.decode(self.job[0], content)

    def test_decode_invalid_codes_and_label_combinations(self):
        for key, upper in (("domains", 11), ("drivers", 7)):
            for value in (0, None, [], [False], ["1"], [1.0], [-1], [upper], [1, 1], [0, 1], [1, 2, 3]):
                row = {"domains": [1], "drivers": [1], key: value}
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    run.decode(self.job[0], json.dumps({"case0": row}))

    def test_send_uses_only_mock_service_with_fake_key(self):
        for name in ("qwen", "glm"):
            service = run.MODELS[name][0]
            fake = self.root / ".config" / service / "api_key"
            fake.parent.mkdir(parents=True)
            fake.write_text("fixture-key\n")
            body = run.payload(name, self.job[1])
            with patch.object(run, "urlopen", return_value=BytesIO(b'{"ok":true}')) as transport:
                self.assertEqual(run.send(service, body), {"ok": True})
                transport.assert_called_once()
                request, = transport.call_args.args
                self.assertEqual(request.full_url, run.BASE[service] + "/chat/completions")
                self.assertEqual(request.get_method(), "POST")
                self.assertEqual(request.get_header("Authorization"), "Bearer fixture-key")
                self.assertEqual(request.get_header("Content-type"), "application/json")
                self.assertEqual(json.loads(request.data), body)
                self.assertNotIn(b"fixture-key", request.data)
                self.assertGreater(transport.call_args.kwargs["timeout"], 0)

    def response(self, stop="stop", content=None, **message):
        return {"model": self.model, "usage": {"prompt_tokens": 13, "completion_tokens": 7, "cost": 0.03},
                "choices": [{"finish_reason": stop, "message": {
                    "content": self.valid if content is None else content, "reasoning": "private-thought", **message}}]}

    def execute(self):
        return run.execute(self.name, self.key, self.job)

    def test_success_auditable_record_without_private_input_or_raw_response(self):
        with patch.object(run, "send", return_value=self.response()) as send:
            records = self.execute()
            send.assert_called_once_with(self.service, run.payload(self.name, self.job[1]))
        raw = self.path.read_text()
        for forbidden in ("private-text", "private-thought", "fixture-key", "choices", "messages"):
            self.assertNotIn(forbidden, raw)
        self.assertEqual(json.loads(raw), dict(model=self.model, sha256=run.api.digest(self.job[1]),
                                               votes=self.expected, attempts=records))
        self.assertEqual(len(records), 1)
        self.assertEqual((records[0]["prompt_tokens"], records[0]["completion_tokens"], records[0]["cost"]),
                         (13, 7, 0.03))
        self.assertEqual(run.votes(self.name, self.table), self.expected)
        run.time.sleep.assert_not_called()

    def test_transient_error_then_truncated_reply(self):
        transient = HTTPError("https://example.invalid", 429, "rate limited", {}, None)
        with patch.object(run, "send", side_effect=[transient, self.response("length"), self.response()]) as send:
            records = self.execute()
            self.assertEqual([c.args[1]["max_tokens"] for c in send.call_args_list],
                             [run.CAP, run.CAP, 2 * run.CAP])
        self.assertEqual(records[0], {"http": 429})
        self.assertEqual([r["stop"] for r in records[1:]], ["length", "stop"])
        self.assertEqual(json.loads(self.path.read_text())["attempts"], records)
        self.assertEqual(run.votes(self.name, self.table), self.expected)

    def test_malformed_response_and_timeout_then_recovery(self):
        with patch.object(run, "send", side_effect=[TimeoutError(), self.response(content="{}"), self.response()]):
            records = self.execute()
        self.assertEqual([r["error"] for r in records if "error" in r], ["TimeoutError", "ValueError"])
        self.assertEqual(run.time.sleep.call_args_list, [call(2), call(4)])
        self.assertEqual(run.votes(self.name, self.table), self.expected)

    def test_retry_budget_does_not_cache_failure(self):
        with patch.object(run, "send", side_effect=TimeoutError()) as send:
            with self.assertRaisesRegex(RuntimeError, "Incomplete"):
                self.execute()
            self.assertEqual(send.call_count, 3)
        self.assertFalse(self.path.exists())

    def test_no_retry_on_rejection_wrong_model_or_permanent_error(self):
        for result in (self.response("content_filter"), self.response("safety"), self.response(refusal="blocked"),
                       self.response("unexpected"), self.response() | {"model": "other"},
                       HTTPError("https://example.invalid", 401, "denied", {}, None)):
            with self.subTest(result=type(result)), patch.object(run, "send", side_effect=[result]) as send:
                with self.assertRaises(RuntimeError):
                    self.execute()
                send.assert_called_once()
                run.time.sleep.assert_not_called()
                self.assertFalse(self.path.exists())

    def test_cache_validation_wrong_model_hash_coverage_or_labels(self):
        with patch.object(run, "send", return_value=self.response()):
            self.execute()
        original = json.loads(self.path.read_text())
        for edit in ({"model": "unexpected"}, {"sha256": "wrong"}, {"votes": {}},
                     {"votes": {"example-x": {run.DOM: ["bad"], run.DRV: ["No Material Risk"]}}}):
            self.path.write_text(json.dumps(original | edit))
            with self.assertRaises(ValueError):
                run.votes(self.name, self.table)
        self.path.write_text(json.dumps(original))
        self.path.with_name("other.json").write_text(json.dumps(original))
        with self.assertRaisesRegex(ValueError, "ID mismatch"):
            run.votes(self.name, self.table | {"other": self.job})

    def test_manifest_stores_digest_and_order_not_raw_text(self):
        run.OUT.mkdir()
        (run.OUT / "protocol.md").write_text("test-only")
        run.manifest(self.table)
        path = run.OUT / "requests.json"
        raw = path.read_text()
        self.assertNotIn("private-text", raw)
        doc = json.loads(raw)
        self.assertEqual(doc["jobs"][self.key], dict(ids=self.job[0], sha256=run.api.digest(self.job[1])))
        self.assertEqual(doc["inputs"][run.PROMPT.name], run.lock.digest(run.PROMPT))
        self.assertTrue(all(not options["messages"] for options in doc["options"].values()))

    def test_main_resume_skips_saved_batches(self):
        with patch.object(run, "send", return_value=self.response()):
            self.execute()
        saved = self.path.read_bytes()
        second = (["example-y"], self.job[1].replace("private-text", "another-input"))
        table = self.table | {"train-0-002": second}
        (run.OUT / "protocol.md").write_text("test-only")
        with patch.object(run, "jobs", return_value=table), patch.object(
                run.sys, "argv", ["run.py", self.name, "--run", "--workers", "1"]), patch.object(
                run, "send", return_value=self.response()) as send, patch("builtins.print"):
            run.main()
            send.assert_called_once_with(self.service, run.payload(self.name, second[1]))
        self.assertEqual(saved, self.path.read_bytes())
        self.assertEqual(set(run.votes(self.name, table)), {"example-x", "example-y"})
