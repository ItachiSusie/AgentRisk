"""Validate all saved judgments before scoring. Never call a model."""
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.sonnet_family import resume, run
from experiments.frozen_actions import lock, compare
from experiments.marginal import size_review
from experiments.evidence_pairs.score import DOM, DRV, LEV, INT, check, freeze
from experiments.evidence_pairs import rescore, score
from experiments.intervention_lab.run import cohorts
from common import jaccard, validate_prediction
from harness import llm


def votes(*, verify_cache=False):
    system, jobs = run.batches()
    paths = {p.stem: p for p in (run.OUT / "votes").glob("*.json")}
    check(paths.keys() == jobs.keys(), "Incomplete batches")
    table = {}
    for key, (batch, text, schema) in jobs.items():
        item = json.loads(paths[key].read_text())
        check(item["sha256"] == run.api.digest(text) and item["model"] == run.MODEL, "Mismatched input")
        models = item.get("models", [run.MODEL])
        check(resume.valid(models), "Unexpected model family")
        check([v["example_id"] for v in item["votes"]] == batch, "Mismatched slots")
        if verify_cache:
            fields = llm._key_fields(system, text, schema, run.MODEL, run.EFFORT, 0)
            raw = json.loads(llm._cache_path(fields, run.CACHE).read_text())
            check(raw["key"] == fields and raw["meta"]["models"] == models, "Bad local cache")
            check(run.decode(batch, raw["output"]) == item["votes"], "Different predictions")
            check(all(raw["meta"][k] == item[k] for k in ("input_tokens", "output_tokens")), "Usage mismatch")
        for row in item["votes"]:
            i = row["example_id"]
            check(i not in table and row.keys() == {"example_id", DOM, DRV}, "Duplicate or invalid row")
            for task, key_field in compare.FIELDS.items():
                validate_prediction({key_field: row[key_field]}, task)
            table[i] = {k: row[k] for k in (DOM, DRV)}
    fixed = cohorts()[0]
    check(table.keys() == fixed["train"].keys() | fixed["dev"].keys(), "Cohorts changed")
    return table


def arms(split, data):
    pins = lock.frozen(split)
    previous = json.loads((size_review.OUT / split / "predictions.json").read_text())["candidate"]
    check(previous.keys() == pins.keys(), "Prior coverage mismatch")
    check(all(all(previous[i][k] == pins[i][k] for k in (LEV, INT)) for i in pins), "Prior lock mismatch")
    return {"any": compare.baseline(split),
            "previous": {i: {f: row[f] for f in (DOM, DRV)} for i, row in previous.items()},
            "sonnet": {i: data[i] for i in pins}}


def paired(split, values):
    ids = sorted(values["sonnet"])
    groups = lock.indexed(score.GROUP_FILE)
    n, w = compare.weights(ids, groups)
    gold = lock.indexed(ROOT / "data/raw" / ("dev.jsonl" if split == "dev" else "train.jsonl"))
    summary = json.loads((run.OUT / split / "summary.json").read_text())
    result = dict(n=len(ids), groups=n, scores=summary["scores"], vs_previous={})
    for task, field in compare.FIELDS.items():
        def utility(branch):
            return np.array([jaccard(values[branch][i][field], gold[i][field]) for i in ids])
        result["vs_previous"][task] = compare.contrast(utility("sonnet") - utility("previous"), ids, w)
    return result


def main():
    table = votes()
    trials = {s: arms(s, table) for s in lock.SPLITS}
    compare.evaluate(run.OUT, "sonnet-family", trials)
    folders = sorted((ROOT / "results/combined").glob("task2*/sonnet-family-*/" + run.RUN))
    check(len(folders) == 18, "Missing scored folder")
    total = sum(rescore.evaluate(folder)[1] for folder in folders)
    usage, mixed = Counter(), {}
    for path in (run.OUT / "votes").glob("*.json"):
        item = json.loads(path.read_text())
        usage.update({k: item[k] for k in ("input_tokens", "output_tokens")})
        usage["batches"] += 1
        if item.get("models", [run.MODEL]) != [run.MODEL]:
            mixed[path.stem] = len(item["votes"])
    info = dict(run_id=run.RUN, lock=lock.RUN, model=run.MODEL, source=size_review.RUN,
                targets=len(table), usage=dict(usage), mixed_sonnet_batches=mixed,
                code=lock.digest(Path(__file__)), resume_code=lock.digest(Path(resume.__file__)),
                verified_folders=len(folders), cumulative_predictions=total,
                splits={s: paired(s, a) for s, a in trials.items()})
    freeze(run.OUT / "summary.json", info)
    for s, data in info["splits"].items():
        print(s, {k: [round(v, 5) for v in sc.values()] for k, sc in data["scores"].items()})


if __name__ == "__main__":
    main()
