"""Offline check of score directories, raw votes, disjoint sets and immutable outputs."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"src")]
from experiments.evidence_pairs import rescore
from experiments.model_family import run, context, score, control, format_control, choice, resolve, veto
from experiments.model_family.run import lock, check, freeze, DOM, DRV, DOMAINS, DRIVERS

from experiments.frozen_actions import compare
from common import jaccard

VERSIONS = {f"20261230-{k}-v1" for k in (
    "qwen-family", "sonnet-family", "family-crossfit","family","veto","choice","next-control"
)} | {"20261230-qwen-family-v2"}


def check_predictions(out):
    sizes = {}
    for s in lock.SPLITS:
        locked = lock.frozen(s)
        path = out/s/"predictions.json"
        data = json.loads(path.read_text())
        for rows in data.values():
            check(rows.keys()==locked.keys(), "Missing IDs")
            for i, fields in locked.items():
                check(all(rows[i][k] == v for k,v in fields.items()),"Task 1/3 drift")
        sizes[s] = dict(n=len(locked),arms=len(data),sha256=lock.digest(path))
    return sizes


def diagnosis(s):
    gold = lock.indexed(ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl"))
    rows = json.loads((score.OUT/s/"predictions.json").read_text())
    rows["next_blind"] = json.loads((control.OUT/s/"predictions.json").read_text())["blind"]
    report = {}
    for key in ("previous","q27","kimi","gemini","glm","sonnet","calibrated","next","next_blind"):
        report[key] = {}
        for field, labels in ((DOM,DOMAINS),(DRV,DRIVERS)):
            none = [labels[-1]]
            report[key][field] = dict(
                false_positive=sum(gold[i][field]==none and r[field]!=none for i,r in rows[key].items()),
                false_negative=sum(gold[i][field]!=none and r[field]==none for i,r in rows[key].items()),
                pairs=sum(len(r[field])==2 for r in rows[key].values()))
    return report


def context_effect(s):
    gold = lock.indexed(ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl"))
    family = json.loads((score.OUT/s/"predictions.json").read_text())
    control_rows = json.loads((control.OUT/s/"predictions.json").read_text())
    ids = sorted(family["previous"])
    _, weights = compare.weights(ids, lock.indexed(score.base.GROUP_FILE))
    effects = {}
    for model, old, new in (("kimi", family["kimi"], family["calibrated"]),
                            ("next", control_rows["blind"], control_rows["context"])):
        effects[model] = {}
        for task, field in compare.FIELDS.items():
            delta = np.array([jaccard(new[i][field],gold[i][field]) -
                              jaccard(old[i][field],gold[i][field]) for i in ids])
            effects[model][task] = compare.contrast(delta, ids, weights)
    return effects


def main():
    lock.verify()
    data = score.load()
    table = run.jobs()
    check(set(data) == set(score.DIRECT + score.EXTRA), "Missing model")
    key = format_control.repair.KEY
    check((control.OUT/"next"/(key+".json")).read_bytes()==(format_control.OUT/"response.json").read_bytes(),
          "Missing length constraint result")
    control.evaluate(table)
    answers = resolve.read()
    predictions = {}
    for mod in (score,control,choice,veto):
        predictions[mod.RUN] = check_predictions(mod.OUT)
    folders = sorted(p.parent for p in (ROOT/"results/combined").glob("task2*/*/*/metrics.json")
                     if p.parent.name in VERSIONS)
    counts = Counter()
    with ThreadPoolExecutor(6) as pool:
        for run_id,n in pool.map(rescore.evaluate, folders):
            check(n in (143,253,434), "Unexpected cohort")
            counts[run_id] += 1
    check(set(counts)==VERSIONS, "Missing scored run")
    for k, stats in predictions.items():
        check(sum(2*v["arms"] for v in stats.values())==counts[k], "Missing task or split")
    freeze(score.OUT/"verification.json", dict(frozen=lock.RUN, runs=counts, n_folders=len(folders),
           locked_predictions=predictions, reviewed=len(answers),
           risk_errors={s:diagnosis(s) for s in lock.SPLITS}))
    freeze(score.OUT/"examples_vs_blind.json", {s:context_effect(s) for s in lock.SPLITS})
    print(len(folders),"scored folders reproduced",len(answers),"unique reviews")


if __name__=="__main__":
    main()
