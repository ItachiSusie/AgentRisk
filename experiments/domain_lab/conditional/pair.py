"""Estimate the second label, conditional on a primary domain. No fitted level enters training."""
import numpy as np

from experiments.domain_lab.model import DOMAINS, SAFE, indicators


def options(primary):
    return [None]+[d for d in DOMAINS[:-1] if d!=primary]


def design(primary, views):
    # Compare "no other domain" with every feasible companion of the primary.
    choices = options(primary)
    ident = np.eye(len(DOMAINS))
    target = ident[[DOMAINS.index(c or SAFE) for c in choices]]
    interaction = np.zeros((len(choices), len(DOMAINS),len(DOMAINS)))
    interaction[:, DOMAINS.index(primary), :] = target
    votes = np.zeros((len(choices),len(views)))
    pairs = np.zeros_like(votes)
    for j, view in enumerate(views):
        if not view or SAFE in view:
            continue
        for i, c in enumerate(choices):
            votes[i,j] = c in view if c else set(view)=={primary}
            pairs[i,j] = votes[i,j]*(primary in view)
    hit = (votes.sum(axis=1)>0).astype(float)
    return np.column_stack((target, interaction.reshape(len(choices),-1)*.7, votes, pairs, hit,
                            hit[:,None]*target, *(target*col[:,None]*.65 for col in votes.T)))


def fit(views, labels):
    """Each training ID contributes total mass one, including double-labelled cases."""
    rows, y, weight = [], [], []
    for i, tags in labels.items():
        if SAFE in tags:
            continue
        for primary in tags:
            other = next(iter(set(tags)-{primary}),None)
            rows.append(design(primary,views[i]))
            y.append(options(primary).index(other))
            weight.append(1./len(tags))
    if not rows:
        raise ValueError("Need at least one training risk")
    x = np.stack(rows)
    w = np.asarray(weight)
    obs = np.arange(len(w))
    target = (w[:,None]*x[obs,y]).sum(axis=0)

    def objective(beta):
        score = x @ beta
        peak = score.max(axis=1)
        exp = np.exp(score-peak[:,None])
        total = exp.sum(axis=1)
        p = exp / total[:,None]
        loss = w @ (np.log(total)+peak) - target@beta + .5*(beta@beta)
        grad = (p[:,:,None]*x*w[:,None,None]).sum(axis=(0,1)) - target + beta
        return loss, grad

    # Deterministic BFGS, full-batch with Armijo line search.
    n = x.shape[-1]
    beta = np.zeros(n)
    inverse = np.eye(n)
    old, grad = objective(beta)
    for _ in range(100):
        if np.linalg.norm(grad)<1e-6:
            break
        step = -(inverse @ grad)
        for _ in range(40):
            value, update = objective(beta+step)
            if value <= old + 1e-4*(grad@step):
                break
            step *= .5
        else:
            raise RuntimeError("Loss did not decrease")
        gap = update-grad
        if gap@step > 1e-14:
            frac = 1 / (gap@step)
            correction = np.eye(n)-frac*np.outer(step,gap)
            inverse = correction @ inverse @ correction.T + frac*np.outer(step,step)
        beta, old, grad = beta+step, value, update
    if np.linalg.norm(grad)>1e-5:
        raise RuntimeError("Conditional fit did not converge")
    return beta


def consensus(static, retrieved, level):
    # Treat the related impact/mandate reviews as one vote in total.
    weights = (1.,1.,1.,.5,.5)
    votes = sum(w*indicators(v or []) for w,v in zip(weights,static))
    if retrieved:
        votes += sum(w*indicators(v or []) for w,v in zip((2.,2.,1.),retrieved))
    safe = votes[-1]
    labels = sorted(DOMAINS[:-1], key=lambda d:-votes[DOMAINS.index(d)])
    best = votes[DOMAINS.index(labels[0])]
    if not best or (best <= safe and not (level and level>1 and best>=1.5)):
        return [SAFE]
    if level==1 and best<safe+1.:
        return [SAFE]
    second = votes[DOMAINS.index(labels[1])]
    return labels[:2] if second>.5*best and second>=2 else labels[:1]


def posterior(beta, primary, static, retrieved=None):
    features = design(primary, static)
    if retrieved:
        # Transfer reliability from static sources to predictions made by the same models
        # given examples. No training of a second stage on cross-fold demo predictions.
        together = design(primary,[*retrieved[:2], *static[2:]])
        features = (features+2*together)/3.
    scores = features @ beta
    exp = np.exp(scores-scores.max())
    return exp / exp.sum()


def optimal(primary, p):
    # If primary is correct, expected Jaccard(single)=.5 + .5*p0.
    # For pair j, E[J] = 1/3 + p0/6 + 2*p_j/3.
    k = 1+int(np.argmax(p[1:]))
    if p[k] > .25+.5*p[0]:
        return [primary, options(primary)[k]]
    return [primary]


def estimate(beta, static, retrieved, level, anchor=None):
    first = anchor if anchor else consensus(static,retrieved,level)
    if SAFE in first or (anchor and len(anchor)==2):
        return first
    return optimal(first[0], posterior(beta,first[0],static,retrieved))


def omit_deepseek(x):
    return [x[0],None,*x[2:]]


def predict(full, partial, static, retrieved, level):
    op, ds, _ = retrieved
    voted = consensus(static,retrieved,level)
    return {
        "raw":ds,
        "recover":voted if SAFE in ds and level>1 else ds,
        "consensus":voted,
        "static":estimate(full,static,None,None),
        "no-ds":estimate(partial,omit_deepseek(static),omit_deepseek(retrieved),level),
        "no-level":estimate(full,static,retrieved,None),
        "expand":estimate(full,static,retrieved,level,anchor=op),
        "candidate":estimate(full,static,retrieved,level),
    }

