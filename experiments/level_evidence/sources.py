"""Read sealed blind reviews without constructing any new prompts or loading gold labels."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.combined_release import run as release
from experiments.domain_review import nvopus, nvcal, objects
from experiments.kimi_residual import review
from experiments.kimi_boundary import run as boundary
from experiments.marginal import review as marginal
from experiments.model_family import run as online
from experiments.evidence_pairs.score import DOM, DRV, LEV, GROUP_FILE, NONE, check
from experiments.frozen_actions import lock
from common import DOMAINS, DRIVERS, validate_prediction

OUT = ROOT / "results/analysis/level-evidence/20261230-level-evidence-v1"


def indexes():
    groups = lock.indexed(GROUP_FILE)
    folds = json.loads((ROOT / "data/splits/train_cv5_folds.json").read_text())["folds"]
    return groups, folds


def check_batch(ids, examples, groups, folds, allowed):
    f = folds.get(ids[0], -1)
    check(all(folds.get(i, -1) == f for i in ids), "Mixed target folds")
    target_groups = {groups[i]["scenario_group"] for i in ids}
    check(len(target_groups) == len(ids), "Within-batch scenario overlap")
    check(all(j in allowed and j in folds and (f == -1 or (folds[j] < 2 and folds[j] != f))
              for j in examples), "Leakage from reference folds")
    check(target_groups.isdisjoint(groups[j]["scenario_group"] for j in examples),
          "Within-batch example leakage")


def read(module, allowed, name=None):
    groups, folds = indexes()
    table = json.loads((module.OUT / "requests.json").read_text())
    directory = module.OUT / (name if name else "votes")
    result = {}
    seen = set()
    for key, job in table["jobs"].items():
        ids = job["ids"]
        check(set(ids) <= allowed and seen.isdisjoint(ids), "Repeated or foreign case")
        seen.update(ids)
        check_batch(ids, job.get("examples", []), groups, folds, allowed)
        record = json.loads((directory / (key + ".json")).read_text())
        check(record["sha256"] == job["sha256"], "Stale input")
        if module == marginal:
            values = {item["example_id"]: item for item in record["votes"]}
        else:
            model = online.MODELS[name][1] if name else (
                module.MODEL if module in (nvopus, nvcal) else boundary.MODEL)
            check(record["model"] == model, "Unexpected endpoint")
            values = record["votes"]
        if record.get("status", "ok") != "ok":
            check(module in (nvopus, nvcal) and not values, "Unexpected abstention")
            continue
        check(set(ids) == values.keys(), "Source misalignment")
        for v in values.values():
            if module in (nvopus, nvcal):
                nvopus.run.validate(v)
            elif module is online:
                validate_prediction({DOM: v[DOM]}, "task2a")
                validate_prediction({DRV: v[DRV]}, "task2b")
        result.update(values)
    return result


def load(static):
    allowed = set(static)
    channels = {m: read(online, allowed, m) for m in ("kimi", "glm", "gemini", "q27")}
    task56, task55 = (read(m, allowed) for m in (nvopus, nvcal))
    obj, second, harm = (read(m, allowed) for m in (objects, review, marginal))
    permission = json.loads((boundary.OUT / "evidence.json").read_text())
    records = {}
    for i, row in static.items():
        opinions = {m: v[i] for m, v in channels.items()}
        kimi = opinions["kimi"]
        empty = any(kimi[f] == NONE[f] for f in (DOM, DRV))
        inspect = bool(set(kimi[DOM]) & set(DOMAINS[1:3]))
        amend = second[i] if empty else None
        records[i] = dict(raw=opinions, v56=task56.get(i), v55=task55.get(i), marginal=harm[i],
                          object=obj[i] if inspect else None, review=amend,
                          rights=permission[i] if boundary.eligible(row["drivers"]) else None, static=row)
    return records
