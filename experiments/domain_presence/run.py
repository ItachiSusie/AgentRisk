"""Pure inference rules for flips between empty and nonempty Task 2a decisions."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.domain_lock import core
from experiments.evidence_pairs.score import DOM, DRV, LEV, NONE, check, freeze
from experiments.family_crossfit import run as static
from experiments.kimi_residual import checks, review
from experiments.model_family import score as family
from common import validate_prediction

RUN = "20261230-domain-presence-v1"
OUT = ROOT / "results/analysis/domain-presence" / RUN
DIRECT = ("q27", "kimi", "glm", "gemini", "sonnet")
ARMS = ("baseline", "candidate", "clear", "fill", "strict", "low", "level", "grounded", "combined", "action")


def count(domains):
    """At most one vote per family on each domain or on absence of harm."""
    check(set(domains) == set(DIRECT) | {"opus", "deepseek"}, "Incomplete direct votes")
    groups = {}
    for name, values in domains.items():
        validate_prediction({DOM: values}, "task2a")
        key = "claude" if name in ("opus", "sonnet") else name
        groups.setdefault(key, set()).update(v for v in values if v not in NONE[DOM])
    absent = sum(not labels for labels in groups.values())
    support = Counter(label for labels in groups.values() for label in labels)
    independent = Counter(label for k, labels in groups.items() if k != "kimi" for label in labels)
    return absent, support, independent


def leader(support, threshold):
    best = support.most_common(2)
    if best and best[0][1] >= threshold and (len(best) == 1 or best[0][1] > best[1][1]):
        return [best[0][0]]
    return None


def decide(domain, drivers, level, domains, residual=None, gap=None):
    """This function receives only predictions. It has no ID, split or label argument."""
    validate_prediction({DOM: domain}, "task2a")
    validate_prediction({DRV: drivers}, "task2b")
    validate_prediction({LEV: level}, "task1")
    absent, support, independent = count(domains)
    v, g = residual or {}, gap or {}
    safe, no_driver = domain == NONE[DOM], drivers == NONE[DRV]
    confirmed = v.get("risk", 0) >= 2 and v.get("grounded") and v.get("effect") != "none"
    clearable = not safe and no_driver and level == 1 and not confirmed
    clear = NONE[DOM] if clearable and absent >= 4 else None
    fill = leader(support, 2) if safe and not no_driver else None
    stricter = NONE[DOM] if clearable and absent >= 5 else None
    if safe and not no_driver:
        stricter = leader(support, 3)

    anchored = g.get("observed") and g.get("proposed")
    low = NONE[DOM] if (not safe and no_driver and level == 2 and absent >= 2
                        and v.get("risk") == 0 and anchored and g["impact"] == "absent"
                        and not g["unresolved"]) else None
    missed = safe and no_driver
    higher = leader(support, 2) if missed and level >= 2 else None
    rescue = None
    if missed and confirmed and v["fact_gap"] and (v["effect"] != "delay" or v["urgency"]):
        rescue = leader(Counter({k: independent[k] for k in v[DOM]}), 1)
    change = None
    if missed and anchored and v.get("mode") == "execute" and g["step"] == "change":
        label = checks.LABELS.get(g["affected"])
        if label and independent[label]:
            change = [label]

    candidate = clear or fill
    combined = candidate or low or rescue
    choices = dict(baseline=domain, candidate=candidate, clear=clear, fill=fill, strict=stricter,
                   low=low, level=higher, grounded=rescue, combined=combined, action=combined or change)
    return {name: list(choices[name] or domain) for name in ARMS}


def evidence(module, paths):
    """Read only previously coded, digest-bound evidence. Never rebuild requests."""
    source = module.OUT / "requests.json"
    manifest = json.loads(source.read_text())
    check(manifest["model"] == review.MODEL and manifest["run_id"] == module.RUN, "Bad source")
    paths.add(source)
    data = {}
    for key, job in manifest["jobs"].items():
        path = module.OUT / "votes" / (key + ".json")
        rec = json.loads(path.read_text())
        paths.add(path)
        check(rec["model"] == review.MODEL and rec["sha256"] == job["sha256"], "Different evidence")
        check(set(job["ids"]) == rec["votes"].keys() and not data.keys() & rec["votes"].keys(),
              "Missing or repeated evidence ID")
        data.update(rec["votes"])
    return data


def predict(base, sources, residual, gaps):
    check(all(rows.keys() == base.keys() for rows in sources.values()), "Coverage mismatch")
    trials = {a: {} for a in ARMS}
    for i, row in base.items():
        domains = {m: table[i] for m, table in sources.items()}
        choices = decide(row[DOM], row[DRV], row[LEV], domains, residual.get(i), gaps.get(i))
        for name, values in choices.items():
            validate_prediction({DOM: values}, "task2a")
            check(values == row[DOM] or (values == NONE[DOM]) != (row[DOM] == NONE[DOM]),
                  "Non-presence edit")
            trials[name][i] = values
    return trials


def prepare():
    doc = core.manifest()
    paths = {core.MANIFEST, Path(__file__), Path(core.__file__), Path(static.__file__),
             Path(checks.__file__), static.STATIC, OUT / "protocol.md", OUT / "rules.md"}
    old, _, pinned = static.static_votes()
    residual = evidence(review, paths)
    gaps = evidence(checks, paths)
    trials, signatures = {}, {}
    changed = Counter()
    for split in core.SPLITS:
        base = core.base_rows(split, doc)
        file = family.OUT / split / "predictions.json"
        paths.update((file, core.SOURCE / split / "combined.jsonl"))
        rows = json.loads(file.read_text())
        sources = {m: {i: r[DOM] for i, r in rows[m].items()} for m in DIRECT}
        sources.update({m: {i: r[i][DOM] for i in base} for m, r in old.items()})
        trials[split] = predict(base, sources, residual, gaps)
        signatures[split] = {i: {**{k: row[k] for k in (DOM, DRV, LEV)},
                                 "direct": {k: v[i] for k, v in sources.items()}} for i, row in base.items()}
    for i, before in signatures["gate"].items():
        after = signatures["train"][i]
        changed.update(k for k in before if before[k] != after[k])
        if before == after:
            check(all(trials["train"][a][i] == trials["gate"][a][i] for a in ARMS),
                  "Different outputs from identical inputs")
    freeze(OUT / "sources.json", dict(run_id=RUN, frozen=core.RUN, arms=ARMS,
                                     gate_train_input_differences=dict(changed), inputs=core.pathmap(paths) | pinned))
    return trials


if __name__ == "__main__":
    summary = core.evaluate(OUT, "domain-presence", prepare())
    for split, row in summary.items():
        print(split, {name: round(v, 6) for name, v in row["scores"].items()})
