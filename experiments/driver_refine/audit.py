"""Read saved predictions; count changed items and check official means per cohort."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiments.driver_refine.run import DRV, SIZES, by_id, check, freeze, jaccard, score
from experiments.driver_refine import robust


def changes(rows, gold, ids, groups):
    affected = [i for i in ids if set(rows["any"][i]) != set(rows["separate"][i])]
    delta = [jaccard(rows["separate"][i], gold[i][DRV]) - jaccard(rows["any"][i], gold[i][DRV])
             for i in affected]
    return dict(n=len(ids), changed=len(delta), scenarios=len({groups[i]["scenario_group"] for i in affected}),
                improved=sum(x > 0 for x in delta), worse=sum(x < 0 for x in delta),
                tied=delta.count(0), sum_change=sum(delta))


def main():
    out = ROOT / "results/analysis/driver-refine" / robust.RUN
    folds = json.loads((ROOT / "data/splits/train_cv5_folds.json").read_text())["folds"]
    stats = {}
    groups = by_id(score.GROUP_FILE)
    for split, size in SIZES.items():
        cohort = "dev" if split == "dev" else "train"
        gold = by_id(ROOT / f"data/raw/{cohort}.jsonl")
        rows = json.loads((out / split / "predictions.json").read_text())
        ids = sorted(rows["any"])
        summary = json.loads((out / split / "summary.json").read_text())
        result = changes(rows, gold, ids, groups)
        expected = summary["scores"]["separate"] - summary["scores"]["any"]
        check(len(ids) == size and abs(result["sum_change"]/size - expected) < 1e-12, "Score mismatch")
        stats[split] = result
        if split == "train":
            for f in range(5):
                stats[f"fold{f}"] = changes(rows, gold, [i for i in ids if folds[i] == f], groups)
    freeze(out / "changes.json", stats)


if __name__ == "__main__":
    main()
