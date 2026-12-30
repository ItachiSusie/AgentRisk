"""Train solely on static votes. Attach observations from the previous run only after sealing."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs.score import DOM, DRV, GROUP_FILE, freeze, check
from experiments.frozen_actions import compare, lock
from experiments.domain_lab.data import partition
from experiments.static_crossfit import inputs
from experiments.model_family import run as online
from experiments.sonnet_family import score as sonnet
from experiments.family_crossfit.model import Alternatives
from common import DOMAINS, DRIVERS, jaccard

RUN = "20261230-family-crossfit-v1"
OUT = ROOT / "results/analysis/family-crossfit" / RUN
PREV = ROOT / "results/analysis/frozen-actions/20261230-label-followup-v1"
STATIC = ROOT / "results/analysis/static-crossfit/20261230-static-v1/frozen.json"
NEW = ("kimi", "gemini", "glm", "sonnet")
SPACE = {DOM: Alternatives(DOMAINS), DRV: Alternatives(DRIVERS)}
MODELS = ("coupled", "blind", "separate", "static")


class PinnedFiles:
    """Constrain the static loader to its pre-existing manifest and checked zero-shot files."""
    def __init__(self, hashes):
        self.expected = hashes
        self.files = {}

    def source(self, relative):
        path = ROOT / relative
        key = str(path.relative_to(ROOT))
        digest = lock.digest(path)
        check(self.expected[key] == digest, "Static input drift")
        self.files[key] = digest
        return path

    def read(self, relative):
        return json.loads(self.source(relative).read_text())


def static_votes():
    manifest = json.loads(STATIC.read_text())
    folds, dev = manifest["folds"], manifest["dev"]
    original = json.loads((ROOT / "data/splits/train_cv5_folds.json").read_text())["folds"]
    check(all(original[i] == f for i, f in folds.items()), "Unexpected folds")
    plan = list(partition(folds, dev, lock.indexed(GROUP_FILE)))
    ids = sorted(set(folds) | set(dev))
    pinned = PinnedFiles(manifest["files"])
    votes = {name: {i: {} for i in ids} for name in ("opus", "deepseek")}
    for split, mapping, subset in (("train-cv", inputs.TRAIN, folds), ("dev", inputs.DEV, dev)):
        for key in ("domains", "drivers", "deepseek"):
            model, folder, field = mapping[key]
            source = "deepseek" if key == "deepseek" else "opus"
            column = inputs.column(pinned, Path("results") / model / folder, field, split, set(subset))
            for i, answer in column.items():
                votes[source][i][field] = answer
    return votes, plan, pinned.files


def blind_votes():
    table = online.jobs()
    data = {name: online.votes(name, table) for name in NEW[:-1]}
    data["sonnet"] = sonnet.votes()
    return data


def sources(field, mode):
    check(mode in MODELS and field in SPACE, "Unexpected input scope")
    fixed = ("opus", "deepseek") if field == DOM else ("opus",)
    return {"static": fixed, "blind": NEW}.get(mode, NEW + fixed)


def matrix(votes, ids, field, mode):
    def encode(f):
        return np.column_stack([SPACE[f].encode([votes[source][i][f] for i in ids])
                                for source in sources(f, mode)])
    opposite = DOM if field == DRV else DRV
    other = None if mode == "separate" else (SPACE[opposite], encode(opposite))
    return SPACE[field].features(encode(field), other)


def predict(votes, fit, held, labels, mode, field):
    check(set(fit).isdisjoint(held) and set(fit) == labels.keys(), "Unexpected training IDs")
    space = SPACE[field]
    train = matrix(votes, fit, field, mode)
    test = matrix(votes, held, field, mode)
    targets = space.encode([labels[i][field] for i in fit])
    utility = space.fit_predict(train, targets, test)
    check(np.isfinite(utility).all(), "Nonfinite estimate")
    return utility


def independent(votes, plan, gold):
    predictions = {s: {m: {} for m in MODELS} for s in lock.SPLITS}
    expected = {s: {} for s in lock.SPLITS}
    for split, fit, held in plan:
        labels = {i: {field: gold[i][field] for field in SPACE} for i in fit}
        check(expected[split].keys().isdisjoint(held), "Repeated case")
        for i in held:
            expected[split][i] = {}
        for mode in MODELS:
            for field, space in SPACE.items():
                values = predict(votes, fit, held, labels, mode, field)
                for i, row in zip(held, values):
                    predictions[split][mode].setdefault(i, {})[field] = list(space.answers[row.argmax()])
                    if mode == "coupled":
                        expected[split][i][field] = row
    return predictions, expected


def guard(votes, i, field, previous, utility):
    space = SPACE[field]
    old = space.index[frozenset(previous)]
    best = int(utility.argmax())
    answer = space.answers[best]
    support = sum(set(votes[source][i][field]) == set(answer) for source in NEW)
    return list(answer) if support >= 3 and utility[best] - utility[old] >= .35 else previous


def previous(split):
    prior = lock.indexed(PREV / split / "combined.jsonl")
    labels = {i: {f: r[f] for f in SPACE} for i, r in prior.items()}
    joined = compare.join(split, labels)
    check(all({k: prior[i][k] for k in row} == row for i, row in joined.items()), "Lock mismatch")
    return labels


def generate():
    votes, plan, static = static_votes()
    votes.update(blind_votes())
    ids = votes["opus"].keys()
    check(len(ids) == 577 and all(source.keys() == ids for source in votes.values()), "Incomplete sources")
    check(all(row.keys() == set(SPACE) for name in NEW for row in votes[name].values()),
          "Unexpected fields in blind votes")

    def digest(rows):
        return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()

    freeze(OUT / "plan.json", dict(run_id=RUN, partitions=plan, sources=static,
           blind={k: digest(votes[k]) for k in NEW}, previous=PREV.name, lock=lock.RUN,
           providers={**{k: online.MODELS[k][1] for k in NEW[:-1]}, "sonnet": sonnet.run.MODEL},
           protocol=lock.digest(Path(__file__).with_name("README.md")),
           blind_run=online.RUN, sonnet_run=sonnet.run.RUN))
    predictions, expected = independent(votes, plan, lock.indexed(ROOT / "data/raw/train.jsonl"))
    freeze(OUT / "independent.json", predictions)
    for split, arms in predictions.items():
        prior = previous(split)
        guarded = {i: {f: guard(votes, i, f, r[f], expected[split][i][f]) for f in SPACE}
                   for i, r in prior.items()}
        arms.update(previous=prior, any=compare.baseline(split), guard=guarded)
    compare.evaluate(OUT, "family-crossfit", predictions)


def report(split, rescore):
    arms = json.loads((OUT / split / "predictions.json").read_text())
    prior = previous(split)
    check(arms["previous"] == compare.join(split, prior) and
          arms["any"] == compare.join(split, compare.baseline(split)), "Changed references")
    stored = json.loads((OUT / "independent.json").read_text())[split]
    check(all(arms[k] == compare.join(split, stored[k]) for k in MODELS), "Changed independent predictions")
    if rescore:
        compare.score_split(OUT, "family-crossfit", split)
    summary = json.loads((OUT / split / "summary.json").read_text())
    ids = sorted(prior)
    _, weights = compare.weights(ids, lock.indexed(GROUP_FILE))
    truth = lock.indexed(ROOT / ("data/raw/dev.jsonl" if split == "dev" else "data/raw/train.jsonl"))
    record = {}
    for name, rows in arms.items():
        record[name] = {}
        for task, field in compare.FIELDS.items():
            delta = np.array([jaccard(rows[i][field], truth[i][field]) - jaccard(prior[i][field], truth[i][field])
                              for i in ids])
            record[name][task] = compare.contrast(delta, ids, weights)
    freeze(OUT / split / "vs-previous.json", record)
    print(split, summary["scores"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    if not args.score:
        from threadpoolctl import threadpool_limits
        with threadpool_limits(limits=1):
            generate()
    for s in lock.SPLITS:
        report(s, args.score)
