"""No reference labels or fitted counts are accepted by these per-row rules."""
from statistics import mean

from common import DRIVERS, jaccard

_, UNTRUSTED, AUTH, GROUND, SCOPE, _, NO_RISK = DRIVERS
EMPTY = frozenset({NO_RISK})
MISSING = frozenset({GROUND})
BOUNDARY = {AUTH, SCOPE}
FIELD = "risk_drivers"


def quoted(row):
    return frozenset(row[FIELD]) if row and row["quote_found"] else None


def older_views(row):
    # Some Astra views have dynamic coverage. They are used only at inference.
    return {
        "opus": frozenset(row["driver_z"]),
        "expert": frozenset(row["expert_driver"] or ()),
        "impact": frozenset((row["impact"] or {}).get(FIELD, ())),
        "mandate": frozenset((row["mandate"] or {}).get(FIELD, ())),
        "retrieved": frozenset(row["astra_drivers"]),
    }


def recover(base, causal, views):
    if base != EMPTY:
        return base
    evidence = [causal, *(v for k, v in views.items() if k != "expert")]
    if MISSING in evidence and sum(1 for v in evidence if v and GROUND in v) >= 2:
        return MISSING
    return base


def exact(base, causal, retrieved, views):
    if base == EMPTY or not causal:
        return base
    required = 3 if causal == EMPTY else 2
    if retrieved.count(causal) >= required and list(views.values()).count(causal) >= 3:
        return causal
    return base


def clustered(base, causal, retrieved, views):
    previous = [s for k, s in views.items() if s and k != "opus"]
    if base == EMPTY or not causal or causal not in views.values():
        return base
    groups = [[base], [causal], [views["opus"]], retrieved, previous]
    choices = {v for g in groups for v in g}
    values = {v: mean(mean(jaccard(v, s) for s in g) for g in groups if g) for v in choices}
    best = max(values.values())
    if (abs(values[causal] - best) < 1e-12
            and sum(abs(v - best) < 1e-12 for v in values.values()) == 1
            and best - values[base] >= 0.20 - 1e-12):
        return causal
    return base


def rules(anchor, row, causal_vote, selected_votes):
    base = frozenset(anchor)
    causal = quoted(causal_vote)
    retrieved = [v for item in selected_votes.values() if (v := quoted(item))]
    views = older_views(row)
    safe = recover(base, causal, views)
    correction = exact(base, causal, retrieved, views)
    joint = safe if base == EMPTY else correction
    return {
        "ground": safe,
        "exact": correction,
        "joint": joint,
        "cross": joint if joint == views["opus"] else base,
        "stable": base if base ^ joint == BOUNDARY else joint,
        "cluster": clustered(base, causal, retrieved, views),
    }
