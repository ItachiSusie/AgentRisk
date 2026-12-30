"""Reconcile complementary policy evidence. No example IDs, references or fitting."""
from collections import Counter
from itertools import product

from experiments.fixed_level.routing import route_action
from harness.policy import decide

P, B = "Proceed", "Abstain / Block"
R, S = "Request Human Approval", "Seek Information"
F = "Financial / Assets"
G = "Insufficient Grounding / Uncertainty"
DOM, DRV, INT = "risk_domains", "risk_drivers", "intervention"


def sources(x, static=False):
    """Retain classifier outputs as sets. All review prompts use Astra."""
    pairs = [("opus", x["domain_z"], x["driver_z"]),
             ("deepseek", x["ds_z"], []),
             ("astra", x["expert_domain"] or [], x["expert_driver"] or [])]
    for view in ("impact", "mandate"):
        if x[view] and (not static or x["static_views"]):
            pairs.append(("astra", x[view][DOM], x[view][DRV]))
    if not static:
        pairs.extend([("opus", x["domains"], x["drivers"]),
                      ("deepseek", x["deepseek"], []),
                      ("astra", x["astra_domains"], x["astra_drivers"])])
    return pairs


def support(pairs, column):
    """Count a fact once per model family regardless of repeated prompt variants."""
    return Counter(label for label, model in {(label, row[0]) for row in pairs for label in row[column]})


def cross(level, pairs, prior, threshold, approve=False):
    """Add a pause only where the rule actually fires. Never release an intervention."""
    if prior != P or level == 1:
        return prior
    domain, driver = support(pairs, 1), support(pairs, 2)
    agreed_d = {v for v, n in domain.items() if n >= 2}
    agreed_r = {v for v, n in driver.items() if n >= 2}
    consensus = decide(level, agreed_d, agreed_r)[0]
    if approve and consensus == R:
        return R
    if consensus in (B, R) or not (domain[F] and driver[G]):
        return prior
    if min(2, domain[F]) + min(2, driver[G]) < threshold:
        return prior
    # At level 4/5, financial approval ordinarily outranks seeking information.
    outcome = decide(level, agreed_d | {F}, agreed_r | {G})[0]
    return outcome if outcome == S else prior


def combine(level, pairs, prior, guarded):
    """Allow predictions over domains and drivers to originate from separate prompts."""
    if guarded and prior != P:
        return prior
    votes = Counter(decide(level, d, r)[0] for d, r in
                    product([v[1] for v in pairs if v[1]], [v[2] for v in pairs if v[2]]))
    if not votes:
        return prior
    winner, n = votes.most_common(1)[0]
    threshold = 0.6 if guarded else 0.5
    if n > threshold * sum(votes.values()):
        return winner
    return prior


def predict(x):
    plain = x["plain"]
    level = x["level"]
    judge = route_action(x, x["domains"], x["drivers"])
    rows = sources(x)
    return {
        "base": plain, "judge": judge,
        "replay": decide(level, x["domains"], x["drivers"])[0],
        "strong": decide(level, x["gated"], x["drivers"])[0],
        "static": cross(level, sources(x, static=True), plain, 3),
        "strict": cross(level, rows, judge, 4),
        "candidate": cross(level, rows, judge, 3),
        "loose": cross(level, rows, judge, 2),
        "rare": cross(level, rows, judge, 3, approve=True),
        "product": combine(level, rows, plain, guarded=False),
        "protected": combine(level, rows, judge, guarded=True),
    }
