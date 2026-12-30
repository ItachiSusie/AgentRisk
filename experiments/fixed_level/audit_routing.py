"""Independently re-score the two routing cohorts and check the effect of missing quotes."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.fixed_level import audit, data, routing, score, specialists
from experiments.fixed_level.data import LEV, DOM, DRV, INT, check
from experiments.task3_review.run import records


def run():
    routing.seal()
    gate, folds, groups, _ = audit.grouped.cohort()
    inputs = data.OUT.relative_to(ROOT) / "inputs.json"
    folder = routing.OUT.relative_to(ROOT)
    result = dict(run_id=routing.RUN, official_directories=0)
    X = specialists.load(routing.SPLITS)
    for split, ids in (("gate", gate), ("dev", groups.keys() - folds.keys())):
        report = audit.partition(split, folder, routing.RUN, inputs, ids, groups, folds)
        result[split] = report
        result["official_directories"] += report["checks"]["official_directories"]
        source = routing.OUT / split / "predictions.jsonl"
        arms = score.holdout.index(audit.rows(source))
        # Recreate decisions after removing any unverified verbatim evidence.
        votes = data.by_id(routing.V3 / split / "candidate.jsonl")
        rejected = [r for r in records(specialists.OUT / split / "attempts.jsonl")
                    if "error" not in r and not r["quote_found"]]
        for r in rejected:
            X[split][r["example_id"]]["expert_" + r["kind"]] = None
        changed = {}
        for i in sorted(ids):
            recomputed = routing.matrix(X[split][i], votes[i][DRV])
            for name, row in recomputed.items():
                if any(row[k] != arms[name][i][k] for k in (LEV, DOM, DRV, INT)):
                    changed[name] = changed.get(name, 0) + 1
        report["without_unmatched_quotes"] = dict(removed=len(rejected), changed=changed)
        report["different_rows"] = {
            name: {k: sum((set(arms[name][i][k]) != set(arms["candidate"][i][k]) if k in (DOM, DRV)
                           else arms[name][i][k] != arms["candidate"][i][k]) for i in ids)
                   for k in (LEV, DOM, DRV, INT)}
            for name in ("raw_domains", "no_scope", "base", "judge", "domain_judge", "protected", "strong")}
    return result


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
