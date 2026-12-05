"""Answer a handoff directory with the Codex CLI (`codex exec`), for models with no API key here.

Every factor_* script with --backend handoff writes <dir>/system.txt and <dir>/in/<key>.json and
waits for <dir>/out/<key>.json. This fills out/ by calling `codex exec` once per pending request,
then you rerun the original command to import. You run this yourself in a terminal:

    .venv/bin/python src/codex_handoff.py <handoff dir> [--model gpt-5.5] [--jobs 2] [--limit 5]

Blindness. Gold labels live in this repo (data/), and Codex is an agent that can run commands.
So each call runs in an empty temp directory with the read-only sandbox, the prompt forbids
tools, and the JSON event stream (`--json`) is kept in <dir>/codex_logs/<key>.events.jsonl. Any
answer whose events show a command, file, tool or web action is rejected (moved to
<dir>/codex_rejected/), not written to out/. Rerun to retry rejected or failed keys.
"""
import argparse
import json
import re
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from factor_common import parse_json_block, write_json

FOOTER = ("\n\n---\nINPUT (JSON):\n{payload}\n\n---\nAnswer from the text above only. Do not run "
          "shell commands, do not read or write files, do not use tools or the web. Reply with the "
          "JSON object only, no prose and no code fence.")
FORBIDDEN = re.compile(r"command|exec|file|patch|tool|search|web", re.I)


def event_types(text):
    """All 'type' values in a JSONL event stream (nested objects included)."""
    found = []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "type" and isinstance(v, str):
                    found.append(v)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for line in text.splitlines():
        try:
            walk(json.loads(line))
        except json.JSONDecodeError:
            continue
    return found


def forbidden_actions(types):
    return sorted({t for t in types if FORBIDDEN.search(t)})


def run_one(key, args, hd, system):
    payload = (hd / "in" / f"{key}.json").read_text(encoding="utf-8")
    prompt = system + FOOTER.format(payload=payload)
    logs = hd / "codex_logs"
    logs.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="codex_blind_") as work:
        last = Path(work) / "last.txt"
        cmd = [args.codex_bin, "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only",
               "-C", work, "--json", "-o", str(last)]
        if args.model:
            cmd += ["-m", args.model]
        for c in args.config or []:
            cmd += ["-c", c]
        cmd.append("-")
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=args.timeout)
        (logs / f"{key}.events.jsonl").write_text(proc.stdout, encoding="utf-8")
        if proc.returncode != 0:
            (logs / f"{key}.stderr.txt").write_text(proc.stderr, encoding="utf-8")
            return key, f"codex exit {proc.returncode}"
        bad = forbidden_actions(event_types(proc.stdout))
        text = last.read_text(encoding="utf-8") if last.exists() else ""
    if bad:
        rej = hd / "codex_rejected"
        rej.mkdir(exist_ok=True)
        (rej / f"{key}.txt").write_text(f"forbidden events: {bad}\n\n{text}", encoding="utf-8")
        return key, f"rejected: used {bad}"
    try:
        ans = parse_json_block(text)
    except (ValueError, json.JSONDecodeError) as exc:
        (logs / f"{key}.last.txt").write_text(text, encoding="utf-8")
        return key, f"bad JSON: {exc}"
    write_json(hd / "out" / f"{key}.json", ans)
    return key, "ok"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("handoff_dir")
    p.add_argument("--model", help="passed to codex exec -m; default: your codex config")
    p.add_argument("-c", "--config", action="append", help="extra codex -c key=value, repeatable")
    p.add_argument("--codex-bin", default="codex")
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--limit", type=int, help="answer at most N pending keys (try a few first)")
    p.add_argument("--timeout", type=int, default=900)
    args = p.parse_args()

    hd = Path(args.handoff_dir)
    if not shutil.which(args.codex_bin) and not Path(args.codex_bin).exists():
        raise SystemExit(f"{args.codex_bin} not found")
    system = (hd / "system.txt").read_text(encoding="utf-8")
    (hd / "out").mkdir(exist_ok=True)
    pending = sorted(f.stem for f in (hd / "in").glob("*.json") if not (hd / "out" / f.name).exists())
    if args.limit:
        pending = pending[:args.limit]
    print(f"{len(pending)} pending requests in {hd}")
    if pending:                          # record what answered, for reproducibility
        try:
            ver = subprocess.run([args.codex_bin, "--version"], capture_output=True, text=True,
                                 stdin=subprocess.DEVNULL, timeout=30).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            ver = None
        log = hd / "codex_runs.jsonl"
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"codex_version": ver, "model": args.model or "codex config default",
                                 "config": args.config or [], "keys": pending}) + "\n")
    results = []
    with ThreadPoolExecutor(max_workers=args.jobs) as ex:
        for key, status in ex.map(lambda k: run_one(k, args, hd, system), pending):
            results.append((key, status))
            print(f"  {key}: {status}", flush=True)
    ok = sum(s == "ok" for _, s in results)
    print(f"done: {ok}/{len(results)} ok. Rerun the original factor_* command to import.")


if __name__ == "__main__":
    main()
