"""Keep the selected domains, drivers and action constant. Predict and score only Task 1."""
import argparse
import json
from pathlib import Path
import re
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.combined_release import run as active
from experiments.domain_lock import core as prior
from experiments.domain_lock.core import DOM, DRV, INT, LEV, SPLITS, check, freeze, lock, compare, review, score
from experiments.level_lock import snapshot
from common import validate_prediction

OUT = snapshot.OUT
RUN = OUT.name
MANIFEST = OUT / "manifest.json"
FIXED = (DOM, DRV, INT)
PIN = "fd177e94fc78906eb639d44d81ebc61fcf06342d98b577704350be96d7bb9422"
STATIC = "ad326cab6cfb53565b89ea755a79bf5838a8fa41dc44212fc0067cf4a9d95741"


def static():
    check(lock.digest(snapshot.FILE) == STATIC, "Different static predictions")
    obj = json.loads(snapshot.FILE.read_text())
    check(lock.digest(snapshot.STATIC) == obj["static"], "Different upstream source")
    return obj["features"]


def baseline(split):
    return {i: r[LEV] for i, r in active.load(split).items()}


def seal():
    check(lock.digest(active.MANIFEST) == PIN, "Combined selection changed")
    rows = static()
    sources = [active.ACTIVE, active.MANIFEST, snapshot.FILE, snapshot.STATIC, Path(snapshot.__file__),
               Path(__file__), OUT / "protocol.md", score.GROUP_FILE]
    splits = {}
    for s in SPLITS:
        original = active.load(s)
        check(original.keys() <= rows.keys(), "Incomplete static coverage")
        sources.extend([active.OUT / s / "combined.jsonl", active.OUT / s / "summary.json"])
        fixed = {i: {k: r[k] for k in FIXED} for i, r in original.items()}
        freeze(OUT / s / "fixed.json", fixed)
        sources.append(OUT / s / "fixed.json")
        splits[s] = dict(n=len(fixed), metrics=json.loads((active.OUT/s/"summary.json").read_text())["metrics"])
    freeze(MANIFEST, dict(run_id=RUN, base=active.RUN, fixed=FIXED, splits=splits, inputs=prior.pathmap(sources)))


def verify():
    doc = json.loads(MANIFEST.read_text())
    check(lock.digest(active.MANIFEST) == PIN and doc["run_id"] == RUN and doc["base"] == active.RUN
          and doc["fixed"] == list(FIXED), "Wrong lock")
    lock.verify_paths(doc["inputs"])
    return doc


def assemble(fixed, levels):
    check(fixed.keys() == levels.keys(), "Mismatched level IDs")
    out = {}
    for i, row in fixed.items():
        check(row.keys() == set(FIXED) and type(levels[i]) is int, "Only integer levels are allowed")
        validate_prediction({LEV: levels[i]}, "task1")
        out[i] = {LEV: levels[i], DOM: list(row[DOM]), DRV: list(row[DRV]), INT: row[INT]}
    return out


def combine(s, levels):
    check(s in SPLITS, "Unknown split")
    verify()
    fixed = json.loads((OUT / s / "fixed.json").read_text())
    original = active.load(s)
    check(fixed == {i: {k:r[k] for k in FIXED} for i,r in original.items()}, "Changed fixed fields")
    return assemble(fixed, levels)


def folder(out, prefix, name, split):
    return ROOT / "results/combined/task1" / f"{prefix}-{name}-{split}" / out.name


def evaluate(out, prefix, trials):
    doc = verify()
    check(trials.keys() == set(SPLITS) and re.fullmatch("[a-z0-9-]+", prefix), "Unexpected cohorts or prefix")
    arms = trials["gate"].keys()
    check({"baseline","candidate"} <= arms and all(re.fullmatch("[a-z0-9_-]+", a) for a in arms), "Bad arms")
    for s in SPLITS:
        check(trials[s].keys() == arms and trials[s]["baseline"] == baseline(s), "Different comparator")
        # Store only levels. Independent selected fields are kept and checked in one immutable file.
        pinned = json.loads((OUT / s / "fixed.json").read_text())
        combine(s, trials[s]["baseline"])
        for arm in trials[s].values():
            assemble(pinned, arm)
        freeze(out / s / "levels.json", trials[s])
    groups = lock.indexed(score.GROUP_FILE)
    folds = review.cohorts()[2]
    summaries = {}
    for s in SPLITS:
        original = active.load(s)
        raw_path = ROOT / "data/raw" / ("dev.jsonl" if s == "dev" else "train.jsonl")
        gold = lock.indexed(raw_path)
        results = json.loads((out / s / "levels.json").read_text())
        ids = sorted(original)
        fixed = json.loads((OUT / s / "fixed.json").read_text())
        n, w = compare.weights(ids, groups)
        y = np.array([gold[i][LEV] for i in ids])
        old = np.abs(np.array([original[i][LEV] for i in ids])-y)
        meta = dict(run_id=out.name, frozen=RUN, n=len(ids), groups=n, seed=731, draws=len(w),
                    unchanged={t:v for t,v in doc["splits"][s]["metrics"].items() if t != "task1"},
                    scores={}, vs_baseline={})
        for name, values in results.items():
            assembled = assemble(fixed, values)
            check(all(all(row[k] == original[i][k] for k in FIXED) for i,row in assembled.items()),
                  "Unrelated task changed")
            dest = folder(out, prefix, name, s)
            cfg = dict(task="task1", model="combined", run_id=out.name, cohort=s,
                       split="dev" if s=="dev" else "train-cv", arm=name, frozen=RUN,
                       source_run=active.RUN, data_file=active.rel(raw_path),
                       excluded_ids=sorted(gold.keys() - original.keys()))
            report = active.evaluator_run(dest, cfg, LEV, dict(sorted(values.items())))
            loss = np.abs(np.array([values[i] for i in ids])-y)
            gain = old-loss
            mae = report["task1_mae"]
            check(report["complete"] and report["n_total"] == len(ids) and abs(loss.mean()-mae)<1e-12,
                  "Scoring mismatch")
            meta["scores"][name] = mae
            meta["vs_baseline"][name] = dict(compare.contrast(gain, ids, w),
                total=int(loss.sum()), exact=int((loss==0).sum()), large=int((loss>=2).sum()),
                tied_changes=[i for i,d in zip(ids,gain) if not d and values[i]!=original[i][LEV]],
                gain_by_fold={str(f): int(sum(d for d,i in zip(gain,ids) if folds.get(i,-1)==f))
                              for f in sorted({folds.get(i,-1) for i in ids})})
        check(meta["scores"]["baseline"] == doc["splits"][s]["metrics"]["task1"], "Wrong prior score")
        freeze(out / s / "summary.json", meta)
        summaries[s] = meta
    return summaries


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal", action="store_true")
    if parser.parse_args().seal:
        seal()
    print(verify()["splits"])
