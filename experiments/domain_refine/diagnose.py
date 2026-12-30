"""Post-evaluation counts only. These labels are never passed back into training."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.domain_refine import model, run


def count(views, controls, gold):
    frequency = defaultdict(Counter)
    totals = Counter()
    for i, (old, _, _) in controls.items():
        true = set(gold[i][run.DOM])
        if set(old) == true:
            continue
        totals["wrong"] += 1
        totals["exact_available"] += int(any(set(v) == true for v in views[i]))
        totals["contained_in_union"] += int(true <= set().union(*views[i]))
        for d in true - set(old) - {model.SAFE}:
            k = str(len(model.families(views[i], d)))
            frequency[d][k] += 1
            frequency["all"][k] += 1
    return dict(counts=dict(totals), missed_by_support={d: dict(v) for d, v in frequency.items()})


if __name__ == "__main__":
    views, controls, _, _, files = run.load()
    pinned = json.loads((run.OUT / "frozen.json").read_text())["sources"]
    run.check(all(pinned[k] == v for k, v in files.items()), "Inputs changed")
    for file in ("data/raw/train.jsonl", "data/raw/dev.jsonl"):
        run.check(run.digest(ROOT / file) == pinned[file], "Reference changed")
    result = {}
    for name in run.SPLITS:
        summary = json.loads((run.OUT / (name + "-summary.json")).read_text())
        run.check(summary["n"] == len(controls[name]), "Expected evaluation first")
        gold = run.by_id(ROOT / "data/raw" / ("dev.jsonl" if name == "dev" else "train.jsonl"))
        result[name] = count(views, controls[name], gold)
    run.record(run.OUT / "coverage.json", dict(run_id=run.RUN, script_sha256=run.digest(Path(__file__)),
                                              post_evaluation=True, cohorts=result))
