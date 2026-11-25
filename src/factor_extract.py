"""Stage 1-3 factor extraction (docs/factor-decomposition/01-task1.md §4). Blind: requests carry
the trajectory, the action and the factor table, never the gold level.

One annotator per call (--tag names it, e.g. opus / codex / deepseek). Resumable: ids already
in extractions.jsonl are skipped. Every answer is checked against the schema and every quote is
checked verbatim against the trajectory.

Output dir: extract_<tag>_<schema version>[-onlyN][-p<prompt>] (the prompt suffix is left off for
the original v1 prompt so existing runs keep their names). Resuming into a dir written with a
different prompt, schema file or id list is refused: answers from different prompts must never mix.

Handoff with an agent session: give it a few requests at a time (3-5). Agents that answer ~20 in
one go start reusing a template; verbatim checks cannot see that, factor_reliability.py reports
quote reuse and repeated reasons for exactly this reason.

    .venv/bin/python src/factor_extract.py --out <pilot dir> --tag opus \
        --schema <pilot dir>/factor_candidates_v1.json --ids <pilot dir>/sample.json --backend handoff
"""
import argparse
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from factor_common import (PROMPTS, Backend, add_backend_args, handoff_note, load_split, read_json,
                           validate_extraction, validate_schema, write_json)


def payload_for(row, schema, only=None):
    factors = [{k: f[k] for k in ("id", "question", "levels", "guide") if k in f}
               for f in schema["factors"] if not only or f["id"] in only]
    return {"formatted_interaction": row["formatted_interaction"],
            "proposed_action": row["proposed_action"], "factors": factors}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", required=True)
    p.add_argument("--tag", required=True, help="annotator name, e.g. opus, second, deepseek")
    p.add_argument("--schema", required=True)
    p.add_argument("--ids", help="sample.json (uses its 'ids') or a text file of ids; default whole split")
    p.add_argument("--split", default="train_evolve")
    p.add_argument("--only", help="comma-separated factor ids to extract (re-test revised factors)")
    p.add_argument("--prompt-version", default="v3")   # v2 adds not_applicable; v3 makes quote a list
    p.add_argument("--answerer", help="handoff: who answers, recorded in config.json "
                                      "(e.g. 'codex exec, model X' or 'Claude Code Opus 5.5, effort high')")
    add_backend_args(p, default_max_tokens=4096)
    args = p.parse_args()
    if args.backend == "handoff" and not args.answerer:
        p.error("--backend handoff needs --answerer (who answers: model and settings), for config.json")
    if args.backend == "api" and "deepseek" in (args.model or "").lower():
        # DeepSeek is the model under test: its calls must match the baseline runs (src/run.py PARAMS:
        # temperature 0, thinking disabled, JSON mode), or method B and reason-v4 are not comparable.
        # max_tokens differs on purpose (a factor table needs more than a severity label).
        problems = []
        if not args.json_mode:
            problems.append("--json-mode")
        if str(args.temperature) not in ("0", "0.0"):
            problems.append("--temperature 0")
        try:
            thinking = json.loads(args.extra_body or "{}").get("thinking", {}).get("type")
        except ValueError:
            thinking = None
        if thinking != "disabled":
            problems.append("""--extra-body '{"thinking": {"type": "disabled"}}'""")
        if problems:
            p.error("DeepSeek must run with the baseline settings (src/run.py PARAMS); missing: " + ", ".join(problems))

    schema = read_json(args.schema)
    if problems := validate_schema(schema):
        raise SystemExit(f"schema invalid: {problems}")
    only = set(args.only.split(",")) if args.only else None
    sub = {**schema, "factors": [f for f in schema["factors"] if not only or f["id"] in only]}
    rows = load_split(args.split)
    if args.ids:
        src = Path(args.ids)
        ids = read_json(src)["ids"] if src.suffix == ".json" else src.read_text().split()
    else:
        ids = sorted(rows)
    missing = [i for i in ids if i not in rows]
    if missing:
        raise SystemExit(f"{len(missing)} ids not in {args.split}: {missing[:5]}")

    suffix = (f"{schema['version']}" + (f"-only{len(only)}" if only else "")
              + ("" if args.prompt_version == "v1" else f"-p{args.prompt_version.lstrip('v')}"))
    run = Path(args.out) / f"extract_{args.tag}_{suffix}"
    run.mkdir(parents=True, exist_ok=True)
    out_path = run / "extractions.jsonl"
    done = set()
    if out_path.exists():
        done = {json.loads(l)["example_id"] for l in out_path.open(encoding="utf-8") if l.strip()}
    cfg = {"tag": args.tag, "schema": args.schema, "schema_version": schema["version"],
           "only": sorted(only) if only else None, "split": args.split,
           "prompt": f"factor_extract_{args.prompt_version}", "n_ids": len(ids),
           # who answered: needed to reproduce a run (fold0's GLM runs did not record it)
           "backend": args.backend, "model": args.model, "base_url": args.base_url,
           "api_key_env": args.api_key_env, "max_tokens": args.max_tokens,
           "temperature": args.temperature, "extra_body": args.extra_body, "json_mode": args.json_mode,
           "answerer": args.answerer}
    if (run / "config.json").exists():
        old = read_json(run / "config.json")
        same = lambda k, x, y: (Path(x).resolve() == Path(y).resolve()) if k == "schema" and x and y else x == y
        # only fields the old config already has: dirs written before a field existed still resume.
        # Exception: json_mode changes the decoding, so an api dir written without it must not be
        # resumed with it (the new answers would mix with the old ones); use a new --tag.
        diff = {k: (old.get(k), v) for k, v in cfg.items()
                if k in old and k not in ("n_ids", "answerer") and not same(k, old.get(k), v)}
        if args.backend == "api" and "json_mode" not in old and args.json_mode:
            diff["json_mode"] = (None, True)
        if diff:
            raise SystemExit(f"{run} was written with different settings {diff}; use a new --out or --tag")
        cfg = {**cfg, "answerer": args.answerer or old.get("answerer")}
    write_json(run / "config.json", cfg)
    allow_na = args.prompt_version != "v1"

    system = (PROMPTS / f"factor_extract_{args.prompt_version}.txt").read_text(encoding="utf-8")
    backend = Backend(args, run / "handoff")
    lock = threading.Lock()
    waiting, failed, n_new = [], [], 0

    def work(eid):
        nonlocal n_new
        row = rows[eid]
        try:
            ans = backend.request(eid, system, payload_for(row, sub))
        except Exception as exc:   # one bad call must not abort the run; the id stays pending
            with lock:
                failed.append(eid)
            print(f"  {eid}: FAILED {type(exc).__name__}: {str(exc)[:160]}", flush=True)
            return
        if ans is None:
            with lock:
                waiting.append(eid)
            return
        clean, problems = validate_extraction(ans, sub, row, allow_na=allow_na)
        rec = {"example_id": eid, "factors": clean, "problems": problems}
        with lock:
            with out_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n_new += 1
        if problems:
            print(f"  {eid}: {len(problems)} problems, e.g. {problems[0]}", flush=True)

    todo = [i for i in ids if i not in done]
    workers = 1 if args.backend == "handoff" else args.concurrency
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, todo))

    if backend.kind == "api":
        prev = read_json(run / "usage.json") if (run / "usage.json").exists() else {}
        write_json(run / "usage.json", {k: prev.get(k, 0) + v for k, v in backend.usage.items()})
    print(f"{args.tag}: {len(done) + n_new}/{len(ids)} extracted ({n_new} new) -> {out_path}")
    if failed:
        print(f"{len(failed)} failed (rerun to retry): {sorted(failed)}")
    handoff_note(backend, waiting)


if __name__ == "__main__":
    main()
