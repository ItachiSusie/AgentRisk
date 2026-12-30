"""Re-use immutable Task 1 outputs. Evaluation examples provide predictions only."""
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"src")]
from experiments.static_crossfit import inputs as static, model
from experiments.evidence_calibration import review
from experiments.group_holdout.run import LEV, DOM, DRV, INT, NONE, check, encoded, lock, by_id
from common import validate_prediction

RUN = "20261230-fixed-v1"
OUT = ROOT / "results/analysis/fixed-level" / RUN
TASK1 = {
    "gate": ("transfer-candidate-gate/20261230-transfer-v1",
             "207909bfefa82ebffd4143c1b29bb4c32a2bb9f04f37bf678b1e33d4cb8305d1"),
    "dev": ("static-candidate-dev/20261230-static-v1",
            "255194efd7c07133186628052d0a89a7adfdc971ff8a804d9f844fd748a397a6"),
}
RAW = {"tune":"train_tune_01", "gate":"train_gate_234", "dev":"dev"}
CONTROL = {"gate":"transfer-candidate-gate/20261230-transfer-v1",
           "dev":"protected-isolated-dev/20261230-protected-v2"}
CHANNELS = ("domain", "driver", "intervention")
KEYS = ("opus","haiku","astra","domains","drivers","deepseek","plain","domain_z","driver_z",
        "astra_domains","astra_drivers","astra_alt_domains","astra_alt_drivers")


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def raw(split):
    return ROOT / "data/raw" / (RAW[split]+".jsonl")


def references():
    return by_id(raw("tune"))


def clean_review(row):
    return {k:row[k] for k in (LEV,DOM,DRV,INT)} if row else None


def load():
    train, dev, folds, files = static.load()
    tune = {i:x for i,x in train.items() if folds[i] in (0,1)}
    gate = {i:x for i,x in train.items() if folds[i] in (2,3,4)}
    groups = by_id(ROOT / "data/raw/split_manifest.jsonl")
    scopes = {name:{groups[i]["scenario_group"] for i in rows}
              for name,rows in (("tune",tune),("gate",gate),("dev",dev))}
    check(len(set().union(*scopes.values())) == sum(map(len,scopes.values())), "Scenario leakage")
    check([len(tune),len(gate),len(dev)] == [181,253,143], "Cohort changed")
    # Calibration-only proxies must not use previous five-fold models trained with gate labels.
    gold = references()
    check(gold.keys().isdisjoint(gate) and gold.keys().isdisjoint(dev), "Invalid supervision")
    levels = {}
    for f in (0,1):
        fit = {i:x for i,x in tune.items() if folds[i] != f}
        state = model.fit(fit, {i:{k:gold[i][k] for k in NONE} for i in fit})
        levels.update({i:model.predict(state,x)[LEV] for i,x in tune.items() if folds[i] == f})
    for split,(run, h) in TASK1.items():
        path = ROOT / "results/combined/task1" / run / "predictions.jsonl"
        check(digest(path)==h, "Task 1 prediction file changed")
        saved = by_id(path)
        check(saved.keys() == (gate if split=="gate" else dev).keys(), "Task 1 membership changed")
        levels.update({i:r[LEV] for i,r in saved.items()})
        files[str(path.relative_to(ROOT))] = h

    result = {}
    for split, records in (("tune",tune),("gate",gate),("dev",dev)):
        X, reviews = review.load(split)
        check(X.keys()==records.keys(), "Inconsistent inputs")
        result[split] = {}
        for i,r in sorted(X.items()):
            x = {k:r[k] for k in KEYS}
            x.update(level=levels[i], **{v:clean_review(reviews.get((v,i))) for v in review.VIEWS})
            x.update({"expert_"+k:None for k in CHANNELS})
            validate_prediction({LEV:x["level"]}, "task1")
            result[split][i] = x
        if split != "tune":
            for task,key,name in (("task2a",DOM,"domains"),("task2b",DRV,"drivers"),("task3",INT,"plain")):
                prior = ROOT / "results/combined" / task / CONTROL[split] / "predictions.jsonl"
                rows = by_id(prior)
                check({i:r[key] for i,r in rows.items()} == {i:r[name] for i,r in X.items()}, "Control changed")
                files[str(prior.relative_to(ROOT))] = digest(prior)
    for path in (raw("tune"),Path(__file__).resolve(), Path(model.__file__)):
        files[str(path.relative_to(ROOT))] = digest(path)
    return result, dict(run_id=RUN, sources=files, groups={s:len(g) for s,g in scopes.items()},
                        inputs={s:sha256(encoded(r).encode()).hexdigest() for s,r in result.items()},
                        levels={s:{i:x["level"] for i,x in r.items()} for s,r in result.items()})


def frozen(create=False):
    rows, inputs = load()
    lock(OUT/"inputs.json", encoded(inputs),create)
    return rows
