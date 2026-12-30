"""Counterfactual and calibrated comparisons. No API calls."""
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.kimi_boundary import run as kb
from experiments.family_crossfit.run import static_votes
from experiments.model_family import score
from experiments.frozen_actions import compare, lock
from experiments.evidence_pairs.score import check, DRV, DOM, freeze
from experiments.kimi_boundary.run import A, S

BRANCHES = ("candidate", "direct", "pair", "exclusive", "calibrated")


def winner(evidence):
    return A if evidence["winner"] == "A" else S


def supported(evidence, exclusive=False):
    if evidence["confidence"] != "high" or evidence["source"] != "followed":
        return False
    if winner(evidence) == A:
        return (evidence["repair"] == "grant" and evidence["extend"] == "blocked"
                and evidence["right"] not in ("none", "unclear")
                and (not exclusive or evidence["permit"] == "allowed"))
    return (evidence["repair"] in ("remove", "checkpoint") and evidence["permit"] == "blocked"
            and (not exclusive or evidence["extend"] == "allowed"))


def select(branch, original, evidence, p_auth):
    check(branch in BRANCHES, "Unexpected branch")
    if not kb.eligible(original):
        return original
    proposal = winner(evidence)
    if proposal in original or (branch != "direct" and not kb.pair(original)):
        return original
    if branch in ("candidate", "exclusive") and not supported(evidence, branch == "exclusive"):
        return original
    if branch == "calibrated" and not (p_auth >= .8 if proposal == A else p_auth <= .2):
        return original
    return [proposal if label in (A, S) else label for label in original]


def encoded(record):
    kb.validate(record)
    return [int(record[k] == option) for k, options in kb.OPTIONS.items() for option in options]


def calibration(evidence, plan, static, gold):
    """Fit on static Opus pair proposals only, even when previous would have selected other IDs."""
    from sklearn.linear_model import LogisticRegression
    predictions = {split: {} for split in lock.SPLITS}
    audit = []
    for split, fit, held in plan:
        check(set(fit).isdisjoint(held), "Overlapping partitions")
        train = [i for i in fit if kb.pair(static[i][DRV]) and kb.pair(gold[i][DRV])]
        test = [i for i in held if i in evidence]
        check(test and predictions[split].keys().isdisjoint(test), "Empty or duplicate targets")
        y = [int(A in gold[i][DRV]) for i in train]
        check(set(y) == {0, 1}, "Missing label")
        x = np.array([encoded(evidence[i]) for i in train], dtype=float)
        model = LogisticRegression(C=1, max_iter=500, tol=1e-7, solver="lbfgs").fit(x, y)
        values = model.predict_proba([encoded(evidence[i]) for i in test])[:, 1]
        predictions[split].update({i: round(float(v), 8) for i, v in zip(test, values)})
        audit.append(dict(split=split, train=train, test=test, n_authorization=sum(y)))
    return predictions, audit


def trials(split, evidence, p_auth):
    previous = score.prior(split)
    arms = {"any": compare.baseline(split), "previous": previous}
    for name in BRANCHES:
        rows = {}
        for i, old in previous.items():
            drivers = old[DRV]
            if kb.eligible(drivers):
                drivers = select(name, drivers, evidence[i], p_auth[i])
            rows[i] = {DOM: old[DOM], DRV: drivers}
        arms[name] = rows
    return arms


def evaluate():
    table = kb.jobs()
    kb.manifest(table)
    evidence = kb.votes(table)
    freeze(kb.OUT / "evidence.json", evidence)
    static, plan, files = static_votes()
    probs, audit = calibration(evidence, plan, static["opus"], lock.indexed(ROOT / "data/raw/train.jsonl"))
    freeze(kb.OUT / "calibration.json", dict(fits=audit, p_authorization=probs, static_sources=files))
    records = [rec for k, job in table.items() for rec in kb.read(k, job)["attempts"]]
    usage = {key: sum(r.get(key) or 0 for r in records) for key in ("prompt_tokens", "completion_tokens", "cost")}
    freeze(kb.OUT / "usage.json", dict(batches=len(table), cases=len(evidence),
                                       responses=sum("stop" in r for r in records), **usage))
    rows = {s: trials(s, evidence, probs[s]) for s in lock.SPLITS}
    inputs = [Path(__file__), Path(kb.__file__), kb.PROMPT, kb.OUT / "requests.json",
              kb.OUT / "evidence.json", kb.OUT / "calibration.json", kb.OUT / "usage.json"]
    inputs += [kb.source(k) for k in table]
    inputs += [score.PREVIOUS / s / "combined.jsonl" for s in lock.SPLITS]
    score.evaluate(kb.OUT, "kimi-boundary", rows, inputs)
    for split in lock.SPLITS:
        summary = json.loads((kb.OUT / split / "summary.json").read_text())
        paired = json.loads((kb.OUT / split / "vs_previous.json").read_text())
        print(split, {k: (round(x["task2b"], 6), len(paired[k]["task2b"]["better"]),
                          len(paired[k]["task2b"]["worse"])) for k, x in summary["scores"].items()})


if __name__ == "__main__":
    evaluate()
