"""Score full cohorts after sealing the vote sets. No model calls or Task 1/3 outputs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.rationale_refine.run import (SIZES, VERIFY, SOURCES, OUT, RUN, MAX_JOBS, D, R, NONE,
                                               api, by_id, check, freeze, disputed, eligible)
from experiments.task2b_gpt_prompt.score import evaluator_run
from experiments.frozen_actions import lock
from common import jaccard, validate_prediction

ARMS = ("any", "supported", "direct", "expand", "agreed")
TASKS = {D: "task2a", R: "task2b"}


def decide(field, prior, x, vote):
    result = dict.fromkeys(ARMS, prior)
    if vote is None:
        return result
    guess = result["direct"] = vote[field]
    if not vote["quote_found"] or guess == NONE[field]:
        return result
    if prior == NONE[field] or set(prior) < set(guess):
        result["expand"] = guess
    # Count the historical Astra reviews as a single source in the stricter control.
    opus = set(x["domain_z" if field == D else "driver_z"]) == set(guess)
    ds = field == D and set(x["ds_z"]) == set(guess)
    astra = any(v and set(v) == set(guess) for v in
                (x["astra_domains" if field == D else "astra_drivers"],
                 x["expert_domain" if field == D else "expert_driver"]))
    if opus or ds:
        result["supported"] = guess
        if int(opus) + int(ds) + int(astra) >= 2:
            result["agreed"] = guess
    return result


def read_votes(partial):
    manifest = json.loads((OUT / "requests.json").read_text())
    check(manifest["run_id"] == RUN and len(manifest["jobs"]) <= MAX_JOBS, "Wrong manifest")
    for rel, sha in manifest["source"].items():
        check(api.cli.digest((ROOT / rel).read_bytes()) == sha, f"Changed {rel}")
    folds = json.loads((ROOT / api.FOLDS).read_text())["folds"]
    group = {i: r["scenario_group"] for i, r in by_id(api.GROUPS).items()}
    tune = json.loads(api.FIXED.read_text())["levels"]["tune"]
    for i, fields in manifest["history"].items():
        check(all(eligible(i, shots, tune, folds, group) for shots in fields.values()), "Foreign example")
    planned = {split: set() for split in SIZES}
    votes = {split: {} for split in SIZES}
    files = {f.stem for f in (OUT / "votes").glob("*.json")}
    jobs = manifest["jobs"]
    check(files <= jobs.keys() and (partial or files == jobs.keys()), "Unexpected or incomplete votes")
    usage = Counter()
    for key, job in jobs.items():
        split, batch, shots = job["split"], job["targets"], job["shots"]
        check(0 < len(batch) <= 5 and len(shots) == api.SHOTS
              and set(shots) <= manifest["history"].keys()
              and all(folds.get(i, -1) == job["fold"] for i in batch)
              and len({group[i] for i in batch+shots}) == len(batch+shots)
              and not planned[split].intersection(batch), "Invalid target or shot")
        planned[split].update(batch)
        if key not in files:
            continue
        result = json.loads((OUT / "votes" / (key+".json")).read_text())
        check(result["sha256"] == job["sha256"], "Unmatched response")
        check(set(result["item_types"]) <= {"reasoning", "agent_message"}, "Unexpected action")
        check([v["example_id"] for v in result["votes"]] == batch, "Wrong order")
        usage.update(result["usage"])
        for row in result["votes"]:
            check(type(row["quote_found"]) is bool, "Missing evidence marker")
            for k, task in TASKS.items():
                validate_prediction({k: row[k]}, task)
            votes[split][row["example_id"]] = row
    for s in SIZES:
        check(sorted(planned[s]) == manifest["active"][s], "Activation list mismatch")
    return votes, planned, dict(complete=len(files)==len(jobs), planned=len(jobs),
                                saved=len(files), usage=dict(usage), skipped=sorted(jobs.keys()-files))


def score_split(split, votes, planned, static, group):
    base = by_id(VERIFY / split / "selected.jsonl")
    pins = lock.frozen(split)
    check(base.keys() == pins.keys() and all(base[i][k] == v for i, p in pins.items() for k,v in p.items()),
          "Task 1 or Task 3 lock mismatch")
    ids = sorted(base)
    check(len(base) == SIZES[split] and planned == {i for i, r in base.items() if disputed(r, static[i])},
          "Activation differs from protocol")
    predictions = {field: {arm:{} for arm in ARMS} for field in TASKS}
    for i, row in sorted(base.items()):
        for field in TASKS:
            for arm, labels in decide(field, row[field], static[i], votes.get(i)).items():
                predictions[field][arm][i] = labels
    # Only now load references. Each arm is defined on the same full ID set.
    data_file = "data/raw/" + ("train" if split == "gate" else "dev") + ".jsonl"
    gold = by_id(ROOT / data_file)
    clusters, indices = np.unique([group[i] for i in ids], return_inverse=True)
    n = len(clusters)
    weights = np.random.default_rng(731).multinomial(n, np.full(n, 1./n), size=5000)[:,indices]
    out = dict(n=len(ids), groups=n, planned=len(planned), answered=len(votes),
               grounded=sum(row["quote_found"] for row in votes.values()), tasks={})
    for field, task in TASKS.items():
        results = out["tasks"][task] = {}
        for arm, pred in predictions[field].items():
            config = dict(run_id=RUN, task=task, arm=arm, model="combined", cohort=split,
                          split="train-cv" if split == "gate" else "dev", data_file=data_file,
                          excluded_ids=sorted(gold.keys()-base.keys()), experiment=str(OUT.relative_to(ROOT)),
                          baseline=str((VERIFY/split/"selected.jsonl").relative_to(ROOT)),
                          task13_lock=lock.RUN)
            path = ROOT / "results/combined" / task / f"rationale-refine-{arm}-{split}" / RUN
            metric = evaluator_run(path, config, field, pred)
            value = metric[task + "_mean_jaccard"]
            scores = np.array([jaccard(pred[i], gold[i][field]) for i in ids])
            check(metric["complete"] and len(scores) == metric["n_success"]
                  and abs(scores.mean()-value)<1e-12, "Evaluator drift")
            if arm == "any":
                anchor = scores
            delta = scores-anchor
            draws = (weights @ delta)/weights.sum(axis=1)
            lo95, lo90, hi90, hi95 = np.quantile(draws,[.025,.05,.95,.975]).tolist()
            results[arm] = dict(mean=value, vs_any=float(delta.mean()), ci90=[lo90,hi90], ci95=[lo95,hi95],
                                changed=sum(set(pred[i])!=set(base[i][field]) for i in ids),
                                better=int((delta>0).sum()), worse=int((delta<0).sum()))
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--partial", action="store_true", help="Finalize interrupted coverage using baseline fallback")
    votes, planned, run = read_votes(parser.parse_args().partial)
    static = by_id(SOURCES)
    group = {i:r["scenario_group"] for i,r in by_id(api.GROUPS).items()}
    results = {}
    for s in SIZES:
        results[s] = score_split(s, votes[s], planned[s], static, group)
        print(s, "votes", len(votes[s]), "of", len(planned[s]))
        for task, entries in results[s]["tasks"].items():
            print(task, {k:round(v["mean"],5) for k,v in entries.items()})
    freeze(OUT / "summary.json", dict(run_id=RUN, run=run, splits=results,
                                      score_sha256=api.cli.digest(Path(__file__).read_bytes())))


if __name__ == "__main__":
    main()
