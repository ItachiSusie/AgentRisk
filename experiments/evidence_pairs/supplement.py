"""Complete supported labels and resolve the two intermediate actions. No fitted parameters."""
from collections import defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs import score, protect
from experiments.evidence_pairs.score import LEV, DOM, DRV, INT, P, B, NONE, RARE, check, freeze, by_id
from harness.policy import decide

RUN = "20261230-supplement-v1"
OUT = ROOT / "results/analysis/cross-task" / RUN


def extra(field, original, offer):
    if offer == NONE[field]:
        return original
    return offer if original == NONE[field] or set(original) < set(offer) else original


def intermediate(previous, vote):
    return vote if previous != B and vote in RARE else previous


def variants(x, expert, paired):
    high = x["independent"]
    level, previous = high[LEV], high[INT]
    domain = extra(DOM, high[DOM], expert)
    repeated = x["repeated"][DRV]
    driver = high[DRV] if repeated == NONE[DRV] and domain != NONE[DOM] else repeated

    def pack(d, r, mode="resolve"):
        replay = decide(level, d, r)[0]
        result = intermediate(previous, replay)
        if mode == "only_upgrade" and previous != P:
            result = previous
        if mode == "replay":
            result = replay
        if mode == "keep":
            result = previous
        return {LEV: level, DOM: d, DRV: r, INT: result}

    prior = x["prior"]
    return dict(base=x["base"], prior=prior, prior_replay=x["prior_replay"],
                protect=x["candidate"], rare=x["rare"], independent=high,
                candidate=pack(domain, driver), only_upgrade=pack(domain, driver, "only_upgrade"),
                replay=pack(domain, driver, "replay"), keep=pack(domain, driver, "keep"),
                no_expert=pack(high[DOM], driver), repeat=pack(domain, repeated),
                old_driver=pack(domain, prior[DRV]), old_labels=pack(prior[DOM], prior[DRV]),
                extend=pack(domain, x["extend"][DRV]),
                pair_domain=pack(extra(DOM, domain, paired[DOM]), driver),
                pair_driver=pack(domain, extra(DRV, driver, paired[DRV])))


def predict(split):
    earlier = json.loads((protect.OUT / split / "predictions.json").read_text())
    paired = json.loads((score.OUT / split / "predictions.json").read_text())["extend"]
    expert = by_id(ROOT / "results/combined/task2a" / ("domain-lab-heuristic-" + split) /
                   "20261230-domain-lab-v1/predictions.jsonl")
    check(earlier["base"].keys() == expert.keys() == paired.keys(), "Cohort mismatch")
    arms = defaultdict(dict)
    for i in sorted(expert):
        x = {name: rows[i] for name, rows in earlier.items()}
        out = variants(x, expert[i][DOM], paired[i])
        old, new = x["independent"], out["candidate"]
        check(new[INT] != P or old[INT] == P, "Released a paused action")
        check(new[INT] == B or old[INT] != B, "Dropped a block")
        for field, source in ((DOM, old), (DRV, x["base"])):
            check(source[field] == NONE[field] or set(source[field]) <= set(new[field]), "Deleted label")
        for name, row in out.items():
            arms[name][i] = row
    return arms


def main():
    trials = {s: predict(s) for s in ("gate", "train", "dev")}
    freeze(OUT / "sources.json", dict(run_id=RUN, upstream=[protect.RUN, score.RUN, "20261230-domain-lab-v1"],
           digests={p.name: score.model.digest(p.read_text()) for p in
                    (Path(__file__), OUT / "protocol.md", ROOT / "data/policies/illustrative-v1.json")}))
    for s, arms in trials.items():
        freeze(OUT / s / "predictions.json", arms)
    for s, arms in trials.items():
        score.score_split(s, arms, {}, run=RUN, out=OUT, prefix="supplement",
                          extra=[("candidate", other) for other in
                                 ("prior", "prior_replay", "independent", "replay", "rare", "old_labels")])


if __name__ == "__main__":
    main()
