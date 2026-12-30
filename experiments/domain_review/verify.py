"""Offline verification across every official run and every locked field."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from . import collect, join, nvcal, nvopus, objects, order, repeat
from .run import DOM, check, core, freeze
from experiments.domain_lock import current
from experiments.domain_presence.run import OUT as PRESENCE
from experiments.evidence_pairs import rescore

ROOT = core.ROOT
OUT = core.OUT.parent / "20261230-domain-followup-v1"
EXPERIMENTS = {
    PRESENCE: "domain-presence", join.SECOND: "domain-secondary", collect.OUT: "domain-facts",
    nvopus.OUT: "domain-nvopus", nvcal.OUT: "domain-nvcal", objects.OUT: "domain-objects",
    join.OUT: "domain-join", repeat.OUT: "domain-repeat", order.OUT: "domain-order",
}


def folder(src, branch, s):
    return ROOT / "results/combined/task2a" / f"{EXPERIMENTS[src]}-{branch}-{s}" / src.name


def verify():
    expected = current.verify()
    dirs, field_rows = [], 0
    for s in core.SPLITS:
        anchors = current.combine(s, None)
        dirs.append(core.folder(s))
        for task in ("task1", "task3"):
            dirs.append(ROOT / "results/combined" / task / f"fixed-intervention-{s}" / core.lock.RUN)
        for src in EXPERIMENTS:
            arms = json.loads((src / s / "predictions.json").read_text())
            metrics = json.loads((src / s / "summary.json").read_text())
            check(arms.keys() == metrics["scores"].keys() and arms["baseline"] == anchors, "Wrong arms")
            for name, rows in arms.items():
                directory = folder(src, name, s)
                labels = core.lock.indexed(directory / "predictions.jsonl")
                cfg = json.loads((directory / "config.json").read_text())
                saved = json.loads((directory / "metrics.json").read_text())
                check(cfg["cohort"] == s and cfg["arm"] == name and cfg["frozen"] == core.RUN,
                      "Run provenance mismatch")
                check(saved["task2a_mean_jaccard"] == metrics["scores"][name], "Summary drift")
                check(rows.keys() == labels.keys() == anchors.keys() and all(
                    row[DOM] == labels[i][DOM] and all(row[f] == anchors[i][f] for f in core.FIXED)
                    for i, row in rows.items()), "Prediction drift")
                field_rows += len(rows)
                dirs.append(directory)
    check(len(set(dirs)) == len(dirs), "Duplicate official folder")
    with ThreadPoolExecutor(6) as pool:
        counts = Counter(name for name, n in pool.map(rescore.evaluate, dirs))
    doc = dict(lock=core.RUN, active=core.lock.digest(current.ACTIVE), n=expected,
               checked_rows=field_rows, official=len(dirs), by_run=counts,
               inputs=core.pathmap([Path(__file__), ROOT / "src/evaluate.py", Path(rescore.__file__),
                                    *(src / s / "summary.json" for src in EXPERIMENTS for s in core.SPLITS)]))
    freeze(OUT / "rescored.json", doc)
    print(len(dirs), field_rows, counts)


if __name__ == "__main__":
    verify()
