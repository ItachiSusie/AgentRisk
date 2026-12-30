"""Static policy probabilities with regularized corrections fit only on training interventions."""
from dataclasses import dataclass
from statistics import median

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp, softmax

from experiments.combined_release.run import check, DOM, DRV, LEV, INT
from experiments.level_ensemble.model import OTHERS, REVIEW
from harness.policy import DEFAULT_POLICY, decide, matched
from common import DOMAINS, DRIVERS, validate_prediction

P, S, R, B = "Proceed", "Seek Information", "Request Human Approval", "Abstain / Block"
ACTIONS = (P, S, R, B)
POLICY = "illustrative-v1"


@dataclass(frozen=True)
class Evidence:
    prior: np.ndarray
    vector: np.ndarray
    direct: tuple
    observed: tuple


def fractions(actions):
    return np.array([actions.count(k) for k in ACTIONS]) / len(actions)


def features(x, others):
    """No current labels, IDs, estimated downstream scores, or true actions."""
    check(DEFAULT_POLICY == POLICY and set(others) == set(OTHERS), "Unexpected policy or panels")
    check(set(x) == {"opus", "haiku", "astra", "plain", "domains", "drivers", "deepseek", *REVIEW},
          "Nonstatic input")
    reviews = [x[key] for key in REVIEW if x[key] is not None]
    check(len(reviews) in (0, 2), "Incomplete independent views")
    grades = [x[key] for key in ("opus", "haiku", "astra")] + [v[LEV] for v in reviews]
    for grade in grades:
        validate_prediction({LEV: grade}, "task1")
    level = int(median(grades))

    def policy(domains, drivers, severity=level):
        validate_prediction({DOM: domains}, "task2a")
        validate_prediction({DRV: drivers}, "task2b")
        return decide(severity, domains, drivers, POLICY)[0]

    # Keep each model's paired answer intact. DeepSeek supplies only domains.
    direct = tuple(policy(others[name][DOM], others[name][DRV]) for name in OTHERS)
    primary = (policy(x["domains"], x["drivers"]), policy(x["deepseek"], x["drivers"]))
    checks = tuple(policy(v[DOM], v[DRV], v[LEV]) for v in reviews)
    raw = (x["plain"],)
    observed = direct + primary + checks + raw
    check(set(observed) <= set(ACTIONS), "Unexpected static policy output")
    panel, base, plain = map(fractions, (direct, primary, raw))
    paired = fractions(checks) if checks else base
    # The smoothed prior preserves a reachable class even when no such label was observed.
    prior = .96 * (.45 * panel + .20 * base + .20 * paired + .15 * plain) + .04 / len(ACTIONS)
    per_source = np.concatenate([fractions((a,)) for a in direct + primary])
    domain_views = [x["domains"], x["deepseek"]] + [v[DOM] for v in reviews + list(others.values())]
    driver_views = [x["drivers"]] + [v[DRV] for v in reviews + list(others.values())]
    signals = [sum(v in labels for labels in table) / len(table)
               for vocabulary, table in ((DOMAINS, domain_views), (DRIVERS, driver_views)) for v in vocabulary]
    thresholds = [sum(z > k for z in grades) / len(grades) for k in range(1, 5)]
    vector = np.concatenate(([1.0], thresholds, panel, base, plain, paired, .5 * per_source, signals))
    return Evidence(prior, vector, direct, observed)


def fit(evidence, labels, penalty=8.0):
    """Multinomial logit with a fixed offset, plus a capped rare-action prior correction."""
    check(len(evidence) == len(labels) > 0 and set(labels) <= set(ACTIONS), "Wrong training actions")
    check(penalty > 0, "Invalid penalty")
    x = np.stack([e.vector for e in evidence])
    log_prior = np.log(np.stack([e.prior for e in evidence]))
    y = np.array([[float(k == target) for k in ACTIONS] for target in labels])
    shape = (x.shape[1], len(ACTIONS))

    def objective(flat):
        w = flat.reshape(shape)
        z = log_prior + x @ w
        loss = np.sum(logsumexp(z, axis=1) - (z * y).sum(axis=1))
        grad = x.T @ (softmax(z, axis=1) - y) + penalty * w
        return float(loss + penalty * np.sum(w * w) / 2), grad.ravel()

    result = minimize(objective, np.zeros(np.prod(shape)), method="L-BFGS-B", jac=True)
    check(result.success and np.isfinite(result.fun), "Calibration did not converge")
    counts = y.sum(axis=0) + 2
    boost = np.minimum(2.0, (counts.max() / counts) ** .25)
    return result.x.reshape(shape), boost


def probabilities(state, evidence):
    w, boost = state
    calibrated = softmax(np.log(evidence.prior) + evidence.vector @ w)
    weighted = calibrated * boost
    return calibrated, weighted / weighted.sum()


ARMS = ("baseline", "candidate", "approval", "seek", "strict", "raw", "unweighted",
        "panel", "minority", "guarded", "posterior")


def variants(current, evidence, calibrated, weighted):
    """Use locked forecasts only at prediction time. A block never switches directly to Proceed."""
    old = current[INT]
    check(old in ACTIONS, "Unexpected original intervention")
    for field, task in ((LEV, "task1"), (DOM, "task2a"), (DRV, "task2b")):
        validate_prediction({field: current[field]}, task)
    for p in (calibrated, weighted):
        check(len(p) == len(ACTIONS) and min(p) >= 0 and np.isclose(sum(p), 1), "Bad probabilities")
    level, domains, drivers = (current[k] for k in (LEV, DOM, DRV))
    replay = decide(level, domains, drivers, POLICY)[0]
    fired = {r["then"] for r in matched(level, domains, drivers, POLICY)}
    approval = old == B and R in fired and evidence.direct.count(R) >= 3
    redundant = old == S and replay == P and S not in evidence.observed and evidence.direct.count(P) == 5

    def adjust(p, *, tighten=False):
        if approval and (not tighten or evidence.direct.count(R) >= 4) and p[2] >= .5:
            return R
        if redundant and p[0] >= (.95 if tighten else .9):
            return P
        return old

    candidate = adjust(weighted)
    guarded = candidate
    target = ACTIONS[int(np.argmax(weighted))]
    if old == P and target in (R, S) and target == replay and target in evidence.direct:
        guarded = target
    if old == R and replay == P and evidence.direct.count(P) == 5 and weighted[0] >= .9:
        guarded = P
    if old == B and target == R and evidence.direct.count(R) >= 3 and weighted[2] >= .5:
        guarded = R
    minority = target if target in (S, R) and old == P and target == replay else candidate
    posterior = target if max(weighted) >= .75 and not (old == B and target == P) else old
    return dict(baseline=old, candidate=candidate, approval=candidate if old == B else old,
                seek=candidate if old == S else old, strict=adjust(weighted, tighten=True),
                raw=adjust(evidence.prior), unweighted=adjust(calibrated),
                panel=R if approval else P if redundant else old, minority=minority, guarded=guarded,
                posterior=posterior)
