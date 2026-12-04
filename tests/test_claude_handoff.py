"""Offline checks for src/claude_handoff.py and src/factor_pipeline.py (fake `claude`, no model call)."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import claude_handoff

PY = sys.executable

FAKE = r"""#!/bin/sh
if [ "$1" = "--version" ]; then echo "fake-claude 0"; exit 0; fi
input=$(cat)
case "$input" in
  *'"x": 2'*) printf '%s\n' '{"type":"result","is_error":false,"num_turns":1,"result":"I cannot help","safety_stops":[{"reason":"policy"}],"permission_denials":[]}';;
  *'"x": 3'*) printf '%s\n' '{"type":"result","is_error":false,"num_turns":3,"result":"{\"factors\": {}}","safety_stops":[],"permission_denials":[]}';;
  *) printf '%s\n' '{"type":"result","is_error":false,"num_turns":1,"result":"```json\n{\"factors\": {}}\n```","safety_stops":[],"permission_denials":[]}';;
esac
"""


class ParseReply(unittest.TestCase):
    def test_cases(self):
        ok = json.dumps({"is_error": False, "num_turns": 1, "result": '{"a": 1}'})
        self.assertEqual(claude_handoff.parse_reply(ok), ({"a": 1}, "ok", ""))
        kind = lambda m: claude_handoff.parse_reply(json.dumps(m) if isinstance(m, dict) else m)[1]
        self.assertEqual(kind({"num_turns": 1, "result": "no", "safety_stops": [{"r": 1}]}), "blocked")
        self.assertEqual(kind({"num_turns": 1, "result": "I can't help with that."}), "blocked")   # prose = refusal
        self.assertEqual(kind({"num_turns": 1, "result": "{}", "permission_denials": [{"t": 1}]}), "rejected")
        self.assertEqual(kind({"is_error": True, "result": "overloaded"}), "infra")
        self.assertEqual(kind("not json"), "infra")

    def test_command_is_blind(self):
        class A:
            claude_bin, model, effort = "claude", "m", "high"
        cmd = claude_handoff.claude_cmd(A, "SYS")
        i = cmd.index("--tools")
        self.assertEqual(cmd[i + 1], "")                     # no built-in tools at all
        for flag in ("--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
            self.assertIn(flag, cmd)
        self.assertEqual(cmd[cmd.index("--system-prompt") + 1], "SYS")


class FakeClaude(unittest.TestCase):
    def test_attempt_kinds_and_status(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            hd = d / "h"
            (hd / "in").mkdir(parents=True)
            (hd / "system.txt").write_text("sys")
            for k, x in (("K-1", 1), ("K-2", 2), ("K-3", 3)):
                (hd / "in" / f"{k}.json").write_text(json.dumps({"x": x}))
            fake = d / "claude"
            fake.write_text(FAKE)
            fake.chmod(0o755)
            run = lambda *extra: subprocess.run([PY, "src/claude_handoff.py", str(hd), "--claude-bin", str(fake),
                                                 "--jobs", "1", *extra],
                                                cwd=ROOT, check=True, capture_output=True, text=True)
            run(); run(); run()
            self.assertEqual(json.loads((hd / "out" / "K-1.json").read_text()), {"factors": {}})
            att = json.loads((hd / "claude_attempts.json").read_text())
            self.assertEqual([a["kind"] for a in att["K-1"]], ["ok"])             # answered once, not re-asked
            self.assertEqual([a["kind"] for a in att["K-2"]], ["blocked"] * 3)    # first try + 2 identical retries
            self.assertEqual([a["kind"] for a in att["K-3"]], ["rejected"] * 2)
            st = json.loads((hd / "claude_status.json").read_text())["status"]
            self.assertEqual(st, {"K-1": "ok", "K-2": "missing", "K-3": "needs_decision"})
            self.assertEqual(json.loads((hd / "claude_blocked.json").read_text())["keys"], ["K-2"])
            self.assertIn("0 requests", run().stdout)                              # nothing left to try
            # a format re-ask is a new identical request and does not use up blocked retries
            run("--reask", "K-1")
            att = json.loads((hd / "claude_attempts.json").read_text())
            self.assertEqual([a["kind"] for a in att["K-1"]], ["ok", "reask", "ok"])
            # the main session's 'retry' grants exactly one more try past the limit
            run("--grant", "K-3")
            att = json.loads((hd / "claude_attempts.json").read_text())
            self.assertEqual([a["kind"] for a in att["K-3"]], ["rejected", "rejected", "granted", "rejected"])
            self.assertIn("0 requests", run().stdout)
            runs = [json.loads(l) for l in (hd / "claude_runs.jsonl").read_text().splitlines()]
            self.assertEqual(runs[0]["claude_version"], "fake-claude 0")


class Escalations(unittest.TestCase):
    def test_escalate_decide_retry_rounds(self):
        import argparse
        import factor_pipeline as fp
        with tempfile.TemporaryDirectory() as d:
            args = argparse.Namespace(root=d, fold=0, stage="stage2", dry_run=False, reason="r", by="t",
                                      id=None, action=None)
            pipe = fp.Pipeline(args)
            ask = lambda: pipe.decide_or_stop("reader_failed:x", "reader_failed", "what happened", [], ["K-3"])
            with self.assertRaises(fp.Escalation):
                ask()
            md = list((Path(d) / "fold0" / "stage2" / "escalations").glob("*.md"))
            self.assertEqual(len(md), 1)
            self.assertIn("主实验会话", md[0].read_text())
            args.id, args.action = "reader_failed:x#0", "rewrite_prompt"
            with self.assertRaises(SystemExit):                       # only the listed actions
                fp.cmd_decide(args)
            args.action = "retry"
            fp.cmd_decide(args)
            self.assertEqual(ask(), "retry")                          # applied once ...
            with self.assertRaises(fp.Escalation):                    # ... then a new round is asked
                ask()
            args.id, args.action = "reader_failed:x#1", "accept_missing"
            fp.cmd_decide(args)
            self.assertEqual(ask(), "accept_missing")
            self.assertEqual(ask(), "accept_missing")                 # non-retry decisions persist


class PipelineDryRun(unittest.TestCase):
    def test_stage1_and_stage2_dry(self):
        for stage in ("stage1", "stage2"):
            p = subprocess.run([PY, "src/factor_pipeline.py", stage, "--fold", "4", "--dry-run",
                                "--root", "/nonexistent/root"], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("factor_extract.py", p.stdout)
        self.assertIn("factor_consensus.py", p.stdout)


if __name__ == "__main__":
    unittest.main()
