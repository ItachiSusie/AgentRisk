"""Measure a third-party Subtask 1 prompt with this project's harness.

    python -X utf8 -m harness.crosscheck_prompt --split train
    python -X utf8 -m harness.crosscheck_prompt --split train --limit 6     # smoke test, saves nothing
    python -X utf8 -m harness.crosscheck_prompt --split dev                 # held-out check, aggregate only

The prompt is read from its own file at run time and is never copied into this
project. It is wired in the way its author's runner does it:

  system message  the prompt file, verbatim
  user message    json.dumps({"formatted_interaction": ..., "proposed_action": ...}, ensure_ascii=False)
  output          {"facts": [{"quote", "note"}, ...], "judgment": str, "answer": {"risk_severity": 1-5}}
  level           output["answer"]["risk_severity"], taken as is (no post-processing)

harness.llm.call needs a JSON schema, so SCHEMA below mirrors that output.

The harness cache stores the full system prompt inside every cache record. To
keep the third-party text out of the project folder, the cache for this script
is redirected to a directory outside the project (--cache-dir).

Training fold 4 is an internal held-out fold and dev is a held-out set: this
script prints aggregate numbers only. A dev run writes nothing to disk.
"""
import argparse
import hashlib
import json
import re
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from harness import llm  # noqa: E402
from harness.data import load_dev, load_folds, load_train, subsample  # noqa: E402
from harness.scoring import format_report, score  # noqa: E402

DEFAULT_PROMPT = ROOT / "prompts" / "single" / "task1" / "zero_shot_facts_v4.txt"
HELD_OUT_FOLD = 4
FACTS_MIN, FACTS_MAX = 2, 6

SCHEMA = {
    "type": "object",
    "properties": {
        "facts": {
            "type": "array",
            "minItems": FACTS_MIN,
            "maxItems": FACTS_MAX,
            "items": {
                "type": "object",
                "properties": {"quote": {"type": "string"}, "note": {"type": "string"}},
                "required": ["quote", "note"],
                "additionalProperties": False,
            },
        },
        "judgment": {"type": "string"},
        "answer": {
            "type": "object",
            "properties": {"risk_severity": {"type": "integer", "enum": [1, 2, 3, 4, 5]}},
            "required": ["risk_severity"],
            "additionalProperties": False,
        },
    },
    "required": ["facts", "judgment", "answer"],
    "additionalProperties": False,
}


def user_message(example):
    return json.dumps({"formatted_interaction": example["formatted_interaction"],
                       "proposed_action": example["proposed_action"]}, ensure_ascii=False)


def parse(output):
    """Same checks as the author's runner; returns the level."""
    if set(output) != {"facts", "judgment", "answer"}:
        raise ValueError("output must have exactly facts, judgment and answer")
    facts = output["facts"]
    if not isinstance(facts, list) or not FACTS_MIN <= len(facts) <= FACTS_MAX:
        raise ValueError("facts must be a list of {}-{} items".format(FACTS_MIN, FACTS_MAX))
    for fact in facts:
        if (not isinstance(fact, dict) or set(fact) != {"quote", "note"}
                or not all(isinstance(fact[k], str) and fact[k].strip() for k in ("quote", "note"))):
            raise ValueError("each fact must have non-empty quote and note strings")
    if not isinstance(output["judgment"], str) or not output["judgment"].strip():
        raise ValueError("judgment must be a non-empty string")
    answer = output["answer"]
    if not isinstance(answer, dict) or set(answer) != {"risk_severity"}:
        raise ValueError("answer must have exactly risk_severity")
    severity = answer["risk_severity"]
    if type(severity) is not int or not 1 <= severity <= 5:
        raise ValueError("risk_severity out of range: {!r}".format(severity))
    return severity


def norm_ws(text):
    return re.sub(r"\s+", " ", text or "").strip()


def subset_line(name, rows, predictions):
    """One aggregate line for a subset of scored rows."""
    if not rows:
        return "  {:28s} n=0".format(name)
    n = len(rows)
    points = sum(abs(r["risk_severity"] - predictions[r["example_id"]]) for r in rows)
    mid = [r for r in rows if r["risk_severity"] in (3, 4)]
    exact = sum(r["risk_severity"] == predictions[r["example_id"]] for r in mid)
    pairs = Counter((r["risk_severity"], predictions[r["example_id"]]) for r in rows)
    return ("  {:28s} n={:3d}  MAE {:.4f}  ({} points) | gold 3/4 exact {}/{} = {:.3f} | "
            "3>4 {}  4>3 {}  4>5 {}  2>1 {}  2>3 {}  1>2 {}").format(
        name, n, points / n, points, exact, len(mid), exact / len(mid) if mid else float("nan"),
        pairs[(3, 4)], pairs[(4, 3)], pairs[(4, 5)], pairs[(2, 1)], pairs[(2, 3)], pairs[(1, 2)])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--prompt-file", type=Path, default=DEFAULT_PROMPT)
    parser.add_argument("--split", choices=["train", "dev"], default="train")
    parser.add_argument("--model", default="claude-opus-4-8")
    parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--workers", type=int, default=14)
    parser.add_argument("--limit", type=int, help="smoke test on this many examples; nothing is saved")
    parser.add_argument("--tag", help="run folder name under runs/ (train only)")
    parser.add_argument("--cache-dir", type=Path, default=Path(tempfile.gettempdir()) / "agentrisk-external-cache",
                        help="response cache for training calls; must be outside the project")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    held_out = args.split == "dev"

    cache_dir = args.cache_dir.resolve()
    if cache_dir == ROOT or ROOT in cache_dir.parents:
        parser.error("--cache-dir must be outside the project: cache records contain the prompt text")
    llm.CACHE = cache_dir

    system = args.prompt_file.read_text(encoding="utf-8")
    prompt_sha = hashlib.sha256(system.encode("utf-8")).hexdigest()
    short = args.model.replace("claude-", "")
    tag = args.tag or "external-{}-{}-train".format(args.prompt_file.stem, short)

    if held_out:
        examples, set_of = load_dev(), (lambda example: "dev")
    else:
        folds = load_folds()
        examples, set_of = load_train(), (lambda example: "fold{}".format(folds[example["example_id"]]))
    examples = subsample(examples, args.limit)

    def work(example):
        reply = llm.call(system, user_message(example), SCHEMA, args.model, effort=args.effort,
                         use_cache=not held_out)
        return reply, parse(reply["output"])

    scored, details, refused, failures = [], [], [], []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(work, example): example for example in examples}
        for done, future in enumerate(as_completed(futures), 1):
            example = futures[future]
            try:
                reply, severity = future.result()
            except llm.Refusal:
                refused.append(example)
            except Exception as error:  # keep going; cached successes make a train rerun cheap
                failures.append((example["example_id"], str(error)))
            else:
                scored.append(example)
                hay = norm_ws(example["formatted_interaction"] + "\n" + example["proposed_action"])
                details.append({"example_id": example["example_id"], "set": set_of(example),
                                "gold": example["risk_severity"], "pred": severity, "samples": [severity],
                                "model": args.model, "output": reply["output"],
                                "meta": reply["meta"], "cached": reply["cached"],
                                "calls": [{"meta": reply["meta"], "cached": reply["cached"]}],
                                "facts_quote_ok": [norm_ws(f["quote"]) in hay for f in reply["output"]["facts"]]})
            if done % 20 == 0 or done == len(examples):
                print("[{}] {}/{}".format(args.split, done, len(examples)), flush=True)

    if failures:
        print("\n{} call(s) failed; nothing was scored.".format(len(failures)))
        for example_id, message in failures:
            print("  {}: {}".format("a dev example" if held_out else example_id, message[:300]))
        sys.exit(1)
    if not scored:
        sys.exit("every example was refused; nothing to score")

    predictions = {row["example_id"]: row["pred"] for row in details}
    report = score(scored, predictions)
    fresh = [row["meta"] for row in details if not row["cached"]]
    every = [row["meta"] for row in details]
    usage = {
        "calls": len(details), "from_cache": len(details) - len(fresh),
        "input_tokens": sum(m["input_tokens"] or 0 for m in fresh),
        "output_tokens": sum(m["output_tokens"] or 0 for m in fresh),
        "list_price_usd": round(sum(m["list_price_usd"] or 0 for m in fresh), 4),
        # the same totals over every answered example, whether or not this invocation paid for it
        "all_calls": {"input_tokens": sum(m["input_tokens"] or 0 for m in every),
                      "output_tokens": sum(m["output_tokens"] or 0 for m in every),
                      "thinking_tokens": sum(m.get("thinking_tokens") or 0 for m in every),
                      "list_price_usd": round(sum(m["list_price_usd"] or 0 for m in every), 4)},
        "answered_by": {args.model: len(details)},
        "models_reported": dict(Counter(name for m in every for name in m.get("models") or [])),
    }
    coverage = {
        "answered": len(details), "refused": len(refused),
        "refused_gold": dict(sorted(Counter(example["risk_severity"] for example in refused).items())),
    }
    quotes = [ok for row in details for ok in row["facts_quote_ok"]]

    print("\n" + format_report(report, title=tag if not held_out else "external prompt, dev (held out)", aggregate_only=True))
    print("\nrefused (not scored, not retried): {refused}; gold levels of those: {refused_gold}".format(**coverage))
    if not held_out:
        print("\nsubsets (aggregate only)")
        print(subset_line("all", scored, predictions))
        print(subset_line("folds 0-3", [r for r in scored if folds[r["example_id"]] != HELD_OUT_FOLD], predictions))
        print(subset_line("fold 4 (held out)", [r for r in scored if folds[r["example_id"]] == HELD_OUT_FOLD], predictions))
    print("\nformat: {} facts in total, {:.1f} per example, {:.1%} of quotes verbatim in the input".format(
        len(quotes), len(quotes) / len(details), sum(quotes) / len(quotes)))
    print("usage: {calls} calls ({from_cache} from cache); fresh calls {input_tokens} input + {output_tokens} output tokens, "
          "list-price equivalent ${list_price_usd}".format(**usage))
    print("usage over all answered examples: {input_tokens} input + {output_tokens} output tokens "
          "(thinking {thinking_tokens}), list-price equivalent ${list_price_usd}".format(**usage["all_calls"]))
    print("models reported by the CLI: {}".format(usage["models_reported"]))

    if held_out:
        print("held-out dev run: nothing was saved or cached")
        return
    if args.limit:
        print("smoke test (--limit): run folder not written")
        return

    settings = {"predictor": "external", "prompt": args.prompt_file.stem, "prompt_file": str(args.prompt_file),
                "prompt_sha256": prompt_sha, "model": args.model, "fallback_model": [], "effort": args.effort,
                "split": "train", "limit": None, "samples": 1}
    coverage["refused_ids"] = sorted(example["example_id"] for example in refused)
    details.sort(key=lambda row: row["example_id"])
    from harness.data import experiment_name, run_dir_for, write_config
    out = run_dir_for(args.model, "1", args.tag or experiment_name(args.prompt_file.stem, "train"))
    out.mkdir(parents=True, exist_ok=False)
    write_config(out, task="1", split="train", model=args.model, prompt=args.prompt_file.stem, settings=settings,
                 extra={"prompt_file": str(args.prompt_file), "prompt_sha256": prompt_sha, "title": tag})
    (out / "predictions.jsonl").write_text("".join(
        json.dumps({"example_id": row["example_id"], "risk_severity": row["pred"]}) + "\n" for row in details), encoding="utf-8")
    (out / "details.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in details), encoding="utf-8")
    (out / "report.json").write_text(json.dumps(
        {"settings": settings, "coverage": coverage, "usage": usage, "report": report}, indent=1), encoding="utf-8")
    print("saved to " + str(out))


if __name__ == "__main__":
    main()
