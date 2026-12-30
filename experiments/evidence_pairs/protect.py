"""Study monotone intervention upgrades for the illustrative policy only."""
from collections import defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs import bundle, repair_score, score
from experiments.evidence_pairs.score import LEV, DOM, DRV, INT, NONE, P, B, RARE, check, freeze
from harness.policy import load, decide

RUN = "20261230-protect-v1"
OUT = ROOT / "results/analysis/cross-task" / RUN


def extension(current, offer):
    if offer != NONE[DRV] and (current == NONE[DRV] or set(current) < set(offer)):
        return offer
    return current


def drivers(base, prior, pooled, cautious):
    repeated = base
    offers = (prior, pooled, cautious)
    for offer in offers:
        if sum(set(v) == set(offer) for v in offers) >= 2:
            repeated = extension(repeated, offer)
    return dict(repeated=repeated,
                extend=extension(extension(prior, pooled), cautious),
                agreed=cautious if set(cautious) == set(pooled) else prior,
                pooled=pooled, prior_driver=prior)


def replay(item):
    return decide(item[LEV], item[DOM], item[DRV])[0]


def upgrade(item):
    stronger = min([item[INT], replay(item)], key=load()["priority"].index)
    return {**item, INT: stronger}


def variants(start, old, independent, pooled):
    vote = replay(independent)
    previous = independent[INT]
    out = dict(base=start, prior=old, prior_replay={**old, INT: replay(old)},
               prior_protected=upgrade(old), independent=independent,
               replay={**independent, INT: vote}, candidate=upgrade(independent),
               protect_block={**independent, INT: B if previous == B else vote},
               prevent_release={**independent, INT: previous if vote == P else vote},
               rare={**independent, INT: vote if previous == P and vote in RARE else previous})
    for name, r in drivers(start[DRV], old[DRV], pooled, independent[DRV]).items():
        out[name] = upgrade({**independent, DRV: r})
    return out


def predict(split):
    a = json.loads((bundle.OUT / split / "predictions.json").read_text())
    b = json.loads((repair_score.OUT / split / "predictions.json").read_text())
    check(a["base"] == b["base"], "Different source cohorts or levels")
    groups = defaultdict(dict)
    for i, start in sorted(a["base"].items()):
        arms = variants(start, a["prior"][i], b["confident"][i], b["pooled"][i][DRV])
        check(arms["candidate"][INT] != P or start[INT] == P, "New release")
        check(arms["candidate"][INT] == B or arms["independent"][INT] != B, "Dropped block")
        for name, item in arms.items():
            groups[name][i] = item
    return groups


def main():
    trials = {s: predict(s) for s in ("gate", "train", "dev")}
    freeze(OUT / "sources.json", dict(run_id=RUN, upstream=[bundle.RUN, repair_score.RUN],
           digests={p.name: score.model.digest(p.read_text()) for p in
                    (Path(__file__), OUT / "protocol.md", ROOT / "data/policies/illustrative-v1.json")}))
    for s, arms in trials.items():
        freeze(OUT / s / "predictions.json", arms)
    for s, arms in trials.items():
        score.score_split(s, arms, {}, run=RUN, out=OUT, prefix="protect",
                          extra=[("candidate", other) for other in
                                 ("prior", "prior_replay", "prior_protected", "independent", "replay")])


if __name__ == "__main__":
    main()
