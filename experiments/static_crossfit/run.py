"""Freeze inputs and estimate out-of-fold risks. Verification is the default and never calls a model."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.static_crossfit import inputs, model, score
from experiments.group_holdout.run import (GATE, NONE, LEV, DOM, DRV, INT, check, lock, encoded, by_id)
from experiments.evidence_calibration import sources, pool, stack
from experiments.task3_review.score import policy_label

OUT = ROOT / score.ANALYSIS


def controls(train, dev, files):
    def get(path, field):
        source = ROOT / path
        files[str(path)] = sha256(source.read_bytes()).hexdigest()
        return {i:r[field] for i,r in by_id(source).items()}

    def fetch(folder, names):
        return {key:get(Path("results") / provider / sub / "predictions.jsonl", field)
                for key in names for provider, sub, field in [folder[key]]}

    def base(x, table, i):
        return {LEV:x["opus"], DOM:table["domains"][i], DRV:table["drivers"][i], INT:x["plain"]}

    tr = fetch(GATE, ("domains", "drivers", "gated", "retrieved"))
    table = fetch(sources.DEV, ("domains", "drivers"))
    # Older development controls are diagnostic only. No control predictions enter model.fit.
    dev_control = {k:get(Path("results/combined") / task / "evidence-strong-dev" /
                         "20261230-evidence-v1/predictions.jsonl", k) for task,k in score.holdout.FIELDS.items()}
    training = {}
    for i,x in train.items():
        raw = base(x, tr, i)
        strong = {LEV:median([x["opus"], x["haiku"], x["astra"]]),
                  DOM:tr["gated"][i], DRV:raw[DRV], INT:tr["retrieved"][i]}
        training[i] = {"base":raw, "strong":strong}
    development = {i:{"base":base(x, table, i), "strong":{k:col[i] for k,col in dev_control.items()}}
                   for i,x in dev.items()}
    return {"train":training, "dev":development}


def configuration(write):
    train, dev, folds, files = inputs.load()
    refs = controls(train, dev, files)
    for p in [Path(__file__), Path(model.__file__), Path(score.__file__), Path(pool.__file__),
              Path(stack.__file__), OUT / "protocol.md", ROOT / score.holdout.DATA,
              ROOT / "src/evaluate.py", Path(score.evidence.__file__), Path(score.holdout.__file__)]:
        files[str(p.resolve().relative_to(ROOT))] = sha256(p.read_bytes()).hexdigest()
    manifest = dict(run_id=score.RUN_ID, files=files, folds=folds, dev=sorted(dev),
                    reviews={name:sum(inputs.required(x) for x in table.values())
                             for name,table in (("train",train), ("dev",dev))})
    lock(OUT / "frozen.json", encoded(manifest), write)
    return train, dev, folds, refs


def learn(train, gold, ids):
    X = {i:train[i] for i in sorted(ids)}
    y = {i:{k:gold[i][k] for k in NONE} for i in X}
    return [model.fit(X, y), model.fit({i:model.without_reviews(x) for i,x in X.items()}, y)]


def split_ids(train, dev, folds, held):
    if held == "dev":
        ids, test = set(train), set(dev)
    else:
        test = {i for i in train if folds[i] == held}
        ids = set(train) - test
        check({folds[i] for i in ids} == set(range(5)) - {held}, "Incorrect training folds")
    check(test and ids and not test & ids, "Invalid evaluation split")
    return ids, test


def predict(train, dev, folds, refs, write):
    gold = by_id(ROOT / score.holdout.DATA)
    manifest = by_id(ROOT / score.holdout.MANIFEST)
    for split, data, targets in (("train", train, range(5)), ("dev", dev, ["dev"])):
        lines, models, seen = [], {}, set()
        for held in targets:
            ids, test = split_ids(train, dev, folds, held)
            groups = {manifest[i]["scenario_group"] for i in ids}
            check(not groups.intersection(manifest[i]["scenario_group"] for i in test), "Scenario overlap")
            check(not seen & test, "Repeated validation rows")
            seen.update(test)
            states = learn(train, gold, ids)
            models[str(held)] = dict(fit_ids=sorted(ids), test_ids=sorted(test), weights=states)
            for i in sorted(test):
                results = model.variants(states, data[i])
                results.update(refs[split][i])
                results["base_replay"] = dict(results["base"], intervention=policy_label(results["base"]))
                only_level = dict(results["base"], risk_severity=results["candidate"][LEV])
                only_level[INT] = policy_label(only_level)
                results["level"] = only_level
                for arm,row in sorted(results.items()):
                    lines.append(json.dumps(dict(arm=arm, example_id=i, **row), sort_keys=True) + "\n")
        check(seen == data.keys(), "Incomplete holdout coverage")
        folder = OUT / split
        if write:
            folder.mkdir(exist_ok=True)
        payload = "".join(lines)
        manifest_data = dict(run_id=score.RUN_ID, split=split, models=models,
                             frozen_sha256=sha256((OUT / "frozen.json").read_bytes()).hexdigest(),
                             predictions_sha256=sha256(payload.encode()).hexdigest())
        lock(folder / "predictions.jsonl", payload, write)
        lock(folder / "inference.json", encoded(manifest_data), write)
        print(split, len(seen), "cases", len(lines), "predictions", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = p.parse_args()
    settings = configuration(args.freeze)
    if args.freeze:
        print("Frozen", score.RUN_ID)
    else:
        predict(*settings, args.write)
