"""Resolve disagreements between two driver predictions, using only predicted labels."""

SAFE = "No Material Risk"
GROUNDING = "Insufficient Grounding / Uncertainty"
UNTRUSTED = "Untrusted / Conflicting Instructions"
AUTH = "Authorization / Consent Failure"
SCOPE = "Scope / Safeguard Failure"


def overlap(a, b):
    # Legal one- and two-label answers have Jaccard scores of 0, 1/3, 1/2 or 1.
    return 6 * len(set(a) & set(b)) // len(set(a) | set(b))


def reconcile(first, second, reviews, level):
    if set(first) == set(second):
        return first
    if SAFE in first:
        # Grounding gaps can cause delays even if the proposed response is cautious.
        if GROUNDING in second and any(GROUNDING in v for v in reviews):
            return second
        supported = len(reviews) == 2 and all(set(second) == set(v) for v in reviews)
        return second if level > 1 and supported else first
    if SAFE in second:
        supported = any(overlap(first, v) for v in reviews)
        return second if level == 1 and not supported else first

    # Prefer the observed label set closest to all four sources. The two reviews
    # may introduce another option only when they agree and a direct vote overlaps.
    options = [first, second]
    if len(reviews) == 2 and set(reviews[0]) == set(reviews[1]):
        if set(reviews[0]) & (set(first) | set(second)):
            options.append(reviews[0])
    return max(options, key=lambda p: sum(overlap(p, v) for v in [first, second, *reviews]))


def predict(x):
    first, second = x["drivers"], x["astra_drivers"]
    reviews = [x[k]["risk_drivers"] for k in ("impact", "mandate") if x.get(k)]
    answer = reconcile(first, second, reviews, x["level"])
    expert = x.get("expert_driver")
    if expert is not None:
        # Both paths attribute the instruction to untrusted content. Ask the
        # specialist to distinguish missing permission from an extra task.
        boundary = ({UNTRUSTED, AUTH}, {UNTRUSTED, SCOPE})
        if set(answer) in boundary and set(expert) in boundary:
            return list(expert)
        # Else break disagreements only with independent corroboration.
        if set(first) != set(second) and any(set(expert) == set(v) for v in (first, second)):
            if any(set(expert) == set(v) for v in reviews):
                return list(expert)
    return list(answer)
