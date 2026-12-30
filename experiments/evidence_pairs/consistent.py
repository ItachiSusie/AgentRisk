"""A missing-cause check conditional on an independently predicted material domain."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs import score, supplement, repair_score
from experiments.evidence_pairs.score import LEV, DOM, DRV, INT, P, B, NONE, check, freeze, by_id
from experiments.intervention_lab import pairs
from harness.policy import decide

RUN = "20261230-consistent-v1"
OUT = ROOT / "results/analysis/cross-task" / RUN


def support(domain, judgments):
    supporters = defaultdict(set)
    for family, d, r in judgments:
        if d and r and set(d).intersection(domain) and r != NONE[DRV]:
            supporters[tuple(sorted(r))].add(family)
    return {r: len(names) for r, names in supporters.items()}


def choose(item, prior, evidence, mode):
    d, r, level = item[DOM], item[DRV], item[LEV]
    if r != NONE[DRV] or d == NONE[DOM]:
        return r
    if prior[DRV] != NONE[DRV] and set(prior[DOM]).intersection(d):
        return prior[DRV]
    if mode == "previous":
        return r
    votes = support(d, evidence)
    if not votes:
        return r
    best = max(votes.values())
    winners = [labels for labels, count in votes.items() if count == best]
    if len(winners) != 1:
        return r
    assisted = mode == "any" or (level > 1 and mode != "two")
    return list(winners[0]) if best >= 2 or assisted else r


def reconcile(original, prior, independent, evidence, extra):
    def fill(mode):
        offers = evidence + extra if mode == "additional" else evidence
        r = choose(original, prior, offers, mode)
        vote = decide(original[LEV], original[DOM], r)[0]
        action = supplement.intermediate(independent, vote)
        check(action != P or independent == P, "Additional release")
        return {**original, DRV: r, INT: action}
    result = {mode: fill(mode) for mode in ("previous", "two", "any", "additional", "candidate")}
    main = result["candidate"]
    result["replay"] = {**main, INT: decide(main[LEV], main[DOM], main[DRV])[0]}
    return result


def predict(split):
    previous = json.loads((supplement.OUT / split / "predictions.json").read_text())
    columns = by_id(score.SOURCES)
    repair, _ = repair_score.votes(split)
    retrieved, _ = score.read_votes(split)
    arms = defaultdict(dict)
    for i, item in sorted(previous["no_expert"].items()):
        evidence = pairs.sources(columns[i])
        other = [("astra", row[DOM], row[DRV]) for row in
                 [repair[i], *retrieved.get(i, {}).values()] if row["quote_found"]]
        out = reconcile(item, previous["prior"][i], previous["independent"][i][INT], evidence, other)
        out["before"] = item
        for name in ("base", "prior", "prior_replay", "independent"):
            out[name] = previous[name][i]
        for name, row in out.items():
            arms[name][i] = row
    return arms


def main():
    trials = {s: predict(s) for s in ("gate", "train", "dev")}
    tune = set(trials["train"]["base"]) - set(trials["gate"]["base"])
    raw = by_id(ROOT / "data/raw/train_tune_01.jsonl")
    patterns = Counter((raw[i][LEV], raw[i][DOM] == NONE[DOM], raw[i][DRV] == NONE[DRV]) for i in tune)
    freeze(OUT / "inputs.json", dict(run_id=RUN, upstream=supplement.RUN,
           tune=[dict(level=k[0], no_harm=k[1], no_driver=k[2], count=n) for k, n in sorted(patterns.items())],
           digests={p.name: score.model.digest(p.read_text()) for p in
                    (Path(__file__), OUT / "protocol.md", ROOT / "data/policies/illustrative-v1.json")}))
    for s, arms in trials.items():
        freeze(OUT / s / "predictions.json", arms)
    for s, arms in trials.items():
        score.score_split(s, arms, {}, run=RUN, out=OUT, prefix="consistent",
                          extra=[("candidate", other) for other in
                                 ("prior", "prior_replay", "before", "independent", "replay")])


if __name__ == "__main__":
    main()
