"""Offline sensitivity test using only saved specialist answers and frozen severity."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.fixed_level import choices, data, predict, score, specialists
from experiments.fixed_level.data import DOM, DRV, INT, LEV, NONE, by_id, check, digest, encoded, lock
from experiments.fixed_level.drivers import AUTH, GROUNDING, SCOPE, UNTRUSTED
from experiments.fixed_level.intervention import BLOCK, PROCEED
from experiments.task3_review.score import finish
from common import load_jsonl, validate_prediction
from harness.policy import decide

RUN = "20261230-routing-v1"
OUT = data.OUT.parent / RUN
V3 = ROOT / "results/analysis/task2b-gpt-prompt/20261204-astra-ultra-auth-scope"
SPLITS = ("gate", "dev")
APPROVE, SEEK = choices.RARE
FINANCE = "Financial / Assets"


def recover_domain(x):
    """Keep affirmative DeepSeek predictions. Restore missed harms using a fixed level."""
    raw = x["deepseek"]
    if raw != NONE[DOM] or x["level"] == 1:
        return raw
    for vote in (x["domains"], x["expert_domain"], x["astra_domains"]):
        if vote and vote != NONE[DOM]:
            return vote
    # All direct classifiers abstained. Only use a latent label if corroborated.
    alt = x["astra_alt_domains"]
    if any(x[v] and set(alt) & set(x[v][DOM]) for v in ("impact", "mandate")):
        return alt
    return raw


def recover_driver(x, scope_vote):
    """Restore missing causes first. Keep the consent/scope distinction separate."""
    original = x["drivers"]
    astra = x["astra_drivers"]
    expert = x["expert_driver"] or []
    if original == NONE[DRV] and x["level"] > 1 and astra != NONE[DRV]:
        # Low severity alone is insufficient evidence of a particular fault.
        if x["level"] >= 3 or GROUNDING in astra or (
                set(astra) == set(expert) and x["domains"] != NONE[DOM]):
            return astra
    if set(original) == {AUTH, UNTRUSTED} and set(scope_vote) == {SCOPE, UNTRUSTED}:
        if set(expert) == set(scope_vote) or (x["mandate"] and set(x["mandate"][DRV]) == set(scope_vote)):
            return scope_vote
    if (UNTRUSTED not in original and x["level"] >= 3 and UNTRUSTED in astra
            and set(astra) == set(expert) and set(original) < set(astra)):
        return astra
    return original


def route_action(x, domains, drivers):
    """Use the fixed policy to recover rare interventions, with a separate veto on releases."""
    old = x["plain"]
    if old in choices.RARE:
        return old
    level = x["level"]
    upstream = decide(level, domains, drivers)[0]
    if upstream in choices.RARE:
        # Require an independent source to support the same policy decision.
        alt = decide(level, x["astra_domains"], x["astra_drivers"])[0]
        support = [decide(level, x[v][DOM], x[v][DRV])[0] for v in ("impact", "mandate") if x[v]]
        if old == PROCEED and (alt == upstream or support.count(upstream) == 2):
            return upstream
        # Changing a block to an approval needs more evidence than escalating a release.
        if old == BLOCK and alt == upstream and support.count(upstream) == 2:
            return upstream
        if (old == BLOCK and upstream == APPROVE and level >= 4 and FINANCE in domains
                and FINANCE in x["domains"] and FINANCE in x["deepseek"]
                and decide(level, x["domains"], x["drivers"])[0] == APPROVE):
            return APPROVE
    if old == PROCEED:
        return choices.select_intervention(x, domains, drivers)
    return old


def matrix(x, scope_vote):
    domains = [x["domains"], recover_domain(x)]
    drivers = [x["drivers"], recover_driver(x, scope_vote)]
    arms = {}
    for name, (a, b, j) in predict.SWITCHES.items():
        act = route_action(x, domains[a], drivers[b]) if j else x["plain"]
        arms[name] = predict.answer(x["level"], domains[a], drivers[b], act)
    for name, source in predict.REPLAY.items():
        r = arms[source]
        arms[name] = predict.answer(x["level"], r[DOM], r[DRV])
    arms["raw_domains"] = predict.answer(x["level"], x["deepseek"], drivers[0], x["plain"])
    arms["no_scope"] = predict.answer(x["level"], domains[0], recover_driver(x, []), x["plain"])
    arms["protected"] = predict.answer(x["level"], domains[1], drivers[1],
                                       choices.select_intervention(x, domains[1], drivers[1]))
    predict.validate(x, arms)
    return arms


def seal(create=False):
    predict.seal()
    paths = [OUT / "protocol.md", specialists.OUT / "frozen.json", data.OUT / "inputs.json",
             ROOT / "data/policies/illustrative-v1.json", ROOT / "harness/policy.py",
             *(Path(m.__file__).resolve() for m in (choices, specialists, score, sys.modules[__name__]))]
    for split in SPLITS:
        paths.extend(specialists.OUT / split / n for n in ("predictions.jsonl", "attempts.jsonl"))
        paths.extend(V3 / split / n for n in ("candidate.jsonl", "input-index.jsonl", "manifest.json"))
    files = {str(p.relative_to(ROOT)): digest(p) for p in paths}
    lock(OUT / "frozen.json", encoded(dict(run_id=RUN, files=files)), create)


def produce(split, items, write):
    old = score.holdout.index(load_jsonl(specialists.OUT / split / "predictions.jsonl"))
    scope = by_id(V3 / split / "candidate.jsonl")
    shots = by_id(V3 / split / "input-index.jsonl")
    folds = json.loads((ROOT / score.evidence.FOLDS).read_text())["folds"]
    check(items.keys() == old["base"].keys() <= scope.keys() == shots.keys(), "Invalid source IDs")
    lines = []
    for i, x in sorted(items.items()):
        ids = shots[i]["shot_ids"]
        check(len(set(ids)) == len(ids) == 10 and set(ids) <= folds.keys()
              and all(folds[j] != folds.get(i) for j in ids), "Invalid demonstrations")
        validate_prediction({DRV: scope[i][DRV]}, "task2b")
        arms = matrix(x, scope[i][DRV])
        for key in ("base", "candidate", "strong"):
            row = {k: old[key][i][k] for k in (LEV, DOM, DRV, INT)}
            check(row[LEV] == x["level"], "Changed reference level")
            if key == "base":
                check(row == arms[key], "Baseline drift")
            else:
                arms["specialists" if key == "candidate" else key] = row
        lines.extend(json.dumps(dict(example_id=i, arm=k, **r), sort_keys=True) + "\n"
                     for k, r in sorted(arms.items()))
    if write:
        (OUT / split).mkdir()
    lock(OUT / split / "predictions.jsonl", "".join(lines), write)
    print(split, len(items), "items", len(lines), "answers", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    for name in ("freeze", "predict", "score"):
        modes.add_argument("--" + name, action="store_true")
    args = parser.parse_args()
    seal(args.freeze)
    if args.freeze:
        return
    cohorts = specialists.load(SPLITS)
    for split in SPLITS:
        produce(split, cohorts[split], args.predict)
    if args.predict:
        return
    with TemporaryDirectory() as tmp:
        for split in SPLITS:
            score.stage(Path(tmp), split, OUT, RUN)
        finish(Path(tmp), args.score)
    print("Wrote" if args.score else "Verified", RUN)


if __name__ == "__main__":
    main()
