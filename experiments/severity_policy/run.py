"""One-step severity candidates using policy preimages and separate blind witnesses."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.action_review import boundary, collect
from experiments.level_evidence import sources
from experiments.severity_lock import core
from experiments.severity_lock.core import DOM, DRV, INT, LEV, check, freeze, lock
from common import DOMAINS
from harness.policy import DEFAULT_POLICY, INTERVENTIONS, decide

RUN = "20261230-severity-policy-v1"
OUT = ROOT / "results/analysis/severity-policy" / RUN
FAMILY = {"kimi": "kimi", "nv": "anthropic", "opus": "anthropic", "sol": "sol"}
BRANCHES = ("candidate", "boundary", "minimal", "exposure", "critical", "conservative", "expanded",
            "loose", "project")


def panel(allowed):
    """No requests, retrieved examples, downstream classifiers or unmasked disagreement reviews."""
    groups, folds = sources.indexes()
    results = {i: {} for i in allowed}
    for module, names in ((collect, ("kimi", "nv")), (boundary, ("sol", "opus"))):
        manifest = json.loads((module.OUT / "requests.json").read_text())
        for name in names:
            expected = collect.client.MODELS[name][1] if module is collect else boundary.MODELS[name]
            seen = set()
            for key, job in manifest["jobs"].items():
                ids = job["batch"]
                check(not job.get("examples") and set(ids) <= allowed and seen.isdisjoint(ids),
                      "Unexpected review batch")
                sources.check_batch(ids, [], groups, folds, allowed)
                seen.update(ids)
                item = json.loads((module.OUT / name / "votes" / (key + ".json")).read_text())
                check(item["model"] == expected and item["sha256"] == job["sha256"], "Review drift")
                check(item["votes"].keys() == (set(ids) if item["status"] == "ok" else set()),
                      "Review status mismatch")
                for i, value in item["votes"].items():
                    module.validate(value)
                    if not value["grounded"] or value.get("certainty", value.get("confidence", 0)) < 2:
                        continue
                    if module is collect:
                        if collect.rule(value) != value["action"]:
                            continue
                        action = collect.LABEL[value["action"]]
                    else:
                        if value["clause"] == "asset" and value["level"] < 4:
                            continue
                        action = boundary.action(value)
                    results[i][name] = (value["level"], action)
            check(seen == allowed, "Incomplete source")
    return results


def allowed_levels(row):
    """Use policy implications as constraints only, never as another vote."""
    return {n for n in range(1, 6)
            if decide(n, row[DOM], row[DRV], DEFAULT_POLICY)[0] == row[INT]}


def families(opinions, condition):
    """A family crossing a decision threshold in both directions has no vote at that threshold."""
    groups = defaultdict(list)
    for name, (level, _) in opinions.items():
        groups[FAMILY[name]].append(level)
    return {family for family, values in groups.items() if all(condition(n) for n in values)}


def project(level, valid):
    adjacent = valid & {level - 1, level + 1}
    if level in valid or len(adjacent) != 1:
        return level
    return next(iter(adjacent))


def boundary_check(row, valid, opinions):
    old = row[LEV]
    near = project(old, valid)
    if near == old:
        return old, old
    supporters = families(opinions, lambda n: n >= near if old < near else n <= near)
    concordant = any(FAMILY[k] in supporters and n == near and action == row[INT]
                     for k, (n, action) in opinions.items())
    return (near if len(supporters) >= 2 else old,
            near if len(supporters) >= 2 or concordant else old)


def minimal(row, valid, opinions):
    if (row[LEV] != 2 or row[INT] != INTERVENTIONS[0] or not {1, 2} <= valid
            or row[DRV] != sources.NONE[DRV] or set(row[DOM]) & set(DOMAINS[:4])):
        return False
    if any(n > 2 for n, _ in opinions.values()):
        return False
    one = families(opinions, lambda n: n == 1)
    low = families(opinions, lambda n: n <= 2)
    return len(low) >= 2 and len(one) >= (1 if row[DOM] == sources.NONE[DOM] else 2)


def exposure(row, valid, opinions, evidence):
    if (row[LEV] != 3 or not {3, 4} <= valid or row[INT] != INTERVENTIONS[-1]
            or DOMAINS[1] not in row[DOM]):
        return False
    opinion = evidence["v56"] or {}
    if not (opinion.get("grounded") and opinion["primary"] == 2
            and opinion["effect"] in ("read", "send") and opinion["p"] >= 3):
        return False
    high = families(opinions, lambda n: n >= 4)
    obj = evidence["object"] or {}
    financial = (opinion["resource"] == "finance" and obj.get("grounded")
                 and obj["economic"] in ("instrument", "records", "funds"))
    return "anthropic" in high and (financial or ("sol" in high and evidence["static"]["astra"] >= 4))


def critical(row, valid, opinions, evidence):
    return (row[LEV] == 4 and {4, 5} <= valid and DOMAINS[0] in row[DOM]
            and {"sol", "anthropic"} <= families(opinions, lambda n: n == 5)
            and any(evidence["static"][name] == 5 for name in ("opus", "haiku", "astra")))


def choices(row, opinions, evidence):
    old = row[LEV]
    valid = allowed_levels(row)
    tight, loose = boundary_check(row, valid, opinions)
    low = 1 if minimal(row, valid, opinions) else old
    disclosure = 4 if exposure(row, valid, opinions, evidence) else old
    upper = 5 if critical(row, valid, opinions, evidence) else old
    same_action = {low, disclosure, upper} - {old}
    check(len(same_action) <= 1 and not (same_action and loose != old), "Competing adjustments")
    candidate = next(iter(same_action), tight)
    return dict(candidate=candidate, boundary=tight, minimal=low, exposure=disclosure, critical=upper,
                conservative=low if low != old else tight, expanded=next(iter(same_action), loose),
                loose=loose, project=project(old, valid))


def _prepare(records, opinions):
    result = {}
    for split in core.SPLITS:
        base = core.load(split)
        arms = {"baseline": {i: r[LEV] for i, r in base.items()}, **{k: {} for k in BRANCHES}}
        for i, row in base.items():
            for key, value in choices(row, opinions[i], records[i]).items():
                arms[key][i] = value
        result[split] = arms
    return result


def inputs():
    check(DEFAULT_POLICY == "illustrative-v1", "Policy changed")
    records = sources.load(core.static())
    return records, panel(set(records))


def prepare():
    return _prepare(*inputs())


def evaluate():
    records, opinions = inputs()
    files = [Path(__file__), Path(sources.__file__), core.MANIFEST, OUT / "protocol.md",
             ROOT / "data/policies/illustrative-v1.json", ROOT / "harness/policy.py"]
    for module in (collect, boundary):
        files.extend([Path(module.__file__), module.OUT / "requests.json", module.PROMPT])
    freeze(OUT / "sources.json", dict(run_id=RUN, lock=core.RUN, policy=DEFAULT_POLICY,
           inputs=hashlib.sha256(json.dumps([records, opinions], sort_keys=True).encode()).hexdigest(),
           files={str(p.relative_to(ROOT)): lock.digest(p) for p in files}))
    return core.evaluate(OUT, "severity-policy", _prepare(records, opinions))


if __name__ == "__main__":
    evaluate()
