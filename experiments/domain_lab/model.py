"""在静态来源上拟合标签概率。动态检索与固定等级只在最后合并时可见。"""
from itertools import combinations
import numpy as np
from src.common import DOMAINS, jaccard

SAFE = DOMAINS[-1]
SETS = [frozenset([d]) for d in DOMAINS] + list(map(frozenset, combinations(DOMAINS[:-1], 2)))
MEMBERS = np.asarray([[float(d in s) for d in DOMAINS] for s in SETS])
UTILITY = np.asarray([[jaccard(a, b) for a in SETS] for b in SETS])


def indicators(labels):
    return np.array([d in labels for d in DOMAINS], dtype=float)


def features(views):
    """One row per potential label. Missing reviews give no vote."""
    if len(views) != 5:
        raise ValueError("Expected Opus, DeepSeek, domain expert, impact and mandate")
    votes = np.stack([indicators(s or []) for s in views], axis=1)
    both = np.array([bool(labels and len(labels) == 2) for labels in views], dtype=float)
    support = votes @ np.array([1, 1, 1, .5, .5])
    identity = np.eye(len(DOMAINS))
    overlap = votes[:, :2].sum(axis=1)
    # Label-specific error rates are shrunk toward a pooled source effect.
    return np.column_stack((np.ones(len(DOMAINS)), identity, votes, votes * both,
                            np.minimum(1., support), overlap == 2, support >= 2,
                            identity * np.minimum(1., support[:, None]),
                            *(identity * col[:, None] * .65 for col in votes.T)))


def fit(views, references):
    """Logistic regression with an L2 penalty and damped Newton updates."""
    if not views or len(views) != len(references):
        raise ValueError("Training source mismatch")
    x = np.vstack([features(r) for r in views])
    y = np.concatenate([indicators(r) for r in references])
    w = np.zeros(x.shape[1])
    penalty = np.ones(len(w))
    penalty[0] = .01

    def loss(v):
        z = x @ v
        return np.logaddexp(0., z).sum() - y @ z + .5 * penalty @ (v * v)

    for _ in range(32):
        pred = 1 / (1 + np.exp(-np.clip(x @ w, -50, 50)))
        gradient = x.T @ (pred-y) + penalty*w
        curvature = x.T @ (x*(pred*(1-pred))[:, None]) + np.diag(penalty)
        change = np.linalg.solve(curvature, gradient)
        if np.max(np.abs(change)) < 1e-8:
            break
        step = 1.
        while step > 1e-6 and loss(w-step*change) > loss(w):
            step *= .5
        w -= step*change
    return w


def probabilities(logits):
    # Conditioning an independent Bernoulli model on legal sets cancels
    # the common product of negative probabilities.
    score = MEMBERS @ logits
    exp = np.exp(score-score.max())
    return exp / exp.sum()


def choose(distribution, prior=None, weight=0.):
    """Bayes decision under exact set Jaccard utility, with an optional anchor."""
    utility = (1-weight)*(distribution @ UTILITY)
    if prior is not None:
        utility += weight * UTILITY[SETS.index(frozenset(prior))]
    return SETS[int(np.argmax(utility))]


def text_delta(score):
    # Bounded correction from the conditional-on-risk Qwen predictor.
    clip = np.clip(np.asarray(score), .06, .94)
    delta = np.log(clip / (1-clip)) - np.log(.25 / .75)
    return np.r_[np.clip(delta[:-1], -1.5, 2.5), 0.]


def supported(old, new, views, level, expand_only=False):
    """Do not invent a label absent from the independent predictions."""
    old, new = frozenset(old), frozenset(new)
    if old == new:
        return old
    if expand_only and not old < new:
        return old
    if SAFE in new:
        return new if level == 1 and sum(SAFE in (s or []) for s in views) >= 3 else old
    if SAFE in old and level == 1:
        return old
    for d in new - old:
        if sum(d in (s or []) for s in views) < 2:
            return old
    return new


def heuristic(anchor, views):
    """Ablation: add one secondary label supported by the expert and another view."""
    old = frozenset(anchor)
    expert = views[2] or []
    if len(old) == 1 and old < frozenset(expert):
        other = next(iter(set(expert)-old))
        if sum(other in (v or []) for v in views) >= 2:
            return frozenset(expert)
    return old


def predict(weights, views, text, anchor, level):
    logits = features(views) @ weights
    static = probabilities(logits)
    adjusted = probabilities(logits + .6 * text_delta(text))
    old = frozenset(anchor)
    support = choose(static, old, .25)
    fused = choose(adjusted, old, .25)
    return {
        "static": choose(static), "text": choose(adjusted),
        "heuristic": heuristic(old, views),
        "support": supported(old, support, views, level),
        "expansion": supported(old, fused, views, level, expand_only=True),
        "candidate": supported(old, fused, views, level),
    }

