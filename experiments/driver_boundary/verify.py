"""Verify output coverage, code provenance and every score, without reading external model caches."""

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
R = ROOT / "results"
ANALYSIS = R / "analysis/driver-boundary"
PRIMARY = R / "combined/task2b"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text())


def ids(path):
    data = [json.loads(line) for line in path.read_text().splitlines()]
    index = {r["example_id"] for r in data}
    require(len(data) == len(index), "Duplicate identifiers")
    return index


def verify(root, splits):
    info = load(root / "frozen.json")
    sources = info.get("code", info)["files"]
    for source, expected in sources.items():
        require(
            hashlib.sha256((ROOT / source).read_bytes()).hexdigest() == expected, "Changed file " + source
        )
    records = 0
    runs = 0
    for section, expected_ids in splits.items():
        summary = load(root / section / "summary.json")
        require(summary["n"] == len(expected_ids), "Changed sample count")
        for name, arm in summary["arms"].items():
            run = PRIMARY / f"driver-boundary-{name}-{section}" / root.name
            config = load(run / "config.json")
            require(config["task"] == "task2b" and config["run_id"] == root.name, "Wrong task or run")
            require(ids(run / "predictions.jsonl") == expected_ids, "Wrong sample IDs")
            with TemporaryDirectory() as scratch:
                for filename in ("config.json", "predictions.jsonl"):
                    shutil.copy(run / filename, scratch)
                subprocess.run(
                    [sys.executable, "-B", str(ROOT / "src/evaluate.py"), scratch],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
                result = load(Path(scratch) / "metrics.json")
                require(result["complete"] and result["n_success"] == len(expected_ids), "Partial result")
                score = result["task2b_mean_jaccard"]
                require(math.isclose(score, arm["mean"], rel_tol=1e-12), "Summary differs")
                require(
                    math.isclose(score, load(run / "metrics.json")["task2b_mean_jaccard"], rel_tol=1e-12),
                    "Stored metrics differ",
                )
            records += len(expected_ids)
            runs += 1
    return {"run_id": root.name, "task2b_runs": runs, "predictions": records, "frozen_files": len(sources)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--save", action="store_true", help="Publish a new audit only if not already present."
    )
    args = parser.parse_args()
    group = load(R / "analysis/group-holdout/20261230-group-v1/selection.json")["ids"]
    splits = {k: set(group[k]) for k in ("tune", "gate")}
    splits.update(train=splits["tune"] | splits["gate"], dev=ids(ROOT / "data/raw/dev.jsonl"))
    for version in (1, 2, 3):
        root = ANALYSIS / f"20261230-boundary-v{version}"
        result = verify(root, splits)
        path = root / "audit.json"
        if args.save and not path.exists():
            with path.open("x") as f:
                f.write(json.dumps(result, indent=2) + "\n")
        require(load(path) == result, "Audit changed")
        print(result)


if __name__ == "__main__":
    main()
