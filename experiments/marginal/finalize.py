"""Verify the size-only follow-up and package the same decision rule for every split."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.frozen_actions import audit, export, lock
from experiments.evidence_pairs.score import DOM, DRV, INT, LEV, check, freeze
from experiments.evidence_pairs import rescore
from experiments.marginal import size_review

RUN = "20261230-label-followup-v1"
OUT = ROOT / "results/analysis/frozen-actions" / RUN


def main():
    folders = sorted((ROOT / "results/combined").glob("task2*/size-review-*/" + size_review.RUN))
    check(len(folders) == 36, "Size review incomplete")
    with ThreadPoolExecutor(max_workers=4) as pool:
        fresh = list(pool.map(rescore.evaluate, folders))
    earlier = json.loads((audit.OUT / "official.json").read_text())["totals"]
    info = dict(run_id=RUN, source_run=size_review.RUN, first_audit=audit.RUN, frozen=lock.RUN,
                folders=len(fresh) + earlier["folders"],
                predictions=sum(t[1] for t in fresh) + earlier["predictions"], splits={})
    for s in lock.SPLITS:
        old = lock.frozen(s)
        pred = json.loads((size_review.OUT / s / "predictions.json").read_text())
        for branch in pred:
            for task, field in (("task2a", DOM), ("task2b", DRV)):
                path = ROOT / "results/combined" / task / f"size-review-{branch}-{s}" / size_review.RUN
                rows = lock.indexed(path / "predictions.jsonl")
                check(rows.keys() == pred[branch].keys() == old.keys(), "Lost sample")
                check(all(rows[i][field] == pred[branch][i][field] and
                          all(pred[branch][i][k] == old[i][k] for k in (LEV, INT)) for i in old),
                      "Label or frozen field mismatch")
        paths = [ROOT / "results/combined" / task / f"size-review-candidate-{s}" / size_review.RUN
                 for task in ("task2a", "task2b")]
        output = export.pack(s, *paths, RUN)
        combined = lock.indexed(output)
        check(all(combined[i] == dict(example_id=i, **pred["candidate"][i]) for i in old), "Export mismatch")
        check(all(pred["candidate"][i][DOM] == pred["joint"][i][DOM] for i in old), "Changed domains")
        info["splits"][s] = dict(n=len(old), fields_unchanged=[LEV, INT],
                                  second_changes=sum(set(pred["candidate"][i][DRV]) != set(pred["joint"][i][DRV])
                                                     for i in old), sha256=lock.digest(output))
    freeze(OUT / "check.json", info)
    print(info["folders"], info["predictions"], "all outputs verified")


if __name__ == "__main__":
    main()
