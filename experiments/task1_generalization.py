"""Offline Task 1 audit. All stages and their predictions already existed before this run."""
from collections import defaultdict
from pathlib import Path
import json

import numpy as np

from experiments.frozen_actions import compare, lock
from experiments.level_lock import core
from experiments.static_crossfit import model
from experiments.task2b_gpt_prompt.score import evaluator_run

ROOT = lock.ROOT
RUN = "20261230-task1-generalization-v1"
PIN = "20261230-upgrade-selected-v1"
ANALYSIS = ROOT / "results/analysis"
RELEASES = ANALYSIS / "frozen-actions"
PREDICTIONS = ROOT / "results/combined/task1"
OUT = ANALYSIS / "task1-generalization" / RUN
SPLITS = ("train", "gate", "dev")
STAGES = ("level", "severity", "boundary", "upgrade")
LEV = "risk_severity"
check = lock.check


def read(path):
    return json.loads(path.read_bytes())


def partition():
    cohort = read(ANALYSIS / "group-holdout/20261230-group-v1/selection.json")
    folds = read(ROOT / "data/splits/train_cv5_folds.json")["folds"]
    groups = lock.indexed(ROOT / "data/raw/split_manifest.jsonl")
    gold = {s: lock.indexed(ROOT / f"data/raw/{s}.jsonl") for s in ("train", "dev")}
    pin = read(RELEASES / PIN / "manifest.json")
    ids = {}
    for s, info in pin["splits"].items():
        file = ROOT / info["combined"]
        check(lock.digest(file) == info["sha256"], "Changed predictions")
        ids[s] = sorted(lock.indexed(file))
    train, gate, dev = (set(ids[s]) for s in SPLITS)
    check(gate == {i for i in train if folds[i] >= 2}, "Gate membership")
    check(dev == gold["dev"].keys() and set(folds) == gold["train"].keys(), "Coverage")
    blocked = set(cohort["reviewed"]) | set(cohort["calibrated"])
    check(train == {i for i in folds if groups[i]["scenario_group"] not in blocked}, "Exclusions")
    seen = {}
    for i in set(folds) | dev:
        group = groups[i]["scenario_group"]
        check(seen.setdefault(group, folds.get(i, -1)) == folds.get(i, -1), "Group overlap")
    return ids, folds, groups, gold, set(cohort["reviewed"])


def references(ids, folds, groups):
    counts = {}
    pool = set(ids["train"])
    for name in ("level-anchor", "severity-match", "boundary-relative", "boundary-swap"):
        src = ANALYSIS / (name.split("-")[0] + "-review") / f"20261230-{name}-v1"
        refs = read(src / "requests.json")["references"]
        tables = list(refs.values()) if name == "boundary-swap" else [refs]
        n = 0
        for table in tables:
            for i, examples in table.items():
                for j in examples:
                    check(j in pool and groups[i]["scenario_group"] != groups[j]["scenario_group"],
                          f"Overlapping or ineligible reference for {i}")
                    if i in folds:
                        check(folds[i] != folds[j] and folds[j] < 2, "Wrong reference fold")
                    n += 1
        counts[name] = n
    return counts


def score(name, split, pred, gold):
    """Persist only new diagnostic comparisons. In-sample predictions are explicitly marked."""
    config = dict(task="task1", model="combined", run_id=RUN, split=split,
                  data_file="data/raw/train.jsonl", excluded_ids=sorted(gold.keys() - pred.keys()),
                  diagnostic_only=True, base=PIN)
    path = PREDICTIONS / ("generalization-" + name) / RUN
    m = evaluator_run(path, config, LEV, {i: pred[i] for i in sorted(pred)})
    check(m["complete"] and m["n_total"] == len(pred), "Incomplete calibration score")
    return m["task1_mae"]


def refit(ids, folds, gold, levels):
    x = core.static()
    train, gate, dev = (ids[s] for s in SPLITS)
    check(set(x) == set(train + dev), "Changed static inputs")

    def fit(kept):
        chosen = {i: x[i] for i in train if folds[i] in kept}
        state = model.fit(chosen, {i: gold[i] for i in chosen})
        return {i: model.predict(state, r)[LEV] for i, r in x.items()}

    full = fit(range(5))
    early = fit({0, 1})
    held = [fit(set(range(5)) - {f}) for f in range(5)]
    oof = {i: held[folds[i]][i] for i in train}
    check([full[i] for i in dev] == levels["dev"][0].tolist(), "Dev base drift")
    check([early[i] for i in gate] == levels["gate"][0].tolist(), "Gate base drift")
    check([oof[i] for i in train] == levels["train"][0].tolist(), "OOF base drift")
    return dict(in_sample_mae=score("resubstitution", "train-in-sample", {i: full[i] for i in train}, gold),
                held_out_mae=score("crossfit", "train-cv", oof, gold),
                changed_train=sum(full[i] != oof[i] for i in train),
                stable_dev=sum(all(p[i] == full[i] for p in held) for i in dev))


def trace(split, ids, gold, groups):
    arms = [read(RELEASES / f"20261230-{stage}-followup-v1" / split / "levels.json")
            for stage in STAGES]
    chain = [arms[0]["baseline"]] + [v["candidate"] for v in arms]
    check(all(v["baseline"] == chain[j] for j, v in enumerate(arms)), "Broken stage chain")
    pin = read(RELEASES / PIN / "manifest.json")["splits"][split]
    final = lock.indexed(ROOT / pin["combined"])
    check({i: row[LEV] for i, row in final.items()} == chain[-1], "Release mismatch")
    stages = np.array([[a[i] for i in ids] for a in chain])
    truth = np.array([gold[i][LEV] for i in ids])
    errors = abs(stages - truth)
    n, w = compare.weights(ids, groups)
    pairs = {}
    for a, b in [(0, 4), (0, 1), (1, 2), (2, 3), (3, 4)]:
        result = compare.contrast(errors[a] - errors[b], ids, w)
        pairs[f"{a}-{b}"] = {k: result[k] for k in ("better", "worse", "delta", "ci95")}
    checks = read(ANALYSIS / "upgrade-review/20261230-upgrade-audit-v1" / split / "checks.json")
    reasons = {i: [r for r in ("person", "scope", "profile") if checks["targets"][i][r]]
               for i in ids if chain[-1][i] != chain[-2][i]}
    profile = [i for i in ids if arms[-1]["conservative"][i] != chain[-1][i]]
    return stages, errors, dict(n=len(ids), groups=n, absolute_errors=errors.sum(1).tolist(),
                                comparisons=pairs, upgrades=reasons, profile_differences=profile)

def alternatives(stage, ids, gold, folds):
    """Hold earlier stages fixed. Show *all* tied winners to avoid picking ties on dev."""
    bank = defaultdict(list)
    for path in sorted(PREDICTIONS.glob(f"{stage}-*-train/20261230*/config.json")):
        stem = path.parent.parent.name.removesuffix("-train")
        run = path.parent.name
        pred = []
        for s in SPLITS:
            folder = PREDICTIONS / f"{stem}-{s}" / run
            config = read(folder / "config.json")
            check(config["cohort"] == s and config["run_id"] == run, "Unpaired arm")
            rows = lock.indexed(folder / "predictions.jsonl")
            check(rows.keys() == set(ids[s]), "Unexpected coverage")
            pred.append(bytes(rows[i][LEV] for i in ids[s]))
        bank[tuple(pred)].append((run, stem))
    check(bank, "No matching arms")
    truth = [np.array([gold[i][LEV] for i in ids[s]]) for s in SPLITS]
    early = np.array([folds[i] < 2 for i in ids["train"]])
    records = []
    for key, aliases in bank.items():
        loss = [abs(np.frombuffer(data, dtype=np.uint8).astype(int) - t) for data, t in zip(key, truth)]
        records.append(dict(aliases=aliases, tune=int(loss[0][early].sum()),
                            train=int(loss[0].sum()), gate=int(loss[1].sum()), dev=int(loss[2].sum())))
    pick = (f"20261230-{stage}-followup-v1", f"{stage}-followup-candidate")
    selected = next(r for r in records if pick in r["aliases"])
    best = min(r["tune"] for r in records)
    return dict(saved=sum(map(len, bank.values())), distinct=len(bank), dev_vectors=len({k[2] for k in bank}),
                selected=selected, best_tune=[r for r in records if r["tune"] == best])


def audit():
    ids, folds, groups, raw, reviewed = partition()
    gold = raw["train"] | raw["dev"]
    result = dict(run_id=RUN, pinned=PIN, references=references(ids, folds, groups),
                  resampling=dict(unit="scenario_group", seed=731, draws=5000), splits={})
    levels, losses = {}, {}
    for s in SPLITS:
        levels[s], losses[s], result["splits"][s] = trace(s, ids[s], gold, groups)
    result["refit"] = refit(ids, folds, raw["train"], levels)
    result["fold_errors"] = [losses["train"][:, [folds[i] == f for i in ids["train"]]].sum(1).tolist()
                             for f in range(5)]
    seen = np.array([groups[i]["scenario_group"] in reviewed for i in ids["dev"]])
    result["dev_reviewed"] = dict(n=int(seen.sum()), absolute_errors=losses["dev"][:, seen].sum(1).tolist(),
                                  remaining_errors=losses["dev"][:, ~seen].sum(1).tolist())
    result["alternatives"] = {stage: alternatives(stage, ids, gold, folds) for stage in STAGES}
    return result


if __name__ == "__main__":
    doc = audit()
    OUT.mkdir(parents=True, exist_ok=True)
    file = OUT / "audit.json"
    data = json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if file.exists():
        check(file.read_text() == data, "Audit changed. Use a new run ID.")
    else:
        with file.open("x") as stream:
            stream.write(data)
    print(RUN, doc["refit"], doc["fold_errors"])
