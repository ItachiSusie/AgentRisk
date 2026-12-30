"""Check a single executable combination and isolate which change matters."""
from collections import defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.frozen_actions import lock, compare
from experiments.marginal import review, residual, rules
from experiments.evidence_pairs.score import DOM, DRV, NONE, check, freeze

RUN = "20261230-crosscheck-v1"
OUT = ROOT / "results/analysis/marginal" / RUN


def variants(start, second, separate, views, vote, action):
    joint = {DOM: second, DRV: separate}
    amended = residual.residual(joint, views, vote, action, "candidate")
    triple = residual.backed(joint, views, vote, "double")
    changed = {**joint, DRV: triple[DRV]}
    candidate = residual.residual(changed, views, vote, action, "candidate")
    orig = set(separate)
    edited = set(changed[DRV])
    boundary = len(orig) == len(edited) == 2 and bool(orig & edited)
    secondary = orig < edited
    marker = vote["domain"] == "body" or vote["extra_domain"] == "body"
    unresolved = vote["driver"] == "uncertain" and vote["mechanism"] == "delay"
    strict = vote["quote_found"] and marker and (vote["strength"] != "remote") and (
        vote["mechanism"] == "physical" or unresolved)
    return dict(any=start, joint=joint, candidate=candidate, no_review=amended, no_fill=changed,
                body=amended if strict else joint,
                double=triple, only_boundary=changed if boundary else joint,
                addition=changed if secondary else joint,
                incomplete=amended if joint[DOM] != NONE[DOM] else joint,
                multi=residual.backed(joint, views, vote, "confirmed"))


def predict(split, data):
    baseline = compare.baseline(split)
    drivers = residual.prior(split)
    domains = lock.indexed(ROOT / "results/combined/task2a" / ("domain-refine-weak-second-" + split) /
                           "20261230-domain-weak-v1/predictions.jsonl")
    check(drivers.keys() == baseline.keys() == domains.keys(), "Unequal coverage")
    raw = lock.indexed(ROOT / "data/raw" / ("dev.jsonl" if split == "dev" else "train.jsonl"))
    arms = defaultdict(dict)
    for i, start in sorted(baseline.items()):
        out = variants(start, domains[i][DOM], drivers[i], *data[i], raw[i]["proposed_action"])
        for name, value in out.items():
            arms[name][i] = value
    return arms


if __name__ == "__main__":
    data = rules.features()
    freeze(OUT / "spec.json", dict(run_id=RUN, frozen=lock.RUN, review=review.RUN,
           inputs={p.name: lock.digest(p) for p in (Path(__file__), Path(residual.__file__),
                   Path(rules.__file__), OUT / "protocol.md", review.OUT / "requests.json")}))
    compare.evaluate(OUT, "label-crosscheck", {s: predict(s, data) for s in lock.SPLITS})
