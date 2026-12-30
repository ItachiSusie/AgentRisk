"""Strictly static fitting. The incumbent is visible only at decision time."""
import numpy as np
from sklearn.linear_model import LogisticRegression

from experiments.domain_lab.model import DOMAINS, MEMBERS, SETS, UTILITY, SAFE, indicators

FAMILY = ("opus", "deepseek", "astra", "astra", "astra", "opus", "astra")
N = len(DOMAINS)


def neighbors(kernel, groups, labels, fit, query):
    """Hide the entire scenario also for in-sample training features."""
    train = np.array([indicators(labels[i]) for i in fit])
    answer = {}
    for i in query:
        valid = [j for j, k in enumerate(fit) if groups[k] != groups[i]]
        if not valid:
            raise ValueError("No unrelated neighbor")
        ranked = sorted(valid, key=lambda j: -kernel[i, fit[j]])[:12]
        weights = np.array([.84 ** rank for rank in range(len(ranked))])
        answer[i] = np.average(train[ranked], axis=0, weights=weights)
    return answer


def design(views, local, mode):
    # An unrequested specialist is different from a specialist denying a label.
    use = views[:5] if mode == "original" else views
    support = np.array([indicators(v) for v in use])
    negative = np.array([int(bool(v)) for v in use])[:, None] - support
    single = np.array([indicators(v) if len(v) == 1 else np.zeros(N) for v in use])
    bias = np.eye(N)
    blocks = [support.T, negative.T, .55 * single.T, .9 * bias,
              .65 * bias * support.mean(axis=0)[:, None],
              .65 * bias * negative.mean(axis=0)[:, None]]
    for vote in support:
        blocks.append(.55 * bias * vote[:, None])
    if mode != "no-text":
        blocks.append(2.5 * local[:, None])
    return np.column_stack(blocks)


def fit_model(views, local, labels, ids, mode):
    x = np.vstack([design(views[i], local[i], mode) for i in ids])
    y = np.concatenate([indicators(labels[i]) for i in ids])
    return LogisticRegression(C=.85, max_iter=500, tol=1e-8).fit(x, y)


def expected(logits):
    """Condition Bernoulli odds on valid sets, then integrate exact Jaccard."""
    z = MEMBERS @ logits
    p = np.exp(z - z.max())
    return UTILITY @ (p / p.sum())


def families(views, label):
    return {f for f, labels in zip(FAMILY, views) if label in labels}


def permitted(old, new, level, views, local):
    if SAFE in new and level != 1:
        return False
    if SAFE in old and level == 1:
        return False
    return all(len(families(views, d)) >= 2 or
               (d != SAFE and d in views[5] and local[DOMAINS.index(d)] >= .4)
               for d in new - old)


def guard(old, utility, level, views, local):
    best = int(np.argmax(utility))
    alt = SETS[best]
    if utility[best] - utility[SETS.index(old)] < .12 or not permitted(old, alt, level, views, local):
        return old
    return alt


def legacy(old, level, views, broad):
    """An exact, nested extension with support outside the Opus family."""
    offer = frozenset(views[5])
    if SAFE in offer or not (old < offer or SAFE in old and level > 1):
        return old
    diff = offer - old
    if not broad and not diff <= {DOMAINS[1], DOMAINS[3]}:
        return old
    return offer if all(len(families(views, d)) >= 2 for d in diff) else old


def predictions(models, views, local, current, level):
    old = frozenset(current)
    scores = {k: expected(model.decision_function(design(views, local, k))) for k, model in models.items()}
    guarded = {k: guard(old, v, level, views, local) for k, v in scores.items()}
    new = guarded["candidate"]
    exact = {family for family, v in zip(FAMILY, views) if new == frozenset(v)}
    extension = old < new or SAFE in old
    return {**guarded, "free": SETS[int(np.argmax(scores["candidate"]))],
            "add": new if extension else old, "correct": old if extension else new,
            "exact": new if len(exact) >= 2 else old,
            "finance": legacy(old, level, views, False), "broad": legacy(old, level, views, True)}
