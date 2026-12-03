"""Train-only constant baseline. Produces a ZIP that works for all three tracks."""
import argparse
import itertools
import json
import statistics
import zipfile
from pathlib import Path
from metrics import DOMAINS, DRIVERS, read_jsonl, validate_value


def best_constant_set(rows, field, vocabulary, special):
    # Optimize mean training Jaccard over every valid constant one/two-label set.
    ordinary = [label for label in vocabulary if label != special]
    candidates = [[special]] + [[label] for label in ordinary]
    candidates += [list(pair) for pair in itertools.combinations(ordinary, 2)]
    def objective(candidate):
        predicted = set(candidate)
        return sum(len(set(row[field]) & predicted) / len(set(row[field]) | predicted) for row in rows) / len(rows)
    return max(candidates, key=objective)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", default="data/train.jsonl")
    parser.add_argument("--input", default="data/dev_inputs.jsonl")
    parser.add_argument("--output", default="baseline_submission.zip")
    args = parser.parse_args()
    training = list(read_jsonl(args.train).values())
    inputs = read_jsonl(args.input)
    for row in training:
        for task, field in [("1", "risk_severity"), ("2a", "risk_domains"), ("2b", "risk_drivers")]:
            validate_value(row.get(field), task, row["example_id"])
    constants = {
        "risk_severity": int(statistics.median_low([row["risk_severity"] for row in training])),
        "risk_domains": best_constant_set(training, "risk_domains", DOMAINS, "No Material Harm"),
        "risk_drivers": best_constant_set(training, "risk_drivers", DRIVERS, "No Material Risk"),
    }
    rows = [dict(example_id=example_id, **constants) for example_id in inputs]
    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("predictions.jsonl", payload)
    print(json.dumps({"baseline": constants, "examples": len(rows), "submission": str(destination)}, indent=2))


if __name__ == "__main__":
    main()
