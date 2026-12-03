"""Measure a third-party Subtask 1 setup on the held-out dev set: its zero-shot prompt, or its few-shot
prompt with its own frozen example selections.

    python -X utf8 external/run_external_dev.py --strategy zero-shot
    python -X utf8 external/run_external_dev.py --strategy few-shot --selection bm25 --k 10
    python -X utf8 external/run_external_dev.py --strategy few-shot --selection random --k 10
    python -X utf8 external/run_external_dev.py --strategy few-shot --selection bm25 --k 10 --dry-run

Nothing of the author's is copied into this project. At run time this script reads, from the author's
repository (--author-root, never written to):

  prompts/single/task1/zero_shot_<version>.txt   the system prompt
  prompts/single/task1/few_shot_<version>.json   the few-shot message layout
  data/fewshot/*.json                            the frozen selections (dev id -> ordered train ids)
  data/raw/train.jsonl, data/raw/dev.jsonl       the rows the selections were built from
  src/fewshot.py                                 imported, so the messages are built by the author's own code

Few-shot examples come only from the frozen selection files; no retrieval is run here.

One difference from the author's runner cannot be avoided. Their few-shot request is a chat: system,
then (user, assistant) x k, then the sample to assess. harness.llm.call sends one system prompt and one
user message, so the turns after the system prompt are written into that single user message, one after
another, each under a line naming its role. The text of every turn is exactly what the author's code
built. Zero-shot has a single user turn, so it is sent unchanged.

Refusals: a refusal is never retried and the input is never altered. A refused example is scored as
level 3. With --fill-model, every example the model refuses is first asked of that model with the
identical prompt, and only an example both refuse is scored as level 3. Two numbers are printed: MAE over
the examples the model answered itself, and MAE over all dev examples.

Dev is held out. This script writes no file. Model replies are cached in harness.llm.DEV_CACHE, which
is outside the project, and only aggregate numbers are printed.
"""
import argparse
import hashlib
import importlib.util
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.dont_write_bytecode = True  # importing the author's module must not leave __pycache__ in their repository

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

from harness import llm  # noqa: E402
from harness.data import load_dev  # noqa: E402
from harness.scoring import format_report, score  # noqa: E402
from run_external_prompt import SCHEMA, parse  # noqa: E402

AUTHOR_ROOT = Path(r"C:\Code_Project\Acdamic\小爱\AgentRisk-all\AgentRisk")
TASK = "task1"
REFUSED_LEVEL = 3
INPUT_KEYS = ("formatted_interaction", "proposed_action")


def sha256_of(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load_author_module(author_root):
    spec = importlib.util.spec_from_file_location("author_fewshot", author_root / "src" / "fewshot.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def flatten(turns):
    """The chat turns after the system prompt, as one user message. A single turn is sent as it is."""
    if len(turns) == 1:
        return turns[0]["content"]
    return "\n\n".join("[{}]\n{}".format(turn["role"], turn["content"]) for turn in turns)


def builder(args, author_root):
    """Returns (system_prompt, build, facts); build(row) -> the chat messages, as the author's runner builds them."""
    file_version = args.version.replace("-", "_")
    manifest = json.loads((author_root / "data" / "MANIFEST.json").read_text(encoding="utf-8"))
    for name in ("train.jsonl", "dev.jsonl"):
        if sha256_of(author_root / "data" / "raw" / name) != manifest["files"][name]["sha256"]:
            sys.exit("the author's {} does not match their MANIFEST.json".format(name))

    if args.strategy == "zero-shot":
        prompt_path = author_root / "prompts" / "single" / TASK / "zero_shot_{}.txt".format(file_version)
        system_prompt = prompt_path.read_text(encoding="utf-8")

        def build(row):  # same as zero_shot_messages in the author's run.py
            payload = {key: row[key] for key in INPUT_KEYS}
            return [{"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}], []

        return system_prompt, build, {"prompt_file": prompt_path.name, "selection_file": None, "k": 0}

    # few-shot: the same steps as few_shot_context in the author's run.py
    fewshot = load_author_module(author_root)
    spec_path, spec = fewshot.load_spec(args.version, TASK)
    selection_path, selection = fewshot.load_selection(args.selection, args.seed, args.k, "dev")
    for name, key in (("train.jsonl", "train_sha256"), ("dev.jsonl", "dev_sha256")):
        recorded = selection["meta"].get(key)
        if recorded is not None and recorded != manifest["files"][name]["sha256"]:
            sys.exit("{} was made from a different {}".format(selection_path.name, name))
    if min(len(ids) for ids in selection["selections"].values()) < args.k:
        sys.exit("{} has fewer than {} examples per sample".format(selection_path.name, args.k))
    train = {row["example_id"]: row for row in read_jsonl(author_root / "data" / "raw" / "train.jsonl")}
    prompt_path = author_root / spec["system_prompt_file"]
    system_prompt = prompt_path.read_text(encoding="utf-8")

    def build(row):
        shot_ids = fewshot.pick_shot_ids(args.selection, selection["selections"][row["example_id"]], args.k)
        return fewshot.build_messages(row, system_prompt, spec, [train[i] for i in shot_ids]), shot_ids

    return system_prompt, build, {
        "prompt_file": prompt_path.name, "spec_file": spec_path.name, "selection_file": selection_path.name,
        "selection_method": selection["meta"].get("method"), "selection_top_n": selection["meta"].get("top_n"),
        "k": args.k, "seed": args.seed if args.selection == "random" else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--author-root", type=Path, default=AUTHOR_ROOT)
    parser.add_argument("--version", default="facts-v4", help="the author's prompt version, e.g. facts-v4")
    parser.add_argument("--strategy", choices=["zero-shot", "few-shot"], default="zero-shot")
    parser.add_argument("--selection", choices=["random", "bm25", "bm25-action"], help="few-shot only")
    parser.add_argument("--k", type=int, help="few-shot only: the first k examples of the frozen selection")
    parser.add_argument("--seed", type=int, default=0, help="random selection only: which frozen seed file")
    parser.add_argument("--model", default="claude-opus-4-8")
    parser.add_argument("--fill-model", help="optional: a second model that answers the examples --model refuses")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--dry-run", action="store_true", help="build and check every request, call nothing")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if args.strategy == "few-shot" and (args.selection is None or not args.k or args.k < 1):
        parser.error("--strategy few-shot needs --selection and a positive --k")
    if args.strategy == "zero-shot" and (args.selection is not None or args.k is not None):
        parser.error("--selection and --k only apply to --strategy few-shot")
    cache_dir = Path(llm.DEV_CACHE).resolve()
    if cache_dir == ROOT or ROOT in cache_dir.parents:
        sys.exit("the dev cache must be outside the project")

    author_root = args.author_root.resolve()
    system_prompt, build, facts = builder(args, author_root)

    # Prompts are built from the author's rows; gold labels come from this project's dev set.
    examples = load_dev()
    gold = {row["example_id"]: row for row in examples}
    rows = read_jsonl(author_root / "data" / "raw" / "dev.jsonl")
    if sorted(gold) != sorted(row["example_id"] for row in rows):
        sys.exit("the author's dev set and this project's dev set have different example ids")
    if any(row[key] != gold[row["example_id"]][key] for row in rows for key in INPUT_KEYS + ("risk_severity",)):
        sys.exit("the author's dev set and this project's dev set differ in text or labels")

    requests, chars = {}, []
    for row in rows:
        messages, shot_ids = build(row)
        roles = [message["role"] for message in messages]
        assert roles == ["system"] + ["user", "assistant"] * len(shot_ids) + ["user"], roles
        assert len(set(shot_ids)) == len(shot_ids) == facts["k"], "wrong number of examples"
        assert row["example_id"] not in shot_ids, "a sample is among its own examples"
        assert messages[0]["content"] == system_prompt
        requests[row["example_id"]] = flatten(messages[1:])
        chars.append(sum(len(message["content"]) for message in messages))

    name = args.strategy if args.strategy == "zero-shot" else "few-shot {} k={}".format(args.selection, args.k)
    title = "external {} {}, {} (dev, held out)".format(args.version, name, args.model)
    print(title)
    print("setup: " + json.dumps(facts, ensure_ascii=False))
    print("system prompt sha256 {}; {} requests, {:,} characters on average, {:,} at most".format(
        hashlib.sha256(system_prompt.encode("utf-8")).hexdigest()[:12], len(requests), sum(chars) // len(chars), max(chars)))
    if args.dry_run:
        print("dry run: every request was built and checked, no model was called")
        return

    def work(example_id):
        """Returns (who answered, level, meta or None)."""
        user = requests[example_id]
        try:
            reply = llm.call(system_prompt, user, SCHEMA, args.model, cache_dir=cache_dir)
            return "model", parse(reply["output"]), reply
        except llm.Refusal:
            if not args.fill_model:
                return "refused", REFUSED_LEVEL, None
        try:
            reply = llm.call(system_prompt, user, SCHEMA, args.fill_model, cache_dir=cache_dir)
            return "fill", parse(reply["output"]), reply
        except llm.Refusal:
            return "refused", REFUSED_LEVEL, None

    outcome, failures = {}, Counter()
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {executor.submit(work, example_id): example_id for example_id in requests}
        for done, future in enumerate(as_completed(futures), 1):
            try:
                outcome[futures[future]] = future.result()
            except Exception as error:  # not a refusal: skipped and counted, a rerun asks it again
                failures[type(error).__name__ + ": " + str(error)[:80]] += 1
            if done % 20 == 0 or done == len(futures):
                print("  {}/{} done".format(done, len(futures)), flush=True)

    by = Counter(who for who, _, _ in outcome.values())
    answered = [gold[i] for i, (who, _, _) in outcome.items() if who == "model"]
    refused = [gold[i] for i, (who, _, _) in outcome.items() if who != "model"]
    predictions = {i: level for i, (_, level, _) in outcome.items()}
    print("\ncoverage: {} answered by {}, {} refused by it, {} failed for another reason (skipped)".format(
        by["model"], args.model, len(refused), sum(failures.values())))
    if args.fill_model:
        print("of the refused: {} answered by {}, {} refused by it too (scored as level {})".format(
            by["fill"], args.fill_model, by["refused"], REFUSED_LEVEL))
    else:
        print("the {} refused examples are scored as level {}".format(by["refused"], REFUSED_LEVEL))
    print("gold levels of the refused examples: {}".format(dict(sorted(Counter(r["risk_severity"] for r in refused).items()))))
    for message, count in failures.items():
        print("  failure x{}: {}".format(count, message))

    if answered:
        print("\n" + format_report(score(answered, {r["example_id"]: predictions[r["example_id"]] for r in answered}),
                                   title="(a) answered by {} only, n={}".format(args.model, len(answered)), aggregate_only=True))
    scored = [gold[i] for i in outcome]
    if scored:
        label = "(b) all {} examples, refusals {}".format(
            len(scored), "filled by " + args.fill_model if args.fill_model else "scored as level {}".format(REFUSED_LEVEL))
        if len(scored) < len(requests):
            label += " -- INCOMPLETE, {} failed calls are missing".format(len(requests) - len(scored))
        print("\n" + format_report(score(scored, predictions), title=label, aggregate_only=True))

    for who, model in (("model", args.model), ("fill", args.fill_model)):  # no fill model: no "fill" replies
        replies = [reply for w, _, reply in outcome.values() if w == who]
        if replies:
            print("usage {}: {} calls ({} from cache), {:,} input + {:,} output tokens, list-price equivalent ${:.2f}; CLI reported models {}".format(
                model, len(replies), sum(reply["cached"] for reply in replies),
                sum(reply["meta"]["input_tokens"] or 0 for reply in replies),
                sum(reply["meta"]["output_tokens"] or 0 for reply in replies),
                sum(reply["meta"]["list_price_usd"] or 0 for reply in replies),
                dict(Counter(m for reply in replies for m in reply["meta"].get("models") or []))))
    print("held-out dev run: nothing was written; replies are cached in the dev cache outside the project")


if __name__ == "__main__":
    main()
