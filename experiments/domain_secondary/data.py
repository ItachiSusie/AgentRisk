"""Pin the static annotation sources and separate the few-shot review."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.domain_lock import core
from experiments.family_crossfit import run as family
from experiments.evidence_pairs import repairs
from experiments.evidence_pairs.score import DOM, DRV, GROUP_FILE, check, freeze
from experiments.frozen_actions import lock
from experiments.kimi_boundary import run as boundary
from experiments.kimi_residual import extra
from experiments.marginal import review
from common import DOMAINS, validate_prediction

OUT = ROOT / "results/analysis/domain-secondary/20261230-domain-secondary-v1"
LABELS, NONE = DOMAINS[:-1], DOMAINS[-1]
NAMES = ("opus", "deepseek", "kimi", "glm", "gemini", "sonnet", "q27", "impact", "cause")


def read_batches(module, groups, folds):
    """Verify membership and hashes without recreating prompts or accessing training examples."""
    table = json.loads((module.OUT / "requests.json").read_text())
    records = {}
    for key, job in table["jobs"].items():
        ids = job["ids"]
        row = json.loads((module.OUT / "votes" / (key + ".json")).read_text())
        check(row["sha256"] == job["sha256"], "Changed input")
        check(len(set(groups[i]["scenario_group"] for i in ids)) == len(ids), "Duplicate scenario")
        f = folds.get(ids[0], -1)
        check(all(folds.get(i, -1) == f for i in ids), "Mixed folds")
        if module == extra:
            pool = set(job["examples"])
            check(pool <= folds.keys() and (f == -1 or all(folds[j] < 2 and folds[j] != f for j in pool)),
                  "Example outside allowed folds")
            check({groups[j]["scenario_group"] for j in pool}.isdisjoint(
                  groups[i]["scenario_group"] for i in ids), "Shared example groups")
            check(row["model"] == boundary.MODEL, "Unexpected review model")
            values = row["votes"]
        else:
            check(not job.get("examples"), "Unexpected demonstration")
            values = {r["example_id"]: r for r in row["votes"]}
        check(values.keys() == set(ids) and records.keys().isdisjoint(ids), "Case drift")
        records.update(values)
    return records


def layout():
    return (lock.indexed(GROUP_FILE),
            json.loads((ROOT / "data/splits/train_cv5_folds.json").read_text())["folds"])


def static():
    sources, plan, _ = family.static_votes()
    sources.update(family.blind_votes())
    sources["q27"] = family.online.votes("q27", family.online.jobs())
    groups, folds = layout()
    cause = read_batches(repairs, groups, folds)
    harm = read_batches(review, groups, folds)
    rights = json.loads((boundary.OUT / "evidence.json").read_text())
    results = {}
    for i, opus in sources["opus"].items():
        row = {k: votes[i][DOM] for k, votes in sources.items()}
        marginal = harm[i]
        labels = [review.D[marginal["domain"]]]
        if marginal["extra_domain"] != "none" and marginal["domain_support"] in ("likely", "direct"):
            labels.append(review.D[marginal["extra_domain"]])
        row["impact"] = labels if marginal["strength"] in ("clear", "real") else [NONE]
        row["cause"] = cause[i][DOM]
        check(row.keys() == set(NAMES), "Source drift")
        for answer in row.values():
            validate_prediction({DOM: answer}, "task2a")
        # A boundary response originally triggered only by a dynamic answer is never used in training.
        rights_row = rights[i] if boundary.eligible(opus[DRV]) else None
        results[i] = (row, marginal, rights_row)
    return results, plan


def late_reviews():
    return read_batches(extra, *layout())
