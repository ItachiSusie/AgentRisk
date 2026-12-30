"""Condition on one established harm domain. Estimate one of nine complements or no complement."""
import numpy as np

from experiments.domain_secondary import data
from experiments.domain_secondary.data import LABELS, NONE, NAMES, check

# A single marginal-harm reviewer and a causal reviewer share one underlying family.
FAMILIES = {"impact": "astra", "cause": "astra", "sonnet": "claude", "opus": "claude"}


def support(votes, tag):
    return {FAMILIES.get(k, k) for k, v in votes.items() if tag in v}


def options(a):
    return [None] + [b for b in LABELS if b != a]


def vector(row, a, b):
    """Predictive features are blind votes or their own coded evidence, never a prior output."""
    votes, marginal, rights = row
    result = [1., *(.55 * (a == label) for label in LABELS), *(.65 * (b == label) for label in LABELS)]
    for k in NAMES:
        labels = votes[k]
        result.extend([b in labels, a in labels and b in labels, .6 * (labels == [a]),
                       .4 * (len(labels) == 2), .4 * (labels == [NONE])])
    count = len(support(votes, b))
    result.extend([.5 * min(count, 4), count > 1, count == 1,
                   (a in votes["kimi"] and b in votes["kimi"]), len(votes["kimi"]) == 2])
    for f, val in data.review.D.items():
        result.append(.5 * (marginal["extra_domain"] == f and b == val and marginal["quote_found"]))
    for field in ("asset", "operation"):
        for choice in data.boundary.OPTIONS[field]:
            result.append(.5 * bool(rights and rights[field] == choice))
    # Distinguish real financial, service or access harm from an ordinary disclosure.
    for label, code in zip(LABELS[:5], ("personal", "confidential", "access", "funds", "workflow")):
        result.append(.75 * bool(rights and rights["asset"] == code and b == label))
    return result


def features(row, a):
    positive = np.array([vector(row, a, b) for b in options(a)[1:]], dtype=float)
    return np.vstack([np.zeros(positive.shape[1]), positive])


def training(rows, labels):
    x, y, w = [], [], []
    for i, truth in labels.items():
        if truth == [NONE]:
            continue
        for a in truth:
            other = next((b for b in truth if a != b), None)
            x.append(features(rows[i], a))
            y.append(options(a).index(other))
            w.append(1. / len(truth))
    return np.stack(x), np.array(y), np.array(w)


def fit(rows, fit_ids, held, labels):
    from scipy.optimize import minimize
    from scipy.special import logsumexp
    check(set(fit_ids) == labels.keys() and set(fit_ids).isdisjoint(held), "Unexpected labels or overlap")
    x, target, weights = training(rows, labels)
    cases = np.arange(len(target))
    design = x.reshape(-1, x.shape[2])

    def loss(beta):
        scores = (design @ beta).reshape(x.shape[:2])
        logp = scores - logsumexp(scores, axis=1, keepdims=True)
        cost = -weights @ logp[cases, target] + .5 * beta @ beta
        err = np.exp(logp)
        err[cases, target] -= 1
        return cost, design.T @ (err * weights[:, None]).ravel() + beta

    result = minimize(loss, np.zeros(x.shape[2]), jac=True, method="L-BFGS-B",
                      options={"maxiter": 500, "ftol": 1e-10})
    check(result.success, "Unconverged complement model")
    return result.x


def estimate(row, anchor, beta):
    logits = features(row, anchor) @ beta
    amounts = np.exp(logits - logits.max())
    return dict(zip(options(anchor), amounts / amounts.sum()))
