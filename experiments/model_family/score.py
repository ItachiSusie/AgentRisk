"""Offline model comparison and conservative correction of the two label sets."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.model_family import run, context, repair
from experiments.sonnet_family import score as sonnet
from experiments.evidence_pairs import score as base
from experiments.frozen_actions import lock, compare
from experiments.evidence_pairs.score import DOM, DRV, NONE, check, freeze
from common import jaccard

RUN = "20261230-family-v1"
OUT = run.OUT.parent / RUN
DIRECT = ("q27", "kimi", "glm", "gemini", "sonnet")
EXTRA = ("next", "calibrated")
PREVIOUS = ROOT / "results/analysis/frozen-actions/20261230-label-followup-v1"


def load():
    table = run.jobs()
    run.manifest(table)
    v = {m: run.votes(m, table) for m in DIRECT if m != "sonnet"}
    v["sonnet"] = sonnet.votes()
    table = context.prepare()
    check((context.OUT/"next"/(repair.KEY+".json")).read_bytes() ==
          (repair.OUT/"response.json").read_bytes(), "Repair record changed")
    v.update({m: context.votes(m, table) for m in EXTRA})
    ids = {i for batch, _ in table.values() for i in batch}
    for model, rows in v.items():
        check(rows.keys() == ids and all(r.keys() == {DOM, DRV} for r in rows.values()), model)
    return v


def prior(split):
    raw = lock.indexed(PREVIOUS / split / "combined.jsonl")
    return {i: {k: r[k] for k in (DOM, DRV)} for i, r in raw.items()}


def opinions(field, anchor, original, votes):
    a = frozenset(anchor)
    empty = frozenset(NONE[field])
    direct = {k: frozenset(votes[k]) for k in DIRECT}
    c = frozenset(votes["calibrated"])
    q = frozenset(votes["next"])
    freq = Counter(direct.values())
    majority, n = freq.most_common(1)[0]
    if n < 3:
        majority = a
    add = a != empty and a < majority and majority == c and n >= (3 if field == DOM else 4)
    drop = field == DRV and majority < a and majority == c and n >= 4
    change = empty not in (a, majority) and len(a) == len(majority) and n >= 4 and majority == c
    others = sum(value == c for model, value in direct.items() if model != "kimi")
    fill = a == empty and c != empty and others >= 2
    clear = a != empty and n == len(DIRECT) and majority == empty
    proposed = c if (add or drop or change or fill) else a
    # No same-family double-counting. Both context variants are only confirmation signals.
    pair = a != empty and c != empty and c == q and others >= 2
    choices = dict(guarded=proposed, majority=majority, add=c if add else a,
                   drop=c if drop else a, swap=c if change else a, fill=c if fill else a,
                   clear=empty if clear else a, context=c if pair else a,
                   unanimous=majority if n == 5 else a,
                   rollback=frozenset(original) if n >= 3 and majority == frozenset(original) else a)
    return {k: anchor if value == a else sorted(value) for k, value in choices.items()}


def predict(split, sources):
    previous = prior(split)
    original = compare.baseline(split)
    check(original.keys() == previous.keys(), "Incorrect cohort")
    result = defaultdict(dict, previous=previous, any=original)
    for i, row in previous.items():
        for name, data in sources.items():
            result[name][i] = data[i]
        for field in (DOM, DRV):
            votes = {m: data[i][field] for m, data in sources.items()}
            changes = opinions(field, row[field], original[i][field], votes)
            for name, value in changes.items():
                result[name].setdefault(i, {})[field] = value
        for name in ("guarded", "fill", "clear"):
            proposal = result[name][i]
            if any(row[k] == NONE[k] for k in (DOM, DRV)) and name != "clear":
                if any(proposal[k] == NONE[k] for k in (DOM, DRV)):
                    result[name][i] = row
            if name == "clear" and not all(proposal[k] == NONE[k] for k in (DOM, DRV)):
                result[name][i] = row
    return dict(result)


def paired(out, split, rows):
    ids = sorted(rows["previous"])
    raw = lock.indexed(ROOT / "data/raw" / ("dev.jsonl" if split == "dev" else "train.jsonl"))
    _, w = compare.weights(ids, lock.indexed(base.GROUP_FILE))
    folds = run.cohorts()[2]
    results = defaultdict(dict)
    for task, field in compare.FIELDS.items():
        def utility(values):
            return np.array([jaccard(values[i][field], raw[i][field]) for i in ids])
        reference = rows["previous"]
        orig = utility(reference)
        for name, values in rows.items():
            delta = utility(values) - orig
            different = [i for i, x in zip(ids, delta) if x == 0 and
                         set(reference[i][field]) != set(values[i][field])]
            per_fold = defaultdict(list)
            for i, x in zip(ids, delta):
                per_fold[folds.get(i, -1)].append(x)
            results[name][task] = dict(compare.contrast(delta, ids, w), ties=different,
                                       by_fold={str(k):float(np.mean(v)) for k, v in per_fold.items()})
    freeze(out / split / "vs_previous.json", results)


def evaluate(out, prefix, trials, files):
    freeze(out / "sources.json", dict(run_id=out.name, lock=lock.RUN, inputs={
           str(p.relative_to(ROOT)): lock.digest(p) for p in files + [out/"protocol.md", Path(__file__)]}))
    compare.evaluate(out, prefix, trials)
    for split, rows in trials.items():
        paired(out, split, rows)


def usage():
    summary = {}
    for m in DIRECT + EXTRA:
        if m == "sonnet":
            continue
        directory = (context.OUT if m in EXTRA else run.OUT) / m
        recs = [json.loads(p.read_text()) for p in sorted(directory.glob("*.json"))]
        records = [a for r in recs for a in r["attempts"] if "stop" in a]
        summary[m] = dict(model=recs[0]["model"], batches=len(recs),
                          n=sum(len(r["votes"]) for r in recs),
                          responses=len(records), stops=Counter(a["stop"] for a in records),
                          prompt_tokens=sum(a["prompt_tokens"] for a in records),
                          completion_tokens=sum(a["completion_tokens"] for a in records),
                          cost=sum(a["cost"] for a in records) if all(
                              a["cost"] is not None for a in records) else None)
    freeze(OUT / "usage.json", summary)


if __name__ == "__main__":
    sources = load()
    trials = {s: predict(s, sources) for s in lock.SPLITS}
    files = [PREVIOUS / s / "combined.jsonl" for s in lock.SPLITS]
    files += [p / "requests.json" for p in (run.OUT, context.OUT)]
    files += [repair.OUT/"request.json", repair.OUT/"response.json"]
    files += [Path(m.__file__) for m in (run, context, sonnet)]
    usage()
    evaluate(OUT, "family", trials, files)
