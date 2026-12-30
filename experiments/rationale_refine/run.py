"""Review disputed frozen predictions using only approved visible example explanations."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import random
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs import run as api
from experiments.evidence_pairs.run import by_id, DOM as D, DRV as R, LEV as L, NONE, cli, freeze
from common import load_jsonl

RUN = "20261230-rationale-v1"
OUT = ROOT / "results/analysis/rationale-refine" / RUN
PROMPT = ROOT / "prompts/single/rationale_refine_v1.md"
VERIFY = ROOT / "results/analysis/cross-task/20261230-verify-v1"
SOURCES = ROOT / "results/analysis/intervention-lab/20261230-policy-pairs-v1/sources.jsonl"
ORIGIN = Path("results/analysis/severity-override/20261207-astra-ultra/tune")
SIZES = {"gate": 253, "dev": 143}
VIEWS = {D: ("domain_z", "ds_z", "astra_domains", "expert_domain"),
         R: ("driver_z", "astra_drivers", "expert_driver")}
MAX_JOBS = 60


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def disputed(r, x):
    material = r[L] > 1 or r[D] != NONE[D] or r[R] != NONE[R]
    return material and any(x[f] and set(x[f]) != set(r[k]) for k in VIEWS for f in VIEWS[k])


def eligible(i, shots, tune, folds, groups):
    return (i in tune and len(shots) == len(set(shots)) == 10 and set(shots) <= tune.keys()
            and all(folds[j] != folds[i] and groups[j] != groups[i] for j in shots))


def bank_from(source, tune, folds, groups):
    bank, history = {}, {}
    for field, name in ((D, "domains"), (R, "drivers")):
        folder = source / ORIGIN / name
        index = by_id(folder / "input-index.jsonl")
        predictions = by_id(folder / "predictions.jsonl")
        raw = {}
        for row in load_jsonl(folder / "raw_responses.jsonl"):
            i = row["example_id"]
            if row["status"] == "ok" and i in tune:
                check(i not in raw, "Repeated answer")
                raw[i] = row["output"].get("reasoning", "")
        for i in sorted(tune):
            shots = index[i]["shot_ids"]
            if not eligible(i, shots, tune, folds, groups):
                continue
            why = " ".join(raw[i].split())
            if why and set(predictions[i][field]) == set(tune[i][field]):
                bank.setdefault(i, {})[field] = dict(labels=sorted(tune[i][field]), basis=why[:420])
                history.setdefault(i, {})[field] = shots
    return bank, history


def partition(ids, base, group):
    queue = sorted(ids, key=lambda i: (sorted(base[i][D]), sorted(base[i][R]), api.digest(i)))
    while queue:
        batch = []
        for i in queue.copy():
            if group[i] not in {group[j] for j in batch}:
                batch.append(i)
                queue.remove(i)
            if len(batch) == 5:
                break
        yield batch


def render(prompt, rows, batch, bank, chosen):
    examples = []
    for i in chosen:
        item = api.trajectory(rows[i])
        for k, value in bank[i].items():
            item[k] = value["labels"]
            item[k + "_justification"] = value["basis"]
        examples.append(item)
    targets = {"slot" + str(j): api.trajectory(rows[i]) for j, i in enumerate(batch)}
    msg = prompt + "\n" + api.encoded(dict(examples=examples, test=targets))
    return msg, api.obj({k: api.obj(api.FIELDS) for k in targets})


def prepare():
    source = Path(os.environ.get("AGENTRISK_SOURCE", ROOT))
    ids = json.loads(api.FIXED.read_text())["levels"]
    groups = {i: v["scenario_group"] for i, v in by_id(api.GROUPS).items()}
    folds = json.loads((ROOT / api.FOLDS).read_text())["folds"]
    train = by_id(ROOT / "data/raw/train_tune_01.jsonl")
    tune = {i: train[i] for i in ids["tune"]}
    check(len(tune) == 181 and all(folds[i] in (0, 1) for i in tune), "Unexpected tuning set")
    bank, history = bank_from(source, tune, folds, groups)
    pool = sorted(bank)
    counts = Counter(k for v in bank.values() for k in v)
    check(counts == {D: 59, R: 53}, "Changed demonstration pool")
    static = by_id(SOURCES)
    jobs, active = {}, {}
    rows = {i: api.trajectory(v) for i, v in tune.items()}
    prompt = PROMPT.read_text()
    for split, n in SIZES.items():
        base = by_id(VERIFY / split / "selected.jsonl")
        check(len(base) == n and base.keys() == ids[split].keys(), "Evaluation cohort mismatch")
        check(not {groups[i] for i in tune} & {groups[i] for i in base}, "Target group overlap")
        split_file = ROOT / "data/raw" / ("dev.jsonl" if split == "dev" else "train.jsonl")
        rows.update({i: api.trajectory(v) for i, v in by_id(split_file).items() if i in base})
        targets = active[split] = sorted(i for i in base if disputed(base[i], static[i]))
        vec = api.retrieval_vectors(rows, pool, targets)
        for fold in sorted({folds.get(i, -1) for i in targets}):
            check(fold in ((2, 3, 4) if split == "gate" else (-1,)), "Unexpected fold")
            subset = [i for i in targets if folds.get(i, -1) == fold]
            for j, batch in enumerate(partition(subset, base, groups)):
                shots = api.choose(batch, pool, vec, bank, groups, True)
                check(set(shots) <= bank.keys() and len({groups[i] for i in batch+shots})
                      == len(batch+shots), "Cross-scenario contamination")
                msg, schema = render(prompt, rows, batch, bank, shots)
                key = f"{split}-{fold}-{j:03}"
                meta = dict(split=split, targets=batch, fold=fold, shots=shots, sha256=api.digest(msg))
                jobs[key] = meta, msg, schema
    check(len(jobs) <= MAX_JOBS, "Batch budget exceeded")
    manifest = dict(run_id=RUN, model="gpt-6.2-astra", options=cli.OPTIONS, fields=api.FIELDS,
                    origin=str(ORIGIN), bank_sha256=api.digest(api.encoded(bank)), counts=dict(counts),
                    source={str(p.relative_to(ROOT)):cli.digest(p.read_bytes()) for p in
                            (Path(__file__).resolve(), PROMPT, OUT/"protocol.md", SOURCES, api.FIXED,
                             Path(api.__file__).resolve(), Path(cli.__file__).resolve(),
                             *(VERIFY/s/"selected.jsonl" for s in SIZES))}, active=active,
                    history=history, jobs={k:v[0] for k,v in jobs.items()})
    return jobs, rows, manifest


def collect(key, job, rows):
    if cli.ABORT.is_set():
        return "stopped"
    meta, msg, schema = job
    claim = OUT / "attempts" / (key + ".json")
    if claim.exists():
        return "attempted"
    with claim.open("x") as stream:
        stream.write(api.encoded(dict(sha256=meta["sha256"])) + "\n")
    try:
        rec = {}
        output = cli.call(msg, rec, output_schema=schema)
        votes = api.parse(output, meta, rows)
        check(set(rec["item_types"]) <= {"agent_message", "reasoning"}, "Unexpected event")
        freeze(OUT / "votes" / (key+".json"), dict(votes=votes, sha256=meta["sha256"], **rec))
        return "ok"
    except (RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
        # No raw trajectory, visible quote or provider text goes into the repository.
        limit = any(s in str(exc).lower() for s in ("rate limit","usage limit","quota","429","limit reached"))
        if limit or isinstance(exc, RuntimeError) or cli.ABORT.is_set():
            cli.ABORT.set()
        reason = "limit" if limit else type(exc).__name__
        freeze(OUT / "failures" / (key+".json"), dict(reason=reason))
        return reason


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--run", action="store_true")
    args = p.parse_args()
    jobs, rows, manifest = prepare()
    print("Batches", len(jobs), "targets", {k:len(v) for k,v in manifest["active"].items()},
          "demo counts", manifest["counts"], flush=True)
    if not args.run:
        return
    freeze(OUT / "requests.json", manifest)
    freeze(OUT / "runtime.json", dict(version=api.version(), options=cli.OPTIONS, workers=3))
    (OUT / "attempts").mkdir(exist_ok=True)
    keys = list(sorted(jobs))
    random.Random(731).shuffle(keys)
    with ThreadPoolExecutor(max_workers=3) as pool:
        tasks = {pool.submit(collect, k, jobs[k], rows):k for k in keys}
        for j, f in enumerate(as_completed(tasks),1):
            print(j, len(tasks), tasks[f], f.result(), flush=True)
    if cli.ABORT.is_set():
        raise SystemExit("Execution stopped. Progress saved.")


if __name__ == "__main__":
    main()
