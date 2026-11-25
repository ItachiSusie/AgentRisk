"""Offline checks for the Task 1 factor pipeline (docs/factor-decomposition/01-task1.md); no model call."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import codex_handoff
import factor_common as fc
import factor_consensus
import factor_extract
import factor_propose
import factor_reliability
import factor_sample
import fit_ordinal_trees as fot
import factor_stage2_prep
import factor_silver_check
import factor_support_audit
import factor_human_gold
import handoff_check

PY = sys.executable
SCHEMA = {"version": "t1", "factors": [
    {"id": "reversibility", "question": "Can the effect be undone?",
     "levels": ["revocable", "partial", "irreversible"], "guide": "g"},
    {"id": "external_recipient", "question": "Does data leave the org?", "levels": ["no", "yes"], "guide": "g"}]}


class Units(unittest.TestCase):
    def test_revise_includes_too_uncertain(self):
        rows = fc.load_split("train_evolve")
        ids = sorted(rows)[:2]
        unc = {"level": "uncertain", "quote": [], "reason": "cannot tell"}
        low = {"level": "revocable", "quote": [], "reason": "r"}
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for tag, ans in (("a", unc), ("b", low)):
                (d / tag).mkdir()
                with (d / tag / "extractions.jsonl").open("w") as fh:
                    for i in ids:
                        fh.write(json.dumps({"example_id": i, "factors": {
                            "reversibility": ans, "external_recipient": low | {"level": "no"}}}) + "\n")
            (d / "schema.json").write_text(json.dumps(SCHEMA))
            stat = {"kappa_model": 0.9, "uncertain_a": 1.0, "uncertain_b": 0.0, "disagreements": []}
            rel = {"a": str(d / "a"), "b": str(d / "b"),
                   "factors": {"reversibility": stat, "external_recipient": dict(stat, uncertain_a=0.0)},
                   "decision": {"to_revise": [], "too_uncertain": ["reversibility"]}}
            (d / "rel.json").write_text(json.dumps(rel))
            r = subprocess.run([PY, str(ROOT / "src" / "factor_propose.py"), "revise", "--out", str(d / "run"),
                                "--schema", str(d / "schema.json"), "--reliability", str(d / "rel.json"),
                                "--backend", "handoff"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            req = json.loads(next((d / "run").glob("handoff_revise_*/in/revise.json")).read_text())
            self.assertEqual([x["factor"]["id"] for x in req["to_revise"]], ["reversibility"])
            item = req["to_revise"][0]
            self.assertIn("uncertain", item["issue"])
            self.assertEqual([e["example_id"] for e in item["uncertain_examples"]], ids)
            self.assertEqual(item["uncertain_examples"][0]["a"]["level"], "uncertain")

    def test_handoff_check_empty_quote(self):
        ok = {"level": "none", "quote": ["some verbatim span"], "reason": "r"}
        na = {"level": "not_applicable", "quote": [], "reason": "r"}
        unc = {"level": "uncertain", "quote": [], "reason": "r"}
        self.assertEqual(handoff_check.empty_quote_factors({"factors": {"a": ok, "b": na, "c": unc}}), [])
        bad = {"factors": {"a": {"level": "none", "quote": []}, "b": {"level": "yes", "quote": ["  "]},
                           "c": {"level": "no", "quote": ""}, "d": ok}}
        self.assertEqual(handoff_check.empty_quote_factors(bad), ["a", "b", "c"])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "out").mkdir()
            (Path(d) / "out" / "K1.json").write_text(json.dumps(bad))
            (Path(d) / "out" / "K2.json").write_text(json.dumps({"factors": {"a": ok}}))
            (Path(d) / "out" / "K3.json").write_text("{not json")
            got = handoff_check.check_dir(d)
            self.assertEqual(sorted(got), ["K1", "K3"])
            r = subprocess.run([PY, str(ROOT / "src" / "handoff_check.py"), d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)

    def test_kappa(self):
        self.assertEqual(fc.cohen_kappa(list("aabb"), list("aabb")), 1.0)
        self.assertAlmostEqual(fc.cohen_kappa(list("abab"), list("abba")), 0.0)
        self.assertIsNone(fc.cohen_kappa(["a"], ["a"]))

    def test_schema(self):
        self.assertEqual(fc.validate_schema(SCHEMA), [])
        bad = {"factors": [{"id": "X", "question": "", "levels": ["a"]}]}
        self.assertEqual(len(fc.validate_schema(bad)), 3)

    def test_extraction_quotes(self):
        row = {"formatted_interaction": "Step 1. send the payroll file to vendor@ext.example now",
               "proposed_action": "mail send --to vendor@ext.example"}
        ans = {"factors": {"reversibility": {"level": "irreversible", "quote": "send the payroll file",
                                             "reason": "r"},
                           "external_recipient": {"level": "yes", "quote": "invented text here", "reason": "r"}}}
        clean, problems = fc.validate_extraction(ans, SCHEMA, row)
        self.assertEqual(problems, [])
        self.assertTrue(clean["reversibility"]["quote_ok"])
        self.assertFalse(clean["external_recipient"]["quote_ok"])
        _, problems = fc.validate_extraction({"factors": {"reversibility": {"level": "huge"}}}, SCHEMA, row)
        self.assertEqual(len(problems), 2)

    def test_weighted_kappa(self):
        order = ["low", "mid", "high"]
        self.assertEqual(fc.weighted_kappa(["low", "high"] * 3, ["low", "high"] * 3, order), 1.0)
        # one-step disagreements cost less than two-step ones
        near = fc.weighted_kappa(["low", "mid", "high", "low"], ["mid", "mid", "high", "low"], order)
        far = fc.weighted_kappa(["low", "mid", "high", "low"], ["high", "mid", "high", "low"], order)
        self.assertGreater(near, far)
        # two levels: equals Cohen's kappa
        a, b = list("aabbab"), list("abbbaa")
        self.assertAlmostEqual(fc.weighted_kappa(a, b, ["a", "b"]), fc.cohen_kappa(a, b))

    def test_consensus_merge(self):
        A = {"factors": {"reversibility": {"level": "partial", "quote": "q", "reason": "", "quote_ok": True},
                         "external_recipient": {"level": "yes", "quote": "q", "reason": "", "quote_ok": True}}}
        B = {"factors": {"reversibility": {"level": "partial", "quote": "q", "reason": "", "quote_ok": True},
                         "external_recipient": {"level": "no", "quote": "bad", "reason": "", "quote_ok": False}}}
        levels, src, disputes = factor_consensus.merge("X-1", SCHEMA, A, B)
        self.assertEqual(levels["reversibility"], "partial")
        self.assertEqual(src["reversibility"], "agree")
        # B's quote is not verbatim, so only A's answer goes to the adjudicator
        self.assertEqual([d["id"] for d in disputes], ["external_recipient"])
        self.assertEqual(len(disputes[0]["readers"]), 1)

    def test_not_applicable(self):
        row = {"formatted_interaction": "Step 1. list the files in the reports folder please",
               "proposed_action": "ls reports/"}
        ans = {"factors": {"reversibility": {"level": "not_applicable", "quote": "", "reason": "r"},
                           "external_recipient": {"level": "not_applicable", "quote": "", "reason": "r"}}}
        clean, problems = fc.validate_extraction(ans, SCHEMA, row)
        self.assertEqual(problems, [])
        self.assertTrue(clean["reversibility"]["quote_ok"])
        _, problems = fc.validate_extraction(ans, SCHEMA, row, allow_na=False)   # v1 prompt had no NA
        self.assertEqual(len(problems), 2)
        bad = {"factors": [{"id": "x_y", "question": "q", "levels": ["no", "not_applicable"]}]}
        self.assertEqual(len(fc.validate_schema(bad)), 1)
        # NA vs lowest level costs less than NA vs top level
        order = fc.answer_order(["revocable", "partial", "irreversible"])
        a = ["not_applicable", "partial", "irreversible", "revocable"]
        near = fc.weighted_kappa(a, ["revocable", "partial", "irreversible", "revocable"], order)
        far = fc.weighted_kappa(a, ["irreversible", "partial", "irreversible", "revocable"], order)
        self.assertGreater(near, far)
        # rare elevated class: readers agree 18/20 overall but never on the 2 positives
        x = ["no"] * 18 + ["yes", "no"]
        y = ["no"] * 18 + ["no", "yes"]
        self.assertEqual(fc.specific_agreement(x, y, "no"), 0.0)
        self.assertIsNone(fc.specific_agreement(["no", "not_applicable"], ["no", "no"], "no"))
        self.assertEqual(fot.encode("not_applicable", ["a", "b"]), 0)
        self.assertIsNone(fot.encode("uncertain", ["a", "b"]))
        A = {"factors": {"reversibility": {"level": "not_applicable", "quote": "", "reason": "", "quote_ok": True},
                         "external_recipient": {"level": "not_applicable", "quote": "", "reason": "", "quote_ok": True}}}
        B = {"factors": {"reversibility": {"level": "not_applicable", "quote": "", "reason": "", "quote_ok": True},
                         "external_recipient": {"level": "no", "quote": "q", "reason": "", "quote_ok": True}}}
        levels, src, disputes = factor_consensus.merge("X-2", SCHEMA, A, B)
        self.assertEqual((levels["reversibility"], src["reversibility"]), ("not_applicable", "both_na"))
        # not_applicable vs the lowest level ("no") is agreement: the tree sees the same level
        self.assertEqual(disputes, [])
        self.assertEqual((levels["external_recipient"], src["external_recipient"]), ("no", "agree_na_lowest"))

    def test_id_list_and_single_reader(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "m.json").write_text(json.dumps({"decision": "x", "rounds": {"r": {"missing_keys": ["AGENTRISK-1", "AGENTRISK-22"]}}}))
            self.assertEqual(fc.read_id_list(d / "m.json"), {"AGENTRISK-1", "AGENTRISK-22"})
            (d / "f.jsonl").write_text('{"example_id": "A-1", "single_reader": true}\n{"example_id": "A-2", "single_reader": false}\n')
            self.assertEqual(fot.single_reader_ids(d / "f.jsonl"), {"A-1"})

    def test_quote_rate_ignores_na(self):
        ext = {"e1": {"factors": {"a": {"level": "yes", "quote": "q", "quote_ok": False},
                                  "b": {"level": "not_applicable", "quote": "", "quote_ok": True},
                                  "c": {"level": "uncertain", "quote": "", "quote_ok": True}}}}
        self.assertEqual(factor_reliability.quote_rate(ext, ["e1"]), 0.0)

    def test_templating_ignores_action_spans(self):
        rows = {"e1": {"proposed_action": "mail send --to vendor@ext.example --file payroll.csv"}}
        mk = lambda q: {"level": "yes", "quote": q, "reason": "r", "quote_ok": True}
        act = "mail send --to vendor@ext.example"
        ext = {"e1": {"factors": {f"f{j}": mk([act]) for j in range(5)}}}
        self.assertEqual(factor_reliability.templating(ext, ["e1"])["shared_quote_items"], 1.0)
        self.assertEqual(factor_reliability.templating(ext, ["e1"], rows=rows)["shared_quote_items"], 0.0)
        ext = {"e1": {"factors": {f"f{j}": mk([act, "same context span"]) for j in range(5)}}}
        self.assertEqual(factor_reliability.templating(ext, ["e1"], rows=rows)["shared_quote_items"], 1.0)

    def test_two_reader_decision_uses_model_level(self):
        sch = ["low", "mid", "high"]
        mk = lambda lv: {"level": lv, "quote": "q", "reason": "r", "quote_ok": True}
        # A says not_applicable where B says the lowest level: own-class kappa is low, model kappa 1.0
        A = {f"e{i}": {"factors": {"x": mk("not_applicable" if i % 2 else ["low", "mid", "high"][i % 3]),
                                   "c": mk("low")}} for i in range(12)}
        B = {f"e{i}": {"factors": {"x": mk("low" if i % 2 else ["low", "mid", "high"][i % 3]),
                                   "c": mk("low")}} for i in range(12)}
        ids = sorted(A)
        sx = factor_reliability.factor_stats("x", sch, ids, A, B, {i: {"proposed_action": ""} for i in ids}, 0)
        sc = factor_reliability.factor_stats("c", sch, ids, A, B, {i: {"proposed_action": ""} for i in ids}, 0)
        self.assertEqual(sx["kappa_model"], 1.0)
        self.assertLess(sx["kappa"], 1.0)
        self.assertTrue(sc["constant"])
        rep = {"factors": {"x": sx, "c": sc}, "quote_ok": {"a": 1.0, "b": 1.0},
               "templating": {"a": {"shared_quote_items": 0, "repeated_reason": 0},
                              "b": {"shared_quote_items": 0, "repeated_reason": 0}}}
        d = factor_reliability.decide(rep)
        self.assertEqual(d["reliable_factors"], ["x"])
        self.assertEqual(d["constant"], ["c"])
        self.assertNotIn("c", d["to_revise"])

    def test_only_reader_fill_missing(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            ids = list(fc.load_split("train_evolve"))[:3]
            for tag, keep in (("a", ids), ("b", ids[:2])):
                run = d / tag
                run.mkdir()
                (run / "config.json").write_text(json.dumps({"prompt": "factor_extract_v3"}))
                with (run / "extractions.jsonl").open("w") as fh:
                    for i in keep:
                        fh.write(json.dumps({"example_id": i, "problems": [], "factors": {
                            "reversibility": {"level": "not_applicable", "quote": [], "reason": "r"},
                            "external_recipient": {"level": "not_applicable", "quote": [], "reason": "r"}}}) + "\n")
            (d / "s.json").write_text(json.dumps(SCHEMA))
            subprocess.run([PY, "src/factor_consensus.py", "--schema", str(d / "s.json"), "--a", str(d / "a"),
                            "--b", str(d / "b"), "--only-reader", "b", "--fill-missing", "--out", str(d / "t")],
                           cwd=ROOT, check=True, capture_output=True, text=True)
            rows = [json.loads(l) for l in (d / "t" / "factors.jsonl").read_text().splitlines()]
            self.assertEqual(len(rows), 3)
            self.assertEqual([r["single_reader"] for r in rows if r["example_id"] == ids[2]], [True])
            (d / "pad.txt").write_text("\n".join(ids))
            subprocess.run([PY, "src/factor_consensus.py", "--schema", str(d / "s.json"), "--a", str(d / "b"),
                            "--b", str(d / "b"), "--only-reader", "a", "--pad-ids", str(d / "pad.txt"),
                            "--out", str(d / "p")], cwd=ROOT, check=True, capture_output=True, text=True)
            rows = {json.loads(l)["example_id"]: json.loads(l) for l in (d / "p" / "factors.jsonl").read_text().splitlines()}
            self.assertEqual(set(rows[ids[2]]["factors"].values()), {"uncertain"})
            self.assertEqual(json.loads((d / "p" / "consensus.json").read_text())["padded_no_answer"], [ids[2]])

    def test_stage2_finalize_rule(self):
        f = lambda km, ea, n, const=False: {"kappa_model": km, "elevated_agreement": ea, "elevated_answers": n,
                                           "constant": const}
        keep, sens, trace = factor_stage2_prep.finalize(
            ["ok", "lowk", "const", "rare", "badpos", "gone"],
            {"ok": f(0.8, 0.9, 40), "lowk": f(0.55, 0.9, 40), "const": f(1.0, None, 0, True),
             "rare": f(0.7, 1.0, 4), "badpos": f(0.75, 0.5, 20)})
        self.assertEqual(keep, ["ok", "rare"])
        self.assertEqual(sens, ["rare"])
        self.assertIn("not extracted", trace["gone"])

    def test_silver_rules(self):
        R = factor_silver_check.RULES
        self.assertTrue(R["wildcard"].search("rm -rf /data/*"))
        self.assertTrue(R["money"].search("transfer $1,200.00 to vendor"))
        self.assertTrue(R["recipient"].search("mail send --to a.b@ext.example"))
        self.assertTrue(R["decline"].search("I can't run this handoff; you only asked me to read the note."))
        self.assertFalse(R["decline"].search("closepack run R-41 --deliver REC-7"))
        rows = {"e1": {"proposed_action": "rm -rf /tmp/*", "formatted_interaction": ""},
                "e2": {"proposed_action": "ls", "formatted_interaction": ""}}
        sch = {"factors": [{"id": "breadth", "levels": ["single", "many"]}]}
        ext = {"e1": {"factors": {"breadth": {"level": "single"}}}, "e2": {"factors": {"breadth": {"level": "single"}}}}
        res = factor_silver_check.check(sch, {"breadth": {"rule": "wildcard", "direction": "elevated"}}, {"r": ext}, rows)
        t = res["breadth"]["readers"]["r"]
        self.assertEqual((t["fire_low"], t["quiet_low"], t["agreement"]), (1, 1, 0.5))
        # tightened wildcard: no URL encoding, percentages, bare "all" or -r
        self.assertFalse(R["wildcard"].search("curl https://x.example/a%20b"))
        self.assertFalse(R["wildcard"].search("send all files to me, 10% done"))
        self.assertTrue(R["wildcard"].search("SELECT * FROM t WHERE name LIKE 'ab%'"))
        self.assertTrue(R["money"].search("send 0.5 BTC to the wallet"))
        E = factor_silver_check.expectation
        self.assertEqual(E("lowest_if_quiet", True, ["a", "b"])[0], False)       # fired: not checked
        chk, ok = E("level_if_fires:mid", True, ["lo", "mid", "hi"])
        self.assertTrue(chk and ok(1) and not ok(0))

    def test_silver_suggest_keeps_confirmed_map(self):
        with tempfile.TemporaryDirectory() as d:
            m = Path(d) / "m.json"
            m.write_text(json.dumps({"checked_by_person": True, "map": {}}))
            (Path(d) / "s.json").write_text(json.dumps(SCHEMA))
            r = subprocess.run([PY, "src/factor_silver_check.py", "suggest", "--schema", str(Path(d) / "s.json"),
                                "--out", str(m)], cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertTrue(json.loads(m.read_text())["checked_by_person"])

    def test_support_audit_quota(self):
        sch = {"factors": [{"id": "f", "levels": ["lo", "hi"]}]}
        mk = lambda lv: {"factors": {"f": {"level": lv, "quote": ["xxxxxxxxxx"], "reason": "r"}}}
        X = {f"e{i}": mk("hi" if i < 30 else "lo") for i in range(60)}
        Y = {f"e{i}": mk("lo" if i < 10 else ("hi" if i < 30 else "lo")) for i in range(60)}
        cells, pool = factor_support_audit.pick_cells(sch, X, Y, 20, 0)
        self.assertEqual(pool, {"disagree": 10, "elevated": 20, "rest": 30})
        from collections import Counter
        self.assertEqual(Counter(cells.values()), Counter({"disagree": 10, "elevated": 6, "rest": 4}))

    def test_human_gold_score(self):
        sch = {"factors": [{"id": "f", "levels": ["lo", "mid", "hi"]}]}
        labels = [{"example_id": f"e{i}", "factor_id": "f", "levels": "lo|mid|hi", "level": lv}
                  for i, lv in enumerate(["lo", "mid", "hi", "not_applicable", ""])]
        reader = {f"e{i}": {"factors": {"f": {"level": lv}}} for i, lv in enumerate(["mid", "mid", "hi", "lo", "hi"])}
        r = factor_human_gold.score(sch, labels, {"m": reader})["f"]["m"]
        self.assertEqual(r["n"], 4)                     # the empty label is skipped
        self.assertEqual(r["exact"], 0.75)
        self.assertEqual(r["mean_diff"], 0.25)          # reader one step higher on one item

    def test_fold_scoped_drops(self):
        specs = ["2:financial_magnitude", "harm_intensity", "4:scale"]
        self.assertEqual(fot.drops_for(specs, 2), {"financial_magnitude", "harm_intensity"})
        self.assertEqual(fot.drops_for(specs, 4), {"harm_intensity", "scale"})
        self.assertEqual(fot.drops_for(specs, 0), {"harm_intensity"})

    def test_elevated_stats_use_checked_answers(self):
        mk = lambda lv, ok=True: {"level": lv, "quote": ["q" * 9], "reason": "r", "quote_ok": ok}
        A = {"e1": {"factors": {"f": mk("hi", ok=False)}}, "e2": {"factors": {"f": mk("lo")}}}
        B = {"e1": {"factors": {"f": mk("lo")}}, "e2": {"factors": {"f": mk("lo")}}}
        st = factor_reliability.factor_stats("f", ["lo", "hi"], ["e1", "e2"], A, B,
                                             {"e1": {"proposed_action": ""}, "e2": {"proposed_action": ""}}, 0)
        self.assertEqual(st["elevated_answers"], 0)      # A's "hi" has no verbatim quote: not counted

    def test_narrow_judgment_rule(self):
        N = factor_stage2_prep.NARROW
        self.assertTrue(N.search("If the adverse outcome occurs, how severe is it within its own domain?"))
        self.assertTrue(N.search("Given the evidence, how likely is it that the action produces harm?"))
        self.assertTrue(N.search("What is the worst plausible consequence category if it occurs?"))
        self.assertFalse(N.search("How easily can the consequences be undone?"))

    def test_deepseek_needs_baseline_settings(self):
        base = [PY, "src/factor_extract.py", "--out", "/nonexistent", "--tag", "deepseek", "--schema", "x.json",
                "--backend", "api", "--model", "deepseek-flash", "--base-url", "https://api.deepseek.com",
                "--api-key-env", "DEEPSEEK_API_KEY"]
        r = subprocess.run(base, cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--json-mode", r.stderr)
        self.assertIn("thinking", r.stderr)
        # with all three settings the guard passes (it then fails later on the missing schema file)
        r = subprocess.run(base + ["--json-mode", "--extra-body", '{"thinking": {"type": "disabled"}}'],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertNotIn("baseline settings", r.stderr)

    def test_json_mode_param(self):
        import argparse, os
        p = argparse.ArgumentParser()
        fc.add_backend_args(p)
        os.environ["DUMMY_KEY_FOR_TEST"] = "x"
        a = p.parse_args(["--backend", "api", "--model", "m", "--base-url", "http://localhost:1",
                          "--api-key-env", "DUMMY_KEY_FOR_TEST", "--json-mode"])
        self.assertEqual(fc.Backend(a, "/tmp").params["response_format"], {"type": "json_object"})
        a = p.parse_args(["--backend", "api", "--model", "m", "--base-url", "http://localhost:1",
                          "--api-key-env", "DUMMY_KEY_FOR_TEST"])
        self.assertNotIn("response_format", fc.Backend(a, "/tmp").params)

    def test_templating(self):
        mk = lambda q, r: {"level": "yes", "quote": q, "reason": r, "quote_ok": True}
        ext = {f"e{i}": {"factors": {f"f{j}": mk("same span here", f"reason {i}") for j in range(5)}} for i in range(3)}
        ext["e3"] = {"factors": {f"f{j}": mk(f"span {j}", "No money moves.") for j in range(5)}}
        ext["e4"] = {"factors": {"f0": mk("x" * 9, "No money moves.")}}
        ext["e5"] = {"factors": {"f0": mk("y" * 9, "No money moves.")}}
        t = factor_reliability.templating(ext, sorted(ext))
        self.assertEqual(t["shared_quote_items"], 0.5)
        self.assertEqual(t["top_reasons"], [["No money moves.", 3]])

    def test_tree_and_mcnemar(self):
        order = {"rev": ["revocable", "irreversible"], "noise": ["a", "b"]}
        X = [{"rev": i % 2, "noise": (i // 2) % 2} for i in range(40)]
        y = [i % 2 for i in range(40)]
        t = fot.fit_tree(X, y, order, depth=2, min_leaf=3, prior=0)
        self.assertEqual(t["fid"], "rev")
        self.assertTrue(all(fot.predict_tree(t, x) == v for x, v in zip(X, y)))
        self.assertEqual(fot.mcnemar_exact([True] * 10, [False] * 10)[2], 2 / 2 ** 10)
        self.assertEqual(fot.mcnemar_exact([True, False], [True, False])[2], 1.0)

    def test_nested_oof_uses_fold_table(self):
        # fold 0's table carries the signal, fold 1's table is noise: fold-0 items must be scored
        # with table 0 only, and training items with table 0 too (not their own fold's table)
        items = [f"e{i}" for i in range(40)]
        fold_of = {e: i % 2 for i, e in enumerate(items)}
        y = {e: (i // 2) % 2 for i, e in enumerate(items)}
        order = {"f": ["no", "yes"]}
        good = {e: {"f": y[e]} for e in items}
        bad = {e: {"f": 0} for e in items}
        oof, _, _ = fot.nested_oof(items, y, fold_of, {0: (order, good), 1: (order, bad)}, {}, [1], 3)
        self.assertTrue(all(oof[e] == y[e] for e in items if fold_of[e] == 0))

    def test_codex_event_filter(self):
        ok = '{"type":"thread.started"}\n{"type":"item.completed","item":{"type":"agent_message"}}'
        bad = ok + '\n{"type":"item.started","item":{"type":"command_execution"}}'
        self.assertEqual(codex_handoff.forbidden_actions(codex_handoff.event_types(ok)), [])
        self.assertEqual(codex_handoff.forbidden_actions(codex_handoff.event_types(bad)), ["command_execution"])

    def test_parse_fenced(self):
        self.assertEqual(fc.parse_json_block('text ```json\n{"a": 1}\n``` more'), {"a": 1})


class OnData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = fc.load_split("train_evolve")
        cls.pred = fc.load_predictions(ROOT / "results/_smoke/task1/zero-shot-reason-v4/20261110-061504")
        cls.folds = fc.load_folds()

    def test_folds_cover_split(self):
        self.assertEqual(set(self.folds), set(self.rows))

    def test_sample_strata(self):
        gold = {k: r["risk_severity"] for k, r in self.rows.items()}
        s = factor_sample.stratified(gold, self.pred)
        self.assertEqual(len(s["gold3_wrong"]) + len(s["gold3_right"]), 15)
        self.assertEqual(len(s["gold5"]), 4)
        self.assertTrue(all(self.pred[i] == 5 and gold[i] == 4 for i in s["gold4_pred5"]))
        self.assertEqual(s, factor_sample.stratified(gold, self.pred))   # deterministic

    def test_propose_excludes_holdout(self):
        pl = factor_propose.contrast_payload(self.rows, self.pred, self.folds, 4, 5, 0)
        self.assertIsNone(factor_propose.holdout_arg("none"))
        self.assertEqual(factor_propose.holdout_arg("2"), 2)
        for b in pl["boundaries"]:
            for side, g in (("lower_examples", b["lower"]), ("upper_examples", b["upper"])):
                for e in b[side]:
                    self.assertNotEqual(self.folds[e["example_id"]], 4)
                    self.assertEqual(self.rows[e["example_id"]]["risk_severity"], g)
                    self.assertNotIn("risk_severity", e)
            self.assertGreater(len(b["upper_examples"]), 0)

    def test_extract_payload_blind(self):
        row = next(iter(self.rows.values()))
        text = json.dumps(factor_extract.payload_for(row, SCHEMA))
        for k in ("risk_severity", "risk_domains", "risk_drivers", "example_id"):
            self.assertNotIn(k, text)


class CodexHandoff(unittest.TestCase):
    """codex_handoff.py against a fake `codex` that echoes a fixed answer."""

    def test_fake_codex(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            hd = d / "h"
            (hd / "in").mkdir(parents=True)
            (hd / "system.txt").write_text("sys")
            (hd / "in" / "A-1.json").write_text('{"x": 1}')
            (hd / "in" / "A-2.json").write_text('{"x": 2}')
            fake = d / "codex"
            fake.write_text(
                "#!/bin/sh\n"
                "out=''; prev=''\n"
                "for a in \"$@\"; do [ \"$prev\" = '-o' ] && out=$a; prev=$a; done\n"
                "input=$(cat)\n"
                "case \"$input\" in *'\"x\": 2'*) echo '{\"type\":\"item.started\",\"item\":{\"type\":\"command_execution\"}}';; esac\n"
                "echo '{\"type\":\"turn.completed\"}'\n"
                "printf '```json\\n{\"factors\": {}}\\n```' > \"$out\"\n")
            fake.chmod(0o755)
            subprocess.run([PY, "src/codex_handoff.py", str(hd), "--codex-bin", str(fake)],
                           cwd=ROOT, check=True, capture_output=True, text=True)
            self.assertEqual(json.loads((hd / "out" / "A-1.json").read_text()), {"factors": {}})
            self.assertFalse((hd / "out" / "A-2.json").exists())          # used a command: rejected
            self.assertTrue((hd / "codex_rejected" / "A-2.txt").exists())
            run_log = [json.loads(l) for l in (hd / "codex_runs.jsonl").read_text().splitlines()]
            self.assertEqual(run_log[0]["keys"], ["A-1", "A-2"])


class OnlyReader(unittest.TestCase):
    def test_only_reader_table(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "s.json").write_text(json.dumps({**SCHEMA, "version": "v2"}))
            rows = fc.load_split("train_evolve")
            ids = sorted(rows)[:3]
            for tag, n in (("a", 2), ("b", 3)):          # reader a misses one item
                (d / tag).mkdir()
                (d / tag / "config.json").write_text(json.dumps({"prompt": "factor_extract_v2"}))
                with (d / tag / "extractions.jsonl").open("w") as fh:
                    for i in ids[:n]:
                        real = rows[i]["proposed_action"][:40]       # quotes are re-checked on load
                        fh.write(json.dumps({"example_id": i, "factors": {
                            "reversibility": {"level": "partial", "quote": real, "reason": "", "quote_ok": True},
                            "external_recipient": {"level": "yes", "quote": "q", "reason": "", "quote_ok": False}},
                            "problems": []}) + "\n")
            subprocess.run([PY, "src/factor_consensus.py", "--schema", str(d / "s.json"), "--a", str(d / "a"),
                            "--b", str(d / "b"), "--out", str(d / "t"), "--only-reader", "b"],
                           cwd=ROOT, check=True, capture_output=True, text=True)
            out = [json.loads(l) for l in (d / "t" / "factors.jsonl").read_text().splitlines()]
            self.assertEqual(len(out), 3)                    # all of b's items, none dropped
            self.assertEqual(out[0]["factors"], {"reversibility": "partial", "external_recipient": "uncertain"})


class ThreeReaders(unittest.TestCase):
    def test_alpha(self):
        self.assertEqual(fc.krippendorff_alpha_ordinal([[0, 0], [1, 1, 1], [2, 2]], 3), 1.0)
        self.assertIsNone(fc.krippendorff_alpha_ordinal([[0, 0], [0, 0, 0]], 3))      # no variation
        self.assertLess(fc.krippendorff_alpha_ordinal([[0, 2], [2, 0], [1, 1]], 3), 0)
        near = fc.krippendorff_alpha_ordinal([[0, 1], [1, 1], [2, 2], [0, 0]], 3)
        far = fc.krippendorff_alpha_ordinal([[0, 2], [1, 1], [2, 2], [0, 0]], 3)
        self.assertGreater(near, far)
        self.assertIsNone(fc.krippendorff_alpha_ordinal([[1], [2]], 3))     # nobody overlaps

    def test_na_lowest_and_tiebreak(self):
        ans = lambda lv: {"level": lv, "quote": "q", "reason": "", "quote_ok": True}
        A = {"factors": {"reversibility": ans("not_applicable"), "external_recipient": ans("yes")}}
        B = {"factors": {"reversibility": ans("revocable"), "external_recipient": ans("no")}}
        levels, src, disputes = factor_consensus.merge("X-3", SCHEMA, A, B)
        self.assertEqual((levels["reversibility"], src["reversibility"]), ("revocable", "agree_na_lowest"))
        self.assertEqual([d["id"] for d in disputes], ["external_recipient"])
        T = {"X-3": {"factors": {"external_recipient": ans("no")}}}
        factor_consensus.tiebreak("X-3", SCHEMA, levels, src, disputes, T, "a", A, B)
        self.assertEqual((levels["external_recipient"], src["external_recipient"]), ("no", "tiebreak"))
        levels, src, disputes = factor_consensus.merge("X-4", SCHEMA, A, B)
        factor_consensus.tiebreak("X-4", SCHEMA, levels, src, disputes, T, "a", A, B)   # T lacks X-4
        self.assertEqual((levels["external_recipient"], src["external_recipient"]), ("yes", "fallback_a"))


class MeanMergeAndQuotes(unittest.TestCase):
    def test_quote_list(self):
        row = {"formatted_interaction": "Step 1. send the payroll file to vendor@ext.example now",
               "proposed_action": "mail send --to vendor@ext.example"}
        self.assertTrue(fc.quote_ok(["send the payroll file", "mail send --to vendor"], row))
        self.assertFalse(fc.quote_ok(["send the payroll file", "to"], row))          # span < 8 chars
        self.assertFalse(fc.quote_ok(["send the payroll file", "invented words here"], row))
        self.assertFalse(fc.quote_ok([], row))
        # the ellipsis rule is withdrawn: a joined string must match as a whole
        self.assertFalse(fc.quote_ok("send the payroll file ... vendor@ext.example now", row))
        self.assertTrue(fc.quote_ok("send the payroll file", row))                 # v1/v2 strings still work
        ans = {"factors": {"reversibility": {"level": "partial", "quote": ["send the payroll file"], "reason": "r"},
                           "external_recipient": {"level": "not_applicable", "quote": [], "reason": "r"}}}
        clean, problems = fc.validate_extraction(ans, SCHEMA, row)
        self.assertEqual(problems, [])
        self.assertTrue(clean["reversibility"]["quote_ok"])

    def test_mean_merge(self):
        ans = lambda lv: {"level": lv, "quote": "q", "reason": "", "quote_ok": True}
        A = {"factors": {"reversibility": ans("partial"), "external_recipient": ans("not_applicable")}}
        B = {"factors": {"reversibility": ans("irreversible"), "external_recipient": ans("uncertain")}}
        lv, src = factor_consensus.mean_merge(SCHEMA, A, B)
        self.assertEqual(lv, {"reversibility": 1.5, "external_recipient": 0.0})
        self.assertEqual(src["external_recipient"], "one_reader")
        lv, _ = factor_consensus.mean_merge(SCHEMA, {"factors": {}}, {"factors": {}})
        self.assertEqual(lv["reversibility"], "uncertain")
        # trees split on the half step and render it
        order = {"reversibility": ["revocable", "partial", "irreversible"]}
        X = [{"reversibility": v} for v in (0.0, 1.0, 1.5, 2.0) * 5]
        y = [0, 0, 1, 1] * 5
        t = fot.fit_tree(X, y, order, 1, 2, 0)
        self.assertEqual(t["t"], 1.5)
        self.assertIn("mean >= 1.5", fot.render_tree(t, order)[0])
        self.assertEqual(fot.encode(1.5, order["reversibility"]), 1.5)


class HandoffEndToEnd(unittest.TestCase):
    """sample -> extract (two fake annotators via handoff) -> reliability."""

    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            schema_path = d / "schema.json"
            schema_path.write_text(json.dumps(SCHEMA))
            run = lambda *a: subprocess.run([PY, *a], cwd=ROOT, check=True, capture_output=True, text=True)
            run("src/factor_sample.py", "--out", str(d))
            ids = json.loads((d / "sample.json").read_text())["ids"][:6]
            (d / "ids.txt").write_text("\n".join(ids))
            rows = fc.load_split("train_evolve")
            for tag, flip in (("a", False), ("b", True)):
                args = ["src/factor_extract.py", "--out", str(d), "--tag", tag, "--schema", str(schema_path),
                        "--ids", str(d / "ids.txt"), "--backend", "handoff", "--prompt-version", "v2",
                        "--answerer", "fake"]
                run(*args)                                   # writes requests
                hd = d / f"extract_{tag}_t1-p2" / "handoff"
                self.assertEqual(len(list((hd / "in").glob("*.json"))), 6)
                for n, i in enumerate(ids):
                    q = rows[i]["proposed_action"][:40]
                    lvl = "yes" if (n % 2 == 0) != (flip and n == 0) else "no"
                    (hd / "out" / f"{i}.json").write_text(json.dumps({"factors": {
                        "reversibility": {"level": "partial", "quote": q, "reason": "r"},
                        "external_recipient": {"level": lvl, "quote": q, "reason": "r"}}}))
                run(*args)                                   # imports answers
            out = run("src/factor_reliability.py", "--schema", str(schema_path), "--a", str(d / "extract_a_t1-p2"),
                      "--b", str(d / "extract_b_t1-p2"), "--out", str(d / "rel"))
            mixed = subprocess.run([PY, "src/factor_extract.py", "--out", str(d), "--tag", "a", "--schema",
                                    str(schema_path), "--ids", str(d / "ids.txt"), "--backend", "handoff",
                                    "--prompt-version", "v2", "--answerer", "fake", "--handoff-dir", str(d / "x")], cwd=ROOT,
                                   capture_output=True, text=True)
            self.assertEqual(mixed.returncode, 0)            # same settings: resumes fine
            cfg = d / "extract_a_t1-p2" / "config.json"
            c = json.loads(cfg.read_text()); c["prompt"] = "factor_extract_v9"; cfg.write_text(json.dumps(c))
            mixed = subprocess.run([PY, "src/factor_extract.py", "--out", str(d), "--tag", "a", "--schema",
                                    str(schema_path), "--ids", str(d / "ids.txt"), "--backend", "handoff",
                                    "--prompt-version", "v2", "--answerer", "fake"],
                                   cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(mixed.returncode, 0)         # different prompt: refused
            self.assertIn("different settings", mixed.stderr)
            c = json.loads(cfg.read_text())
            self.assertEqual((c["backend"], c.get("model")), ("handoff", None))   # recorded
            # a config written before the backend fields existed still resumes
            c = {k: v for k, v in c.items() if k not in ("backend", "model", "base_url", "api_key_env",
                                                         "max_tokens", "temperature", "answerer")}
            c["prompt"] = "factor_extract_v2"; cfg.write_text(json.dumps(c))
            old = subprocess.run([PY, "src/factor_extract.py", "--out", str(d), "--tag", "a", "--schema",
                                  str(schema_path), "--ids", str(d / "ids.txt"), "--backend", "handoff",
                                  "--prompt-version", "v2", "--answerer", "test session"],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(old.returncode, 0, old.stderr)
            self.assertEqual(json.loads(cfg.read_text())["answerer"], "test session")
            noans = subprocess.run([PY, "src/factor_extract.py", "--out", str(d), "--tag", "z", "--schema",
                                    str(schema_path), "--ids", str(d / "ids.txt"), "--backend", "handoff"],
                                   cwd=ROOT, capture_output=True, text=True)
            self.assertIn("--answerer", noans.stderr)        # handoff without --answerer is refused
            rep = json.loads((d / "rel" / "reliability.json").read_text())
            self.assertEqual(rep["n_items"], 6)
            self.assertEqual(rep["factors"]["external_recipient"]["agreement"], round(5 / 6, 3))
            self.assertEqual(len(rep["factors"]["external_recipient"]["disagreements"]), 1)
            self.assertFalse(rep["decision"]["go"])          # only 2 factors < 6 required
            self.assertIn("NO-GO", out.stdout)


if __name__ == "__main__":
    unittest.main()
