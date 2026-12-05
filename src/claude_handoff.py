"""Answer a handoff directory with headless Claude Code (`claude -p`), one fresh session per request.

Replaces "open a new Claude Code window and let sub-agents answer in/*.json". Every factor_* script
with --backend handoff writes <dir>/system.txt and <dir>/in/<key>.json and waits for
<dir>/out/<key>.json; this fills out/ by calling `claude -p` once per pending key, then you (or
src/factor_pipeline.py) rerun the original command to import.

    .venv/bin/python src/claude_handoff.py <handoff dir> [--model claude-opus-5-5] [--effort high]
        [--jobs 3] [--limit 3] [--reask KEY,KEY]

Blind and memoryless by construction (docs/factor-decomposition/01-task1.md §3.5):
- one `claude -p` process per key, --no-session-persistence: every call, retries included, is a
  new session with no memory of earlier attempts or other items. A retry never tells the model
  what went wrong: it is the identical request (the design allows only identical retries);
- --tools "" (no tools at all), --strict-mcp-config, --disable-slash-commands, empty temp working
  dir: the model sees system.txt and the request and nothing else (no data/, no gold labels);
- --system-prompt replaces Claude Code's default system prompt with system.txt;
- this script, not the model, writes out/<key>.json, and only after the whole reply parsed: no
  partial files after an interrupted answer, no answer under the wrong key.

Every attempt is classified and logged in <dir>/claude_attempts.json (key -> list of outcomes):
  ok        parsed JSON answer, written to out/
  blocked   safety stop / refusal / reply without JSON. Design rule: at most 2 identical retries
            (3 tries in all, --max-blocked), then the key is final "missing" (stage 2: Codex alone)
  infra     CLI error, non-zero exit, timeout, unreadable output: nothing was answered, so this
            is not a design retry; up to --max-infra tries, then "needs_decision"
  rejected  the reply used a tool or ran more than one turn; up to 2 tries, then "needs_decision"
  reask     a format re-ask asked by the pipeline (--reask): the out file is removed and the
            identical request sent again in a new session; does not count as a blocked retry
The per-key final state goes to <dir>/claude_status.json: ok / pending / missing / needs_decision.
"needs_decision" is never resolved here: factor_pipeline.py turns it into an escalation for the
main experiment session (which has the context) and acts on the decision it writes back.
"""
import argparse
import json
import shutil
import subprocess
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from factor_common import parse_json_block, read_json, write_json

FOOTER = ("\n\n---\nINPUT (JSON):\n{payload}\n\n---\nAnswer from the text above only. "
          "Reply with the JSON object only, no prose and no code fence.")
LIMITS = {"blocked": 3, "infra": 3, "rejected": 2}


def claude_cmd(args, system):
    cmd = [args.claude_bin, "-p", "--output-format", "json", "--no-session-persistence",
           "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
           "--system-prompt", system]
    if args.model:
        cmd += ["--model", args.model]
    if args.effort:
        cmd += ["--effort", args.effort]
    return cmd


def parse_reply(stdout):
    """-> (answer or None, kind, detail). stdout is `claude -p --output-format json`."""
    try:
        meta = json.loads(stdout)
    except json.JSONDecodeError:
        return None, "infra", "unreadable CLI output"
    if meta.get("safety_stops") or meta.get("stop_reason") == "refusal":
        return None, "blocked", str(meta.get("safety_stops") or meta.get("stop_reason"))[:160]
    if meta.get("is_error"):
        return None, "infra", str(meta.get("result") or meta.get("subtype"))[:160]
    if meta.get("permission_denials") or (meta.get("num_turns") or 1) > 1:
        return None, "rejected", f"tool use / {meta.get('num_turns')} turns"
    try:
        return parse_json_block(meta.get("result") or ""), "ok", ""
    except (ValueError, json.JSONDecodeError):
        # a reply in prose is how a refusal usually looks: treated as blocked (identical retries)
        return None, "blocked", f"no JSON: {str(meta.get('result'))[:160]}"


def run_one(key, args, hd, cmd):
    payload = (hd / "in" / f"{key}.json").read_text(encoding="utf-8")
    logs = hd / "claude_logs"
    logs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="claude_blind_") as work:
        try:
            proc = subprocess.run(cmd, input=FOOTER.format(payload=payload).lstrip(), cwd=work,
                                  capture_output=True, text=True, timeout=args.timeout)
        except subprocess.TimeoutExpired:
            return "infra", "timeout"
    n = len(list(logs.glob(f"{key}.*.json")))
    (logs / f"{key}.{n}.json").write_text(proc.stdout, encoding="utf-8")
    if proc.returncode != 0 and not proc.stdout.strip():
        (logs / f"{key}.{n}.stderr.txt").write_text(proc.stderr, encoding="utf-8")
        return "infra", f"claude exit {proc.returncode}"
    ans, kind, detail = parse_reply(proc.stdout)
    if ans is not None:
        write_json(hd / "out" / f"{key}.json", ans)
    return kind, detail


def load_attempts(path):
    att = read_json(path) if path.exists() else {}
    # older files stored a bare count
    return {k: (v if isinstance(v, list) else [{"kind": "unknown"}] * int(v)) for k, v in att.items()}


def key_state(key, hist, hd, limits):
    if (hd / "out" / f"{key}.json").exists():
        return "ok"
    count = lambda kind: sum(a["kind"] == kind for a in hist)
    if count("blocked") >= limits["blocked"]:
        return "missing"
    if count("infra") >= limits["infra"] or count("rejected") >= limits["rejected"]:
        return "needs_decision"
    return "pending"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("handoff_dir")
    p.add_argument("--model", default="claude-opus-5-5")
    p.add_argument("--effort", default="high", help="fixed per study (fold1 onwards: high)")
    p.add_argument("--claude-bin", default="claude")
    p.add_argument("--jobs", type=int, default=3)
    p.add_argument("--limit", type=int, help="answer at most N pending keys (try a few first)")
    p.add_argument("--reask", help="comma-separated keys: drop their out files and ask again (format re-ask)")
    p.add_argument("--grant", help="comma-separated keys: one more try past the infra/rejected limit "
                                   "(only when the main session decided 'retry')")
    p.add_argument("--max-blocked", type=int, default=LIMITS["blocked"])
    p.add_argument("--max-infra", type=int, default=LIMITS["infra"])
    p.add_argument("--timeout", type=int, default=1800)
    args = p.parse_args()

    hd = Path(args.handoff_dir)
    if not shutil.which(args.claude_bin) and not Path(args.claude_bin).exists():
        raise SystemExit(f"{args.claude_bin} not found")
    system = (hd / "system.txt").read_text(encoding="utf-8")
    (hd / "out").mkdir(exist_ok=True)
    limits = {**LIMITS, "blocked": args.max_blocked, "infra": args.max_infra}
    att_path = hd / "claude_attempts.json"
    attempts = load_attempts(att_path)
    keys = sorted(f.stem for f in (hd / "in").glob("*.json"))
    for k in (args.reask.split(",") if args.reask else []):
        (hd / "out" / f"{k}.json").unlink(missing_ok=True)
        attempts.setdefault(k, []).append({"kind": "reask", "detail": "format re-ask, identical request"})
    for k in (args.grant.split(",") if args.grant else []):
        attempts.setdefault(k, []).append({"kind": "granted", "detail": "main session decided: retry"})
    granted = set(args.grant.split(",")) if args.grant else set()

    def runnable(k):
        st = key_state(k, attempts.get(k, []), hd, limits)
        return st == "pending" or (k in granted and st == "needs_decision")
    todo = [k for k in keys if runnable(k)]
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} requests to answer in {hd}")
    if todo:
        try:
            ver = subprocess.run([args.claude_bin, "--version"], capture_output=True, text=True,
                                 stdin=subprocess.DEVNULL, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            ver = None
        with (hd / "claude_runs.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"claude_version": ver, "model": args.model, "effort": args.effort,
                                 "keys": todo}, ensure_ascii=False) + "\n")
    cmd = claude_cmd(args, system)
    lock = threading.Lock()

    def work(k):
        kind, detail = run_one(k, args, hd, cmd)
        with lock:
            attempts.setdefault(k, []).append({"kind": kind, "detail": detail})
            write_json(att_path, attempts)
        print(f"  {k}: {kind}{' - ' + detail if detail else ''} (try {len(attempts[k])})", flush=True)

    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        list(ex.map(work, todo))
    # granted keys get exactly one extra try: close the grant so they do not loop
    status = {k: key_state(k, [a for a in attempts.get(k, []) if a["kind"] != "granted"], hd, limits)
              for k in keys}
    write_json(hd / "claude_status.json", {"limits": limits, "status": status})
    write_json(hd / "claude_blocked.json", {"max_blocked": limits["blocked"],
                                            "keys": sorted(k for k, s in status.items() if s == "missing")})
    by = {}
    for k, s in status.items():
        by.setdefault(s, []).append(k)
    print("status: " + ", ".join(f"{s} {len(v)}" for s, v in sorted(by.items())))


if __name__ == "__main__":
    main()
