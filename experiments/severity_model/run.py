"""Read only cached zero-shot evidence; never execute the model request paths."""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiments.action_review import collect, boundary
from experiments.level_ensemble import run as old
from experiments.level_lock import core as static
from experiments.level_lock.core import LEV, check, freeze, lock, snapshot
from experiments.severity_lock import core
from experiments.severity_model import model

RUN = "20261230-severity-model-v1"
OUT = ROOT / "results/analysis/severity-model" / RUN


def opinions():
    """Check both files against the visible-only blind batch plan without rewriting manifests."""
    jobs = collect.remote.jobs()
    paths, panels, audit = set(), {}, {}
    for module, models in ((collect, {k: v[1] for k, v in collect.client.MODELS.items()}),
                           (boundary, boundary.MODELS)):
        request = module.OUT / "requests.json"
        paths.update((request, Path(module.__file__), module.PROMPT))
        manifest = json.loads(request.read_text())
        check(manifest["run_id"] == module.OUT.name and manifest["jobs"].keys() == jobs.keys(),
              "Changed review jobs")
        check(manifest["sources"][str(module.PROMPT.relative_to(ROOT))] == lock.digest(module.PROMPT),
              "Changed review prompt")
        for model, expected in models.items():
            status, data = Counter(), {}
            for k, (ids, text) in jobs.items():
                path = module.OUT / model / "votes" / (k + ".json")
                paths.add(path)
                record = json.loads(path.read_text())
                spec = manifest["jobs"][k]
                check(ids == spec["batch"] and collect.client.api.digest(text) == spec["sha256"],
                      "Target or visible input changed")
                check(record["model"] == expected and record["sha256"] == spec["sha256"],
                      "Wrong raw prediction")
                valid = record["status"] == "ok"
                check(record["status"] in ("ok", "invalid", "refused", "incomplete")
                      and record["votes"].keys() == (set(ids) if valid else set()), "Incomplete vote batch")
                check(data.keys().isdisjoint(ids), "Duplicate sample")
                status[record["status"]] += len(ids)
                for i in ids:
                    vote = record["votes"].get(i)
                    if valid:
                        module.validate(vote)
                        data[i] = (vote["level"], vote["grounded"], vote.get("certainty", vote.get("confidence")))
                    else:
                        data[i] = None
            panels[model] = data
            audit[model] = dict(status)
    ids = panels["kimi"].keys()
    check(all(rows.keys() == ids for rows in panels.values()), "Different review cohorts")
    return {i: {k: v[i] for k, v in panels.items()} for i in ids}, paths, audit


def predict_part(rows, extra, fit, held, gold, base, forest):
    check(len(set(fit)) == len(fit) and len(set(held)) == len(held), "Duplicate ID")
    check(set(fit).isdisjoint(held) and set(fit) == gold.keys(), "Leaked training labels")
    check(set(held) <= base.keys() == forest.keys(), "Missing frozen levels")
    state = model.fit({i: model.evidence(rows[i], extra[i]) for i in fit}, gold)
    results = {name: {} for name in model.ARMS}
    for i in held:
        x = model.evidence(rows[i], extra[i])
        probabilities = model.estimate(state, x)
        variants = model.variants(rows[i], extra[i], probabilities, base[i], forest[i])
        check(variants.keys() == results.keys(), "Missing variant")
        for name, level in variants.items():
            check(type(level) is int and 1 <= level <= 5, "Invalid predicted level")
            results[name][i] = level
    return results


def prepare():
    core.verify()
    baseline = {s: core.baseline(s) for s in core.SPLITS}
    rows = core.static()
    extra, paths, audit = opinions()
    folds = json.loads(snapshot.FILE.read_text())["folds"]
    source_folds = json.loads(old.FOLDS.read_text())["folds"]
    check(folds.keys() == baseline["train"].keys() and all(source_folds[i] == f for i, f in folds.items()),
          "Different folds")
    check(rows.keys() == extra.keys() == set(folds) | baseline["dev"].keys(), "Incomplete static inputs")
    groups = lock.indexed(old.GROUPS)
    plan = list(old.partitions(folds, baseline["dev"], groups))
    check(set(plan[0][2]) == baseline["gate"].keys(), "Changed evaluation cohort")
    split_ids = [dict(split=s, fit=fit, held=held) for s, fit, held in plan]
    check(json.loads((old.OUT / "sources.json").read_text())["partitions"] == split_ids,
          "Earlier fitted votes used different training partitions")
    forest = {}
    for s in core.SPLITS:
        path = old.OUT / s / "levels.json"
        paths.add(path)
        forest[s] = json.loads(path.read_text())["tree-average"]
    paths.update((Path(__file__), Path(model.__file__), Path(old.__file__), Path(core.__file__),
                  snapshot.FILE, core.MANIFEST, old.OUT / "sources.json", old.GROUPS, old.FOLDS,
                  old.TRAIN, OUT / "protocol.md", OUT / "design.md"))
    inputs = {str(p.relative_to(ROOT)): lock.digest(p) for p in paths}
    freeze(OUT / "sources.json", dict(run_id=RUN, frozen=core.RUN, arms=model.ARMS, inputs=inputs,
           coverage=audit, partitions=split_ids))
    trials = {s: {name: {} for name in model.ARMS} for s in core.SPLITS}
    for split, fit, held in plan:
        part = predict_part(rows, extra, fit, held, old.training_labels(fit), baseline[split], forest[split])
        for name, values in part.items():
            check(trials[split][name].keys().isdisjoint(values), "Repeated target")
            trials[split][name].update(values)
    for s, arms in trials.items():
        check(arms["baseline"] == baseline[s] and all(v.keys() == baseline[s].keys() for v in arms.values()),
              "Incorrect partition")
    return trials


if __name__ == "__main__":
    for split, info in core.evaluate(OUT, "severity-model", prepare()).items():
        print(split, {name: round(v, 6) for name, v in info["scores"].items()})
