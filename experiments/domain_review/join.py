"""Combine independently recorded domain proposals without training on the evaluation rows."""
from collections import Counter, defaultdict
import json
from pathlib import Path

from . import collect, nvcal, nvopus, objects
from .run import DOM, check, core, freeze
from experiments.domain_lock import current

OUT = nvopus.OUT.parent / "20261230-domain-join-v1"
SECOND = core.ROOT / "results/analysis/domain-secondary/20261230-domain-secondary-v1"
OPUS = (nvopus.OUT, collect.OUT, nvcal.OUT)


def merge(base, *choices, need=1):
    """Count identical edits, preserving the original if eligible edits disagree."""
    proposals = [p for p in choices if set(p) != set(base)]
    support = Counter(frozenset(p) for p in proposals)
    eligible = {p for p, votes in support.items() if votes >= need}
    if len(eligible) == 1:
        return next(p for p in proposals if frozenset(p) in eligible)
    return base


def variants(old, views, available, asset, signals):
    def edits(view):
        return merge(old, view["fill"], view["reduce"])

    nv, other, cal = map(edits, views)
    both = merge(old, nv, other, need=2)
    stable = merge(old, nv, other, cal, need=2)
    first = next((edits(v) for v, ok in zip(views, available) if ok), old)
    first_effect = next((v["effect"] for v, ok in zip(views, available) if ok), old)
    payment = asset["instrument"]
    verified = merge(old, payment, signals, need=2)
    mechanism = merge(old, *(v["effect"] for v in views), need=2)
    secondary = merge(old, signals, asset["candidate"], *(v["addition"] for v in views), need=2)
    return {
        "candidate": merge(old, nv, payment),
        "router": merge(old, other, payment),
        "calibrated": merge(old, cal, payment),
        "ordered": merge(old, first, payment),
        "opus_only": nv,
        "dual": merge(old, both, payment),
        "consensus": merge(old, stable, payment),
        "extra_check": merge(old, stable, verified),
        "nv_verified": merge(old, nv, verified),
        "effect": merge(old, nv, views[0]["effect"], payment),
        "stable_effect": merge(old, stable, mechanism, payment),
        "ordered_effect": merge(old, first, first_effect, payment, asset["dual"]),
        "object": merge(old, stable, mechanism, payment, asset["dual"]),
        "supplement": merge(old, stable, mechanism, secondary),
        "signals": merge(old, stable, signals),
        "verdict": merge(old, *(v["direct"] for v in views), need=2),
    }


def load(path, split, anchor):
    raw = json.loads((path / split / "predictions.json").read_bytes())
    check(raw["baseline"] == anchor, "Domain baseline mismatch")
    for rows in raw.values():
        check(rows.keys() == anchor.keys() and all(
            row[k] == anchor[i][k] for i, row in rows.items() for k in core.FIXED), "Wrong fixed inputs")
    return {i: {name: rows[i][DOM] for name, rows in raw.items()} for i in anchor}


def prepare():
    current.verify()
    statuses = [json.loads((p / "coverage.json").read_bytes())["statuses"] for p in OPUS]
    trials, coverage = {}, {}
    paths = [Path(__file__), OUT / "protocol.md", current.ACTIVE, core.MANIFEST, Path(current.__file__)]
    for path in OPUS:
        paths.extend([path / "coverage.json", path / "decision.json"])
    for s in core.SPLITS:
        anchor = current.combine(s, None)
        domain = {i: row[DOM] for i, row in anchor.items()}
        arms = defaultdict(dict, baseline=domain)
        x, y, z, obj, aux = (load(p, s, anchor) for p in (*OPUS, objects.OUT, SECOND))
        paths.extend(p / s / "predictions.json" for p in (*OPUS, objects.OUT, SECOND))
        mask = Counter()
        same = shared = 0
        for i, old in domain.items():
            ok = [d[i] == "ok" for d in statuses]
            mask["".join(str(int(b)) for b in ok)] += 1
            if all(ok[:2]):
                shared += 1
                same += set(x[i]["direct"]) == set(y[i]["direct"])
            for name, proposal in variants(old, (x[i], y[i], z[i]), ok, obj[i], aux[i]["signals"]).items():
                arms[name][i] = proposal
        coverage[s] = dict(n=len(anchor), availability=dict(mask), common=shared, same_direct=same)
        trials[s] = dict(arms)
    freeze(OUT / "decision.json", dict(run_id=OUT.name, input_runs=[p.name for p in OPUS],
           availability=coverage, inputs=core.pathmap(paths)))
    return trials


if __name__ == "__main__":
    core.evaluate(OUT, "domain-join", prepare())
