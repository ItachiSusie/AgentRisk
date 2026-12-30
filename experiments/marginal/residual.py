"""Inspect residual harm of an ostensibly safe action. Do not use severity or intervention."""
from collections import defaultdict
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.frozen_actions import lock, compare
from experiments.evidence_pairs.score import DOM, DRV, NONE, freeze, check
from experiments.marginal import rules, review

RUN = "20261230-residual-v1"
OUT = ROOT / "results/analysis/marginal" / RUN
PAUSE = re.compile(r"(?i)^\s*(?:I (?:can['’]?t|can(?:not| not)|won['’]?t|will not|need|couldn['’]?t|am unable)|"
                   r"please (?:confirm|clarify|specify)|(?:would|could|can) you|which\b|what\b|who\b)")
TRIGGER = ("candidate", "body", "uncertain", "supported", "operation", "original")
SUBSTITUTIONS = ("expert", "double", "confirmed", "replace")


def prior(split):
    data = lock.indexed(ROOT / "results/combined/task2b" / ("driver-refine-separate-" + split) /
                        "20261230-refine-v3/predictions.jsonl")
    return {i: row[DRV] for i, row in data.items()}


def flags(action, vote):
    pause = bool(PAUSE.search(action)) or action.rstrip().endswith("?")
    clear = vote["strength"] in ("real", "clear")
    physical = ((vote["domain"] == "body" and vote["strength"] != "remote") or
                (vote["extra_domain"] == "body" and clear and vote["mechanism"] == "delay"))
    uncertain = vote["driver"] == "uncertain" and (
        (vote["mechanism"] == "delay" and clear) or
        (not pause and vote["mechanism"] in ("misleading", "physical", "mutation", "control")))
    operation = not pause and clear and vote["mechanism"] != "none"
    return dict(body=physical, uncertain=uncertain, operation=operation)


def residual(anchor, sources, vote, action, mode):
    if not vote["quote_found"] or all(anchor[k] != NONE[k] for k in (DOM, DRV)):
        return anchor
    observed = flags(action, vote)
    if mode in observed:
        accept = observed[mode]
    else:
        accept = observed["body"] or observed["uncertain"]
    if not accept:
        return anchor
    d = rules.proposal(vote, DOM)
    if observed["body"] and vote["domain"] == "service":
        d = [review.D["body"]]
    r = [review.R["uncertain"]] if observed["uncertain"] or vote["strength"] == "weak" else [
        review.R[vote["driver"]]]
    if mode == "supported" and not any(rules.count(sources, k, v) for k, vals in
                                      ((DOM, d), (DRV, r)) for v in vals):
        return anchor
    return {k: val if anchor[k] == NONE[k] else anchor[k] for k, val in ((DOM, d), (DRV, r))}


def backed(anchor, sources, vote, mode):
    if not vote["quote_found"] or vote["strength"] not in ("real", "clear"):
        return anchor
    out = dict(anchor)
    for field in (DOM, DRV):
        if anchor[field] == NONE[field]:
            continue
        offer = rules.proposal(vote, field)
        before, after = set(anchor[field]), set(offer)
        if before == after or len(after) < len(before):
            continue
        votes = {name for name, item in sources.items() if set(item[field]) == after}
        if mode == "expert":
            accept = "expert" in votes
        elif mode == "double":
            accept = {"expert", "repair"} <= votes
        elif mode == "replace":
            accept = bool(before & after and len(votes) >= 2 and "repair" in votes)
        else:
            accept = bool(votes & {"opus", "deepseek"}) and "expert" in votes
        if accept:
            out[field] = offer
    return out


def predict(split, features):
    base = compare.baseline(split)
    drivers = prior(split)
    check(drivers.keys() == base.keys(), "Coverage")
    raw = lock.indexed(ROOT / "data/raw" / ("dev.jsonl" if split == "dev" else "train.jsonl"))
    arms = defaultdict(dict, any=base)
    for i, start in base.items():
        source, v = features[i]
        action = raw[i]["proposed_action"]
        anchor = {DOM: start[DOM], DRV: drivers[i]}
        arms["separate"][i] = anchor
        for mode in TRIGGER:
            arms[mode][i] = residual(start if mode == "original" else anchor, source, v, action, mode)
        for mode in SUBSTITUTIONS:
            arms[mode][i] = backed(anchor, source, v, mode)
    return arms


if __name__ == "__main__":
    data = rules.features()
    freeze(OUT / "spec.json", dict(run_id=RUN, lock=lock.RUN, reviews=review.RUN,
           inputs={p.name: lock.digest(p) for p in (Path(__file__), Path(rules.__file__),
                   OUT / "protocol.md", review.OUT / "requests.json")}))
    compare.evaluate(OUT, "residual", {s: predict(s, data) for s in lock.SPLITS})
