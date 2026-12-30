"""Combine two stored label runs, retaining immutable severity and interventions."""
import argparse
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.frozen_actions import compare, lock
from experiments.evidence_pairs import score
from experiments.evidence_pairs.score import check, freeze


def labels(path, task, split):
    path = path.resolve()
    cfg = json.loads((path / "config.json").read_text())
    metrics = json.loads((path / "metrics.json").read_text())
    check(cfg["task"] == metrics["task"] == task, "Unexpected task")
    check(cfg["cohort"] == split, "Wrong split")
    check(cfg["run_id"] == metrics["run_id"] == path.name, "Wrong run")
    check(metrics["complete"], "Incomplete predictions")
    predictions = path / "predictions.jsonl"
    rows = lock.indexed(predictions)
    field = compare.FIELDS[task]
    check(all(r.keys() == {"example_id", field} for r in rows.values()), "Unexpected fields")
    return ({i: r[field] for i, r in rows.items()},
            dict(source=str(path.relative_to(ROOT)), sha256=lock.digest(predictions)))


def pack(split, domains, drivers, run):
    check(run and run == Path(run).name and run not in (".", ".."), "Invalid run")
    d, md = labels(domains, "task2a", split)
    r, mr = labels(drivers, "task2b", split)
    result = lock.combine(split, d, r)
    target = ROOT / "results/analysis/frozen-actions" / run / split
    target.mkdir(parents=True, exist_ok=True)
    meta = dict(run_id=run, split=split, policy=lock.POLICY, frozen=lock.RUN, n=len(result),
                task2a=md, task2b=mr)
    freeze(target / "sources.json", meta)
    output = target / "combined.jsonl"
    score.model.cli.frozen(output, "".join(score.model.encoded(dict(example_id=i, **row)) + "\n"
                                           for i, row in sorted(result.items())))
    return output


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--split", choices=lock.SPLITS, required=True)
    cli.add_argument("--task2a", type=Path, required=True)
    cli.add_argument("--task2b", type=Path, required=True)
    cli.add_argument("--run-id", required=True)
    args = cli.parse_args()
    print(pack(args.split, args.task2a, args.task2b, args.run_id))
