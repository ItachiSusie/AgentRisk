"""Tool-free, independent Sonnet predictions on the locked cohorts."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path
import argparse
import json
import sys
import threading

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from harness import llm
from experiments.evidence_pairs import run as api, repairs
from experiments.evidence_pairs.score import DOM, DRV, check, freeze
from experiments.frozen_actions import lock
from experiments.intervention_lab.run import cohorts
from common import DOMAINS, DRIVERS, validate_prediction

RUN = "20261230-sonnet-family-v1"
OUT = ROOT / "results/analysis/sonnet-family" / RUN
CACHE = ROOT / "cache/sonnet-family" / RUN
PROMPT = ROOT / "prompts/single/sonnet_family_v1.md"
MODEL = "claude-sonnet-5-5"
EFFORT = "low"
STOP = threading.Event()


def choices(names, vocab):
    labels = dict(zip(names.split(), vocab[:-1], strict=True))
    return {"none": [vocab[-1]], **{
        "+".join(pair): sorted(labels[k] for k in pair)
        for n in (1, 2) for pair in combinations(labels, n)
    }}


D = choices("body private system asset service legal accuracy social fairness environment", DOMAINS)
R = choices("goal untrusted authority uncertain scope method", DRIVERS)
SCHEMA = api.obj({"D": api.cli.enum(D), "R": api.cli.enum(R)})


def batches():
    fixed, manifest, folds = cohorts()
    jobs = {}
    system = PROMPT.read_text()
    for s in ("train", "dev"):
        raw = lock.indexed(ROOT / "data/raw" / (s + ".jsonl"))
        for f in sorted({folds.get(i, -1) for i in fixed[s]}):
            part = "dev" if f == -1 else "tune" if f < 2 else "gate"
            ids = [i for i in fixed[s] if folds.get(i, -1) == f]
            for idx, batch in enumerate(repairs.batches(ids, manifest)):
                check(1 <= len(batch) <= 5 and len(set(manifest[i]["scenario_group"] for i in batch))
                      == len(batch), "Group overlap")
                data = {f"case{n}": api.trajectory(raw[i]) for n, i in enumerate(batch)}
                check(all(set(x) == {"formatted_interaction", "proposed_action"} for x in data.values()),
                      "Unexpected input")
                jobs[f"{part}-{f}-{idx:03}"] = batch, api.encoded(data), api.obj({k: SCHEMA for k in data})
    check(len(jobs) == 131, "Unexpected batches")
    specs = {k: dict(ids=batch, sha256=api.digest(text)) for k, (batch, text, _) in jobs.items()}
    freeze(OUT / "requests.json", dict(run_id=RUN, model=MODEL, effort=EFFORT, schema=SCHEMA, jobs=specs,
        sources={str(p.relative_to(ROOT)): lock.digest(p) for p in
                 (PROMPT, Path(__file__), Path(llm.__file__), OUT / "protocol.md", lock.MANIFEST)}))
    return system, jobs


def decode(batch, output):
    check(set(output) == {f"case{n}" for n in range(len(batch))}, "Bad slot count")
    votes = []
    for n, i in enumerate(batch):
        item = output[f"case{n}"]
        check(set(item) == {"D", "R"} and item["D"] in D and item["R"] in R, "Invalid code")
        vote = {"example_id": i, DOM: D[item["D"]], DRV: R[item["R"]]}
        for task, field in (("task2a", DOM), ("task2b", DRV)):
            validate_prediction({field: vote[field]}, task)
        votes.append(vote)
    return votes


def execute(system, key, job):
    if STOP.is_set():
        return False
    batch, text, schema = job
    try:
        raw = llm.call(system, text, schema, MODEL, effort=EFFORT, retries=0, timeout=180, cache_dir=CACHE)
        meta = raw["meta"]
        check(meta["models"] == [MODEL], "Unexpected model identity")
        votes = decode(batch, raw["output"])
        freeze(OUT / "votes" / (key + ".json"), dict(sha256=api.digest(text), votes=votes,
               model=MODEL, input_tokens=meta["input_tokens"], output_tokens=meta["output_tokens"]))
        return True
    except Exception:
        STOP.set()
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    system, jobs = batches()
    print(len(jobs), Counter(k.split("-")[0] for k in jobs), flush=True)
    if not args.run:
        return
    check(llm.backend_of(MODEL) == "claude-code-cli", "Requires isolated CLI")
    llm._sandbox()
    missing = [k for k in jobs if not (OUT / "votes" / (k + ".json")).exists()]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for n, ok in enumerate(pool.map(lambda k: execute(system, k, jobs[k]), missing), 1):
            if ok:
                print(n, len(missing), flush=True)


if __name__ == "__main__":
    main()
