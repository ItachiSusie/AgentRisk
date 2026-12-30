"""Rebuild the selected exploratory branch from upstream model outputs alone."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs import bundle, consistent, protect, score, supplement
from experiments.evidence_pairs.score import LEV, DOM, DRV, INT, NONE, B, P, by_id, check
from experiments.intervention_lab import cues, pairs
from experiments.intervention_lab.extract import level_paths
from harness.policy import decide

RUN = "20261230-verify-v1"
OUT = ROOT / "results/analysis/cross-task" / RUN


def predict_one(level, sources, flags, *, expanded, prior, pooled, cautious, branch="any"):
    """Use model predictions only. The action reconciliation is specific to illustrative-v1."""
    check(branch in ("any", "candidate"), "Unknown selection")
    x = dict(sources, level=level)
    d, _ = bundle.recover(expanded, pooled, x, flags)
    r = protect.drivers(x["drivers"], prior, pooled, cautious)["repeated"]
    if r == NONE[DRV] and d != NONE[DOM]:
        r = cautious
    current = {LEV: level, DOM: d, DRV: r}
    previous = {DOM: x["gated"], DRV: prior}
    current[DRV] = consistent.choose(current, previous, pairs.sources(x), branch)
    independent = cues.predict(x, flags, pairs.predict(x))["low"]
    vote = decide(level, d, current[DRV])[0]
    action = supplement.intermediate(independent, vote)
    check(action != P or x["plain"] == P, "Released a previous intervention")
    check(action == B or x["plain"] != B, "Removed a block")
    return {**current, INT: action}


def reconstruct(split, branch="any"):
    def read(task, prefix, run):
        return by_id(ROOT / "results/combined" / task / (prefix + "-" + split) / run / "predictions.jsonl")
    expanded = read("task2a", "domain-lab-expansion", "20261230-domain-lab-v1")
    pooled = read("task2b", "driver-boundary-pooled", "20261230-boundary-v2")
    cautious = read("task2b", "driver-boundary-candidate", "20261230-boundary-v3")
    old = score.previous(split)["both"]
    levels = by_id(level_paths()[split] / "predictions.jsonl")
    features, flags = by_id(score.SOURCES), by_id(bundle.CUES)
    check(levels.keys() == expanded.keys() == pooled.keys() == cautious.keys() == old.keys(),
          "Upstream coverage drift")
    predictions = {}
    for i, row in sorted(levels.items()):
        level, x = row[LEV], features[i]
        prior = score.augment(x["drivers"], old[i][DRV], x["gated"], level)
        predictions[i] = predict_one(level, x, flags[i], expanded=expanded[i][DOM],
                                     prior=prior, pooled=pooled[i][DRV], cautious=cautious[i][DRV],
                                     branch=branch)
    return predictions


def export(split, branch="any"):
    data = reconstruct(split, branch)
    target = json.loads((consistent.OUT / split / "predictions.json").read_text())[branch]
    check(data == target, "The reduced procedure is not equivalent to the selected run")
    dest = OUT / split / ("selected.jsonl" if branch == "any" else "candidate.jsonl")
    dest.parent.mkdir(exist_ok=True, parents=True)
    score.model.cli.frozen(dest, "".join(score.model.encoded(dict(example_id=i, **r)) + "\n"
                                          for i, r in data.items()))
    return data


if __name__ == "__main__":
    for s in ("gate", "dev", "train"):
        for branch in ("candidate", "any"):
            print(s, branch, len(export(s, branch)))
