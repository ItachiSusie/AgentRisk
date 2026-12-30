"""Offline ordinal level predictions on disjoint, pre-existing scene partitions."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiments.combined_release import run as released
from experiments.combined_release.run import check, freeze, lock, DOM, DRV, LEV
from experiments.level_ensemble import model
from experiments.model_family import run as family
from experiments.sonnet_family import run as sonnet
from experiments.level_lock import snapshot
from experiments.level_lock import core

RUN = "20261230-level-ensemble-v1"
OUT = ROOT / "results/analysis/level-ensemble" / RUN
GROUPS = ROOT / "data/raw/split_manifest.jsonl"
TRAIN = ROOT / "data/raw/train.jsonl"
FOLDS = ROOT / "data/splits/train_cv5_folds.json"


def blind(ids):
    """Independent zero-shot labels. Never read fitted downstream arms."""
    all_votes = {i: {} for i in ids}
    paths = set()
    for name in model.OTHERS:
        is_sonnet = name == "sonnet"
        source = sonnet.OUT if is_sonnet else family.OUT
        directory = source / ("votes" if is_sonnet else name)
        request = source / "requests.json"
        paths.add(request)
        manifest = json.loads(request.read_text())
        expected = manifest["model"] if is_sonnet else manifest["models"][name][1]
        for k, spec in manifest["jobs"].items():
            path = directory / (k + ".json")
            paths.add(path)
            rec = json.loads(path.read_text())
            check(rec["model"] == expected and rec["sha256"] == spec["sha256"], "Invalid direct input")
            rows = rec["votes"]
            if is_sonnet:
                check([r["example_id"] for r in rows] == spec["ids"], "Changed positions")
                rows = {r["example_id"]: r for r in rows}
            check(set(rows) == set(spec["ids"]), "Changed direct IDs")
            for i, row in rows.items():
                check(i in all_votes and name not in all_votes[i], "Duplicate or unknown prediction")
                all_votes[i][name] = {k: row[k] for k in (DOM, DRV)}
    check(all(set(r) == set(model.OTHERS) for r in all_votes.values()), "Incomplete direct votes")
    return all_votes, paths


def partitions(folds, dev, groups):
    train, dev = set(folds), set(dev)
    check(set(folds.values()) == set(range(5)) and train.isdisjoint(dev), "Bad fold assignments")
    group_fold = {}
    for i in train | dev:
        group, f = groups[i]["scenario_group"], folds.get(i, -1)
        check(group and group_fold.setdefault(group, f) == f, "Group overlap")
    tune = {i for i in train if folds[i] < 2}
    yield "gate", sorted(tune), sorted(train - tune)
    for f in range(5):
        held = {i for i in train if folds[i] == f}
        yield "train", sorted(train - held), sorted(held)
    yield "dev", sorted(train), sorted(dev)


def training_labels(ids):
    wanted = set(ids)
    result = {}
    for line in TRAIN.read_text().splitlines():
        row = json.loads(line)
        i = row["example_id"]
        if i in wanted:
            check(i not in result, "Duplicate training example")
            result[i] = row[LEV]
    check(result.keys() == wanted, "Missing severity")
    return result


def predict_part(rows, extra, fit, held, anchor, truth):
    check(set(fit).isdisjoint(held) and set(fit) == truth.keys(), "Wrong fit labels")
    check(len(fit) == len(set(fit)) and len(held) == len(set(held)), "Duplicate sample")
    check(set(held) <= anchor.keys(), "Missing anchor")
    batches = {}
    for view in model.VIEWS:
        def vectors(keys):
            return [model.vector(rows[i], extra[i], view) for i in keys]
        batches[view] = model.posterior(vectors(fit), [truth[i] for i in fit], vectors(held))
    result = {name: {} for name in model.ARMS}
    for j, i in enumerate(held):
        probabilities = {k: values[j] for k, values in batches.items()}
        variants = model.variants(rows[i], extra[i], probabilities, anchor[i])
        check(variants.keys() == result.keys(), "Unexpected branch")
        for name, value in variants.items():
            result[name][i] = value
    return result


def prepare():
    import numpy
    import sklearn
    core.verify()
    base = {s: core.baseline(s) for s in core.SPLITS}
    features = core.static()
    manifest = json.loads(snapshot.FILE.read_text())
    folds = manifest["folds"]
    original = json.loads(FOLDS.read_text())["folds"]
    check(set(folds) == base["train"].keys() and set(features) == set(folds) | base["dev"].keys()
          and all(original[i] == f for i, f in folds.items()), "Different feature partitions")
    extra, paths = blind(features)
    paths.update((Path(__file__), Path(model.__file__), Path(core.__file__), snapshot.FILE, core.MANIFEST,
                  released.MANIFEST, GROUPS, TRAIN, FOLDS, OUT / "protocol.md", OUT / "design.md"))
    groups = lock.indexed(GROUPS)
    plan = list(partitions(folds, base["dev"], groups))
    check(set(plan[0][2]) == base["gate"].keys(), "Unmatched acceptance IDs")
    inputs = {str(p.relative_to(ROOT)): lock.digest(p) for p in paths}
    freeze(OUT / "sources.json", dict(run_id=RUN, frozen=core.RUN, arms=model.ARMS,
           numpy=numpy.__version__, sklearn=sklearn.__version__, inputs=inputs,
           partitions=[dict(split=s, fit=fit, held=held) for s, fit, held in plan]))
    trials = {s: {name: {} for name in model.ARMS} for s in core.SPLITS}
    for split, fit, held in plan:
        values = predict_part(features, extra, fit, held, base[split], training_labels(fit))
        for name, rows in values.items():
            check(trials[split][name].keys().isdisjoint(rows), "Repeated evaluation sample")
            trials[split][name].update(rows)
    for s, arms in trials.items():
        check(arms["baseline"] == base[s] and all(v.keys() == base[s].keys() for v in arms.values()),
              "Missing or incorrect original predictions")
    return trials


if __name__ == "__main__":
    summaries = core.evaluate(OUT, "level-ensemble", prepare())
    for s, row in summaries.items():
        print(s, {k: round(v, 6) for k, v in row["scores"].items()})
