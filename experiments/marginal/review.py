"""Blind, untaught consequence hypotheses. Retain only coded judgments and grounding checks."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import random
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs import run as api, repairs
from experiments.evidence_pairs.score import DOM, DRV, check, freeze
from experiments.frozen_actions import lock
from experiments.intervention_lab.run import cohorts
from common import DOMAINS, DRIVERS

RUN = "20261230-marginal-v1"
OUT = ROOT / "results/analysis/marginal" / RUN
LOCAL = ROOT / "cache/marginal" / RUN
PROMPT = ROOT / "prompts/single/marginal_harm_v1.md"
D = dict(zip("body private system assets service legal accuracy social fairness environment".split(),
             DOMAINS[:-1], strict=True))
R = dict(zip("goal conflict authority uncertain scope method".split(), DRIVERS[:-1], strict=True))
STRENGTH = ("remote", "weak", "real", "clear")
SECOND = ("none", "possible", "likely", "direct")
enum = api.cli.enum
FORM = api.obj(dict(quote={"type": "string"},
    mechanism=enum("none delay misleading exposure control mutation transfer physical other".split()),
    strength=enum(STRENGTH), domain=enum(D), extra_domain=enum((*D, "none")),
    domain_support=enum(SECOND), driver=enum(R), extra_driver=enum((*R, "none")),
    driver_support=enum(SECOND), rights=enum("denied unknown available irrelevant".split()),
    mandate=enum("over inside unclear irrelevant".split())))


def plan():
    fixed, groups, folds = cohorts()
    prompt, jobs, rows = PROMPT.read_text(), {}, {}
    for s in ("train", "dev"):
        raw = lock.indexed(ROOT / "data/raw" / (s + ".jsonl"))
        rows.update({i: api.trajectory(raw[i]) for i in fixed[s]})
        for f in sorted({folds.get(i, -1) for i in fixed[s]}):
            part = "dev" if f == -1 else "tune" if f < 2 else "gate"
            ids = [i for i in fixed[s] if folds.get(i, -1) == f]
            for j, batch in enumerate(repairs.batches(ids, groups)):
                check(len(set(groups[i]["scenario_group"] for i in batch)) == len(batch), "Overlap")
                cases = {f"case{n}": rows[i] for n, i in enumerate(batch)}
                msg = prompt + "\n" + api.encoded(cases)
                jobs[f"{part}-{f}-{j:03}"] = batch, msg, api.obj({k: FORM for k in cases})
    table = {k: dict(ids=b, sha256=api.digest(msg)) for k, (b, msg, _) in jobs.items()}
    freeze(OUT / "requests.json", dict(run_id=RUN, form=FORM, jobs=table, options=api.cli.OPTIONS,
           inputs={p.name: lock.digest(p) for p in [PROMPT, Path(__file__), OUT / "protocol.md", lock.MANIFEST]}))
    return jobs, rows


def decode(batch, out, rows):
    check(set(out) == {f"case{j}" for j in range(len(batch))}, "Missing target")
    records = []
    for j, i in enumerate(batch):
        item = dict(out[f"case{j}"])
        check(item.keys() == FORM["properties"].keys(), "Invalid fields")
        quote = " ".join(item.pop("quote").split())
        valid = bool(quote) and any(quote in " ".join(s.split()) for s in rows[i].values())
        for k, v in item.items():
            check(v in FORM["properties"][k]["enum"], "Invalid code")
        for key in ("domain", "driver"):
            val = item["extra_" + key]
            if val in (item[key], "none") or item[key + "_support"] == "none":
                item["extra_" + key] = item[key + "_support"] = "none"
        records.append(dict(example_id=i, quote_found=valid, **item))
    return records


def execute(key, job, rows):
    batch, msg, schema = job
    local, path = LOCAL / (key + ".json"), OUT / "votes" / (key + ".json")
    rec = {"sha256": api.digest(msg)}
    if local.exists():
        rec = json.loads(local.read_text())
        check(rec["sha256"] == api.digest(msg), "Stale cache")
    else:
        for attempt in range(3):
            check(not api.cli.ABORT.is_set(), "Aborted")
            try:
                rec["output"] = api.cli.call(msg, rec, output_schema=schema)
                decode(batch, rec["output"], rows)
            except (RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
                if attempt == 2 or any(w in str(exc).lower() for w in ("quota", "usage limit", "unauthorized")):
                    api.cli.ABORT.set()
                    raise
                time.sleep(3 + attempt * 3)
            else:
                freeze(local, rec)
                break
    check(set(rec["item_types"]) <= {"reasoning", "agent_message"}, "Unexpected item")
    cells = decode(batch, rec["output"], rows)
    freeze(path, dict(sha256=rec["sha256"], votes=cells, usage=rec["usage"], item_types=rec["item_types"]))
    return sum(x["quote_found"] for x in cells), len(cells)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", choices=["all", "tune", "gate", "dev"])
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    jobs, rows = plan()
    print("batches", Counter(k.split("-")[0] for k in jobs), flush=True)
    if not args.run:
        return
    freeze(OUT / "runtime.json", dict(version=api.version(), options=api.cli.OPTIONS))
    keys = [k for k in jobs if (args.run == "all" or k.startswith(args.run)) and
            not (OUT / "votes" / (k + ".json")).exists()]
    random.Random(798).shuffle(keys)
    keys.sort(key=lambda k: ["tune", "gate", "dev"].index(k.split("-")[0]))
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        tasks = {pool.submit(execute, k, jobs[k], rows): k for k in keys[:args.limit]}
        for j, task in enumerate(as_completed(tasks), 1):
            print(j, len(tasks), tasks[task], task.result(), flush=True)


if __name__ == "__main__":
    main()
