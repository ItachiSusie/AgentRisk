"""Opt-in offline adapter for Task 1. It never replays or changes other submitted tasks."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import load_jsonl, validate_prediction
from experiments.static_crossfit import inputs, model, score, transfer
from experiments.group_holdout.run import LEV, DOM, DRV, INT, by_id, check
from harness.policy import INTERVENTIONS

WEIGHTS = {
    "full": (score.ANALYSIS / "dev/inference.json", "270ab9b1f21f3966658f5eeac2e15782a74df5871dd5bb3167cedf9f3d305ea1"),
    "tune": (transfer.OUT / "frozen.json", "74bc5f1ebd91b0366e46bb3e7f313d4cb1d12e9e5ef85cfb81318457564fa183"),
}


def weights(which):
    path, expected = WEIGHTS[which]
    data = (ROOT / path).read_bytes()
    check(hashlib.sha256(data).hexdigest() == expected, "Weights changed")
    saved = json.loads(data)
    return saved["models"]["dev"]["weights"][0] if which == "full" else saved["state"]


def features(row):
    x = {k:v for k,v in row.items() if k != "example_id"}
    check(x.keys() == {*inputs.TRAIN, "astra", "impact", "mandate"}, "Unexpected features")
    for key in ("opus", "haiku", "astra"):
        validate_prediction({LEV:x[key]}, "task1")
    for key in ("domains", "deepseek"):
        validate_prediction({DOM:x[key]}, "task2a")
    validate_prediction({DRV:x["drivers"]}, "task2b")
    check(x["plain"] in INTERVENTIONS, "Unknown original intervention")
    for view in ("impact","mandate"):
        if not inputs.required(x):
            check(x[view] is None, "Unused reviews must be null")
        else:
            y = x[view]
            check(isinstance(y,dict) and y.keys() == {LEV,DOM,DRV,INT}, "Need both validated review outputs")
            check(transfer.policy_label(y) == y[INT], "Review policy mismatch")
    return x


def apply(state, forecasts, table):
    check(forecasts and forecasts.keys() == table.keys(), "Prediction and feature IDs differ")
    result = []
    for i,row in forecasts.items():
        check(row["example_id"] == table[i]["example_id"] == i, "ID mismatch")
        validate_prediction({LEV:row[LEV]}, "task1")
        x = features(table[i])
        result.append({**row, LEV:model.predict(state, x)[LEV]})
    return result


def verify():
    train, dev, folds, _ = inputs.load()
    gate = {i:x for i,x in train.items() if folds[i] >= 2}
    for which, data, source in (("tune",gate,transfer.OUT / "gate"),
                                ("tune",dev,transfer.OUT / "dev"),
                                ("full",dev,score.ANALYSIS / "dev")):
        arms = score.holdout.index(load_jsonl(ROOT / source / "predictions.jsonl"))
        table = {i:dict(example_id=i,**x) for i,x in data.items()}
        rows = apply(weights(which),arms["base"],table)
        for row in rows:
            i = row["example_id"]
            check(row == {**arms["base"][i], LEV:arms["candidate"][i][LEV]}, "Unrelated field changed")
        print(which, source.name, len(rows), "verified")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--verify", action="store_true")
    p.add_argument("--features", type=Path)
    p.add_argument("--predictions", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--weights", choices=tuple(WEIGHTS), default="full")
    args = p.parse_args()
    if args.verify:
        return verify()
    if not (args.features and args.predictions and args.out):
        p.error("Supply --features, --predictions and --out, or --verify")
    updated = apply(weights(args.weights), by_id(args.predictions), by_id(args.features))
    with args.out.open("x", encoding="utf-8") as output:
        for row in updated:
            output.write(json.dumps(row,ensure_ascii=False) + "\n")
    print(len(updated), "predictions written to", args.out)


if __name__ == "__main__":
    main()
