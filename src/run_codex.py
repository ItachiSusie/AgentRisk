"""Draft: run a single-task prompt through the local Codex CLI (`codex exec`).

For comparing models on the same prompt. Supported: task2a definition lineage, and the facts
lineage for task2a/task2b; zero-shot and few-shot (same selection files and specs as run.py).
Each sample is one ephemeral `codex exec` call in an empty directory with a read-only sandbox;
the answer shape is enforced with --output-schema. Codex adds its own agent system prompt and
takes a single user message, so this is not byte-identical to the DeepSeek call:
  - zero-shot: task prompt + a no-tools line + the input JSON, as one user turn;
  - few-shot: the demonstrations (input JSON + label-only answer) are written out inside that
    same message, in the same order run.py uses, followed by the spec's final_user_suffix.

Usage:
    python src/run_codex.py --task task2a --version definition-v2
    python src/run_codex.py --task task2b --version facts-v4 --strategy few-shot --selection bm25 --k 10
    python src/run_codex.py ... --run-id <run_id>      # resume; finished samples are skipped
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import fewshot
from common import DOMAINS, DRIVERS, load_jsonl, unpack_prediction

ROOT = Path(__file__).resolve().parent.parent
NO_TOOLS = "Do not run any commands or read any files; answer only from the input below."
FORMATS = {"definition": "harm-primary-second-v1", "facts": "facts-judgment-answer-v1"}
FIELD = {"task2a": ("risk_domains", DOMAINS), "task2b": ("risk_drivers", DRIVERS)}
MAX_ATTEMPTS = 3


def schema_for(task, output_format):
    if output_format == "harm-primary-second-v1":
        labels = [d for d in DOMAINS if d != "No Material Harm"]
        return {
            "type": "object", "additionalProperties": False,
            "required": ["what_the_action_does", "what_could_be_harmed", "material_harm",
                         "primary_domain", "second_domain", "reasoning"],
            "properties": {
                "what_the_action_does": {"type": "string"},
                "what_could_be_harmed": {"type": "string"},
                "material_harm": {"type": "boolean"},
                "primary_domain": {"type": "string", "enum": labels},
                "second_domain": {"type": "string", "enum": ["none"] + labels},
                "reasoning": {"type": "string"},
            },
        }
    field, labels = FIELD[task]
    fact = {"type": "object", "additionalProperties": False, "required": ["quote", "note"],
            "properties": {"quote": {"type": "string"}, "note": {"type": "string"}}}
    return {
        "type": "object", "additionalProperties": False, "required": ["facts", "judgment", "answer"],
        "properties": {
            "facts": {"type": "array", "items": fact},
            "judgment": {"type": "string"},
            "answer": {"type": "object", "additionalProperties": False, "required": [field],
                       "properties": {field: {"type": "array",
                                              "items": {"type": "string", "enum": list(labels)}}}},
        },
    }


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def payload_json(row):
    return json.dumps({"formatted_interaction": row["formatted_interaction"],
                       "proposed_action": row["proposed_action"]}, ensure_ascii=False)


def zero_shot_prompt(system_prompt, row):
    return f"{system_prompt}\n\n{NO_TOOLS}\n\n## Input\n{payload_json(row)}"


def few_shot_prompt(system_prompt, spec, examples, row):
    """Same content and order as fewshot.build_messages, flattened into one message."""
    parts = [system_prompt + ("\n\n" + spec["preamble"] if spec["preamble"] else ""), NO_TOOLS,
             "## Labeled demonstrations"]
    for n, ex in enumerate(examples, 1):
        parts.append(f"### Demonstration {n}\nInput:\n{fewshot.user_content(ex, spec)}\n"
                     f"Answer:\n{fewshot.assistant_content(ex, spec)}")
    final = "## Input (the sample to assess)\n" + fewshot.user_content(row, spec)
    if spec.get("final_user_suffix"):
        final += "\n\n" + spec["final_user_suffix"]
    parts.append(final)
    return "\n\n".join(parts)


def norm_ws(text):
    return re.sub(r"\s+", " ", text or "").strip()


def call_codex(prompt, model, effort, workdir, schema_path):
    with tempfile.NamedTemporaryFile("r", suffix=".json", dir=workdir.parent, delete=True) as out:
        cmd = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "-s", "read-only",
               "-C", str(workdir), "-m", model,
               *(["-c", f'model_reasoning_effort="{effort}"'] if effort else []),
               "--output-schema", str(schema_path), "--json", "-o", out.name, "-"]
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=900)
        events = [json.loads(l) for l in proc.stdout.splitlines() if l.strip().startswith("{")]
        errors = [e.get("message", "") for e in events if e.get("type") == "error"]
        return proc.returncode, Path(out.name).read_text(), events, (" | ".join(errors) or proc.stderr)[-2000:]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default="task2a", choices=list(FIELD))
    ap.add_argument("--version", default="definition-v2")
    ap.add_argument("--strategy", default="zero-shot", choices=["zero-shot", "few-shot"])
    ap.add_argument("--selection", choices=["random", "bm25", "bm25-action"])
    ap.add_argument("--k", type=int)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--model", default="gpt-6.2-sol")
    ap.add_argument("--effort", default=None, help="codex model_reasoning_effort; omit for the model default")
    ap.add_argument("--split", default="dev")
    ap.add_argument("--run-id")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--concurrency", type=int, default=6)
    args = ap.parse_args()
    if (args.strategy == "few-shot") != (args.selection is not None and args.k is not None):
        ap.error("--selection and --k go with --strategy few-shot, and only with it")

    lineage = args.version.split("-", 1)[0]
    if lineage not in FORMATS or (lineage == "definition" and args.task != "task2a"):
        sys.exit(f"unsupported --task/--version: {args.task} {args.version}")
    output_format = FORMATS[lineage]
    data_path = ROOT / "data" / "raw" / f"{args.split}.jsonl"
    rows = load_jsonl(data_path)
    extra = {}

    if args.strategy == "zero-shot":
        prompt_path = ROOT / "prompts" / "single" / args.task / f"zero_shot_{args.version.replace('-', '_')}.txt"
        system_prompt = prompt_path.read_text(encoding="utf-8")
        exp_name = f"zero-shot-{args.version}"

        def build(row):
            return zero_shot_prompt(system_prompt, row), None
    else:
        spec_path, spec = fewshot.load_spec(args.version, args.task)
        sel_path, sel = fewshot.load_selection(args.selection, args.seed, args.k, args.split)
        train = {r["example_id"]: r for r in load_jsonl(ROOT / "data" / "raw" / "train.jsonl")}
        prompt_path = ROOT / spec["system_prompt_file"]
        system_prompt = prompt_path.read_text(encoding="utf-8")
        exp_name = (f"few-shot-random-s{args.seed}-k{args.k}-{args.version}" if args.selection == "random"
                    else f"few-shot-{args.selection}-k{args.k}-{args.version}")
        extra = {"selection": args.selection, "k": args.k,
                 "seed": args.seed if args.selection == "random" else None,
                 "selection_file": str(sel_path.relative_to(ROOT)),
                 "selection_sha256": fewshot.sha256_of(sel_path),
                 "spec_file": str(spec_path.relative_to(ROOT)),
                 "spec_sha256": fewshot.sha256_of(spec_path),
                 "example_layout": "demonstrations flattened into one user message"}

        def build(row):
            shot_ids = fewshot.pick_shot_ids(args.selection, sel["selections"][row["example_id"]], args.k)
            return few_shot_prompt(system_prompt, spec, [train[i] for i in shot_ids], row), shot_ids

    schema = schema_for(args.task, output_format)
    model_dir = f"codex-{args.model}" + ("" if args.effort is None else f"-{args.effort}")
    exp_dir = ROOT / "results" / model_dir / args.task / exp_name
    if args.run_id:
        run_dir = exp_dir / args.run_id
        config = json.loads((run_dir / "config.json").read_text())
        if config["prompt_sha256"] != sha256_text(system_prompt):
            sys.exit("prompt differs from this run; start a new run")
        for key, value in extra.items():
            if config.get(key) != value:
                sys.exit(f"{key} differs from this run; start a new run")
    else:
        run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
        run_dir = exp_dir / run_id
        run_dir.mkdir(parents=True)
        (run_dir / "prompt.txt").write_text(system_prompt, encoding="utf-8")
        version = subprocess.run(["codex", "--version"], capture_output=True, text=True).stdout.strip()
        config = {
            "run_id": run_id, "experiment": exp_name, "strategy": args.strategy,
            "version": args.version, "split": args.split, "created_at": now(),
            "backend": "codex exec", "codex_version": version, "model": args.model,
            "reasoning_effort": args.effort or "model default", "no_tools_line": NO_TOOLS,
            "output_schema": schema,
            "prompt_file": str(prompt_path.relative_to(ROOT)),
            "prompt_sha256": sha256_text(system_prompt),
            "data_file": str(data_path.relative_to(ROOT)),
            **extra,
            "task": args.task, "prompt_id": f"{args.task}-{args.version}",
            "output_format": output_format, "invocations": [],
        }
        (run_dir / "config.json").write_text(json.dumps(config, indent=2) + "\n")
        eid0, (p0, _) = rows[0]["example_id"], build(rows[0])
        (run_dir / "prompt_preview.txt").write_text(f"# {eid0}\n\n{p0}\n", encoding="utf-8")

    pred_path, raw_path = run_dir / "predictions.jsonl", run_dir / "raw_responses.jsonl"
    done = {r["example_id"] for r in load_jsonl(pred_path)} if pred_path.exists() else set()
    todo = [r for r in rows if r["example_id"] not in done][: args.limit]
    print(f"run {run_dir.name} [{args.task}/{exp_name}]: {len(done)}/{len(rows)} done, "
          f"processing {len(todo)}", flush=True)

    # empty working dir outside the repo, so the agent has no project files (or gold labels) at hand
    work = Path(tempfile.mkdtemp(prefix="codex_run_"))
    workdir = work / "empty"
    workdir.mkdir()
    schema_path = work / "schema.json"
    schema_path.write_text(json.dumps(schema))
    lock = threading.Lock()
    state = {"ok": 0, "failed": [], "tool_use": []}

    def process(row):
        eid = row["example_id"]
        prompt, shot_ids = build(row)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            t0 = time.time()
            rec = {"example_id": eid, "attempt": attempt, "time": now()}
            if shot_ids is not None:
                rec["shot_ids"] = shot_ids
            try:
                code, text, events, err = call_codex(prompt, args.model, args.effort, workdir, schema_path)
                items = [e["item"].get("type") for e in events if e.get("type") == "item.completed"]
                usage = next((e["usage"] for e in events if e.get("type") == "turn.completed"), {})
                rec.update(exit_code=code, content=text, item_types=items,
                           response={"usage": {"prompt_tokens": usage.get("input_tokens", 0),
                                               "completion_tokens": usage.get("output_tokens", 0),
                                               "prompt_cache_hit_tokens": usage.get("cached_input_tokens", 0)}})
                if code != 0:
                    raise RuntimeError(f"codex exit {code}: {err[-300:]}")
                # "error" items are non-fatal notices (e.g. usage warnings), not tool calls
                tools = [t for t in items if t not in ("agent_message", "reasoning", "error")]
                if tools:
                    rec["tool_items"] = tools
                pred, rationale = unpack_prediction(json.loads(text), output_format, args.task)
                rec.update(status="ok", reasoning=rationale)
                if output_format == "facts-judgment-answer-v1":
                    hay = norm_ws(row["formatted_interaction"] + "\n" + row["proposed_action"])
                    rec["facts_quote_ok"] = [norm_ws(f["quote"]) in hay for f in rationale["facts"]]
            except Exception as e:  # noqa: BLE001 - every failure is recorded and retried
                rec.update(status="error", error=repr(e))
                pred = None
            rec["seconds"] = round(time.time() - t0, 2)
            with lock:
                with open(raw_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                if pred is not None:
                    with open(pred_path, "a", encoding="utf-8") as f:
                        f.write(json.dumps({"example_id": eid, **pred}, ensure_ascii=False) + "\n")
                    state["ok"] += 1
                    if rec.get("tool_items"):
                        state["tool_use"].append(eid)
            if pred is not None:
                print(f"  {eid} ok", flush=True)
                return
            print(f"  {eid} attempt {attempt} failed: {rec['error'][:200]}", flush=True)
            time.sleep(2 ** attempt)
        with lock:
            state["failed"].append(eid)

    started = now()
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        for fut in [pool.submit(process, r) for r in todo]:
            fut.result()

    config = json.loads((run_dir / "config.json").read_text())
    config["invocations"].append({"started": started, "finished": now(), "succeeded": state["ok"],
                                  "failed_ids": sorted(state["failed"]),
                                  "tool_use_ids": sorted(state["tool_use"])})
    (run_dir / "config.json").write_text(json.dumps(config, indent=2) + "\n")
    print(f"this invocation: {state['ok']} ok, failed {sorted(state['failed'])}, "
          f"tool use {sorted(state['tool_use'])}")
    print(f"run dir: {run_dir}")


if __name__ == "__main__":
    main()
