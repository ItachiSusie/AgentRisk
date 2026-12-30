"""Rebuild presented order, verify the answers and change only eligible sets."""
from collections import defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.model_family import choice, score
from experiments.model_family.run import DOM, DRV, api, lock, freeze, check
from experiments.frozen_actions import compare
from experiments.marginal import size_review

OUT = choice.OUT
NAMES = ("agree", "neon", "large", "add", "drop", "supported", "veto")


def read():
    requests, manifest = choice.prepare()
    results = defaultdict(dict)
    usage = defaultdict(list)
    for k, messages in requests.items():
        answers = {}
        for m, msg in messages.items():
            rec = json.loads((OUT/m/(k+".json")).read_text())
            check(rec["model"] == choice.MODELS[m] and rec["sha256"] == api.digest(msg), "Wrong model or cases")
            usage[m].extend(i for i in rec["attempts"] if "prompt_tokens" in i)
            q = json.loads(msg)["questions"]
            codes = choice.decode(api.encoded(rec["answers"]), q)
            answers[m] = {key: (q[key], q[key][v]) for key,v in codes.items()}
        for key, spec in manifest[k]["questions"].items():
            i, field = spec["example_id"], spec["field"]
            check(field not in results[i], "Duplicate target")
            a, b = (answers[m][key][0] for m in ("neon", "large"))
            check(a["A"] == b["B"] and a["B"] == b["A"], "Order not reversed")
            results[i][field] = {**spec, **{m: ans[key][1] for m, ans in answers.items()}}
    freeze(OUT/"usage.json", {m: dict(model=choice.MODELS[m], batches=len(requests),
           responses=len(v), n=len(results), questions=sum(len(q) for q in results.values()),
           prompt_tokens=sum(a["prompt_tokens"] for a in v),
           completion_tokens=sum(a["completion_tokens"] for a in v),
           cost=sum(a["cost"] for a in v) if all(a["cost"] is not None for a in v) else None)
           for m,v in usage.items()})
    return results


def decide(original, joint, question):
    variants = dict.fromkeys(NAMES, original)
    if not question or sorted(original) not in (question["single"], question["double"]):
        return variants
    for k in ("neon", "large"):
        if set(original) != set(question[k]):
            variants[k] = question[k]
    answer = question["neon"]
    if answer != question["large"] or set(answer) == set(original):
        return variants
    variants["agree"] = answer
    if set(answer) < set(original):
        variants["drop"] = answer
    elif set(original) < set(answer):
        variants["add"] = answer
        if question["support"][1] >= 2:
            variants["supported"] = answer
        if set(joint) == set(answer):
            variants["veto"] = answer
    return variants


def predict(split, answers):
    previous = score.prior(split)
    arms = {"any": compare.baseline(split), "previous":previous}
    joint = json.loads((size_review.OUT/split/"predictions.json").read_text())["joint"]
    for i, row in previous.items():
        for f in (DOM, DRV):
            decision = decide(row[f], joint[i][f], answers.get(i,{}).get(f))
            for k, value in decision.items():
                arms.setdefault(k,{}).setdefault(i,{})[f] = value
    return arms


if __name__ == "__main__":
    reviews = read()
    trials = {s:predict(s, reviews) for s in lock.SPLITS}
    score.evaluate(OUT, "family-choice", trials, [Path(__file__),OUT/"requests.json"] +
                   [size_review.OUT/s/"predictions.json" for s in lock.SPLITS] +
                   [score.PREVIOUS/s/"combined.jsonl" for s in lock.SPLITS])
