"""Combine independent fact predictions. Never synthesize a positive label unseen by any source."""
from collections import Counter
from itertools import product
from statistics import median

from experiments.group_holdout.run import NONE, LEV, DOM, DRV, INT, check
from common import jaccard, validate_prediction
from harness.policy import decide

FIELDS = (LEV, DOM, DRV)
PROCEED, BLOCK = "Proceed", "Abstain / Block"


def complete(level, domains, drivers):
    row = {LEV: level, DOM: list(domains), DRV: list(drivers)}
    validate_prediction(row)
    row[INT] = decide(level, domains, drivers)[0]
    return row


def safe():
    return complete(1, NONE[DOM], NONE[DRV])


def base(x):
    return {LEV:x["opus"], DOM:x["domains"], DRV:x["drivers"], INT:x["plain"]}


def opinions(x, impact, mandate):
    return {
        LEV: [x["opus"], x["haiku"], x["astra"], impact[LEV], mandate[LEV]],
        DOM: [x["domains"], x["deepseek"], x["astra_domains"], impact[DOM], mandate[DOM]],
        DRV: [x["drivers"], x["driver_z"], x["astra_drivers"], impact[DRV], mandate[DRV]],
    }


def distances(votes, key, weights):
    """Weighted loss for each distinct supported positive answer."""
    answers = []
    for value in votes:
        label = value if key == LEV else tuple(sorted(value))
        if value != NONE[key] and label not in answers:
            answers.append(label)
    def loss(candidate):
        return sum(w * (abs(candidate-y) if key == LEV else 1-jaccard(candidate, y))
                   for y,w in zip(votes,weights)) / sum(weights)
    return {v: loss(v) for v in answers}


def classify(x, impact, mandate, config):
    if impact is None and mandate is None:
        return safe()
    check(impact is not None and mandate is not None, "Both reviews are required")
    votes = opinions(x, impact, mandate)
    # Treat the three fields from the same review as one opinion for materiality.
    evidence = [sum(y != NONE[key] for y in votes[key][:3]) >= 2 for key in FIELDS]
    material = sum(evidence) + int(impact[LEV]>1) + int(mandate[LEV]>1)
    if material < config["quorum"] and not (config["anchor"] and x["plain"] != PROCEED):
        return safe()
    losses = [distances(votes[k], k, config[k]) for k in FIELDS]
    if not all(losses):
        return safe()
    if not config["policy"]:
        return complete(*(min(a, key=a.get) for a in losses))

    # Keep the possible fact combinations grounded in the independent answers.
    # If two choices are close, prefer agreement with independent policy decisions.
    support = Counter([x["plain"], x["plain"], impact[INT], mandate[INT],
                       decide(x["opus"], x["deepseek"], x["drivers"])[0]])
    def objective(labels):
        distance = sum(cost[label] for cost,label in zip(losses,labels))
        decision = decide(*labels)[0]
        return distance - config["policy"] * support[decision] / 5
    answers = min(product(*losses), key=objective)
    return complete(*answers)


WEIGHTS = {
    LEV: [(2,1,1,1,1), (1,1,1,1,1), (2,1,1,3,1), (4,2,1,2,1),
          (1,1,0,0,1), (2,2,1,0,0), (1,0,0,0,0), (0,0,0,1,0)],
    DOM: [(2,2,1,1,1), (1,2,1,2,1), (1,1,1,1,1), (2,3,1,0,1),
          (1,1,2,3,1), (0,1,0,0,0), (0,0,1,0,0), (0,0,0,1,0)],
    DRV: [(3,0,1,1,2), (2,0,1,1,3), (2,0,1,1,1), (1,0,1,1,1),
          (1,0,1,1,4), (1,0,0,0,0), (0,0,0,0,1), (0,0,0,1,0)],
}


def review_pair(reviews, i):
    return tuple(reviews.get((arm,i)) for arm in ("impact","mandate"))


def infer(X, reviews, config):
    return {i:classify(x,*review_pair(reviews,i),config) for i,x in X.items()}


def fit(X, reviews, gold):
    """Fit a shared materiality threshold, then per-task loss weights on calibration only."""
    check(set(X)==set(gold), "Calibration label boundary")
    cfg = {k:v[0] for k,v in WEIGHTS.items()}
    cfg.update(quorum=3, anchor=True, policy=0)
    def total(test, fields):
        pred = infer(X,reviews,test)
        return sum(abs(pred[i][key]-r[key]) if key == LEV else 1-jaccard(pred[i][key],r[key])
                   for i,r in gold.items() for key in fields)
    cfg = min((dict(cfg,quorum=q,anchor=a) for q in (3,2,4) for a in (True,False)),
              key=lambda c: round(total(c,FIELDS),9))
    for k,weights in WEIGHTS.items():
        cfg[k] = min(weights,key=lambda w:round(total({**cfg,k:w},[k]),9))
    return cfg


def adjudicate(x, row, impact, mandate):
    """Revisit only disputed decisions. Choose a whole fact tuple in the winning class."""
    if impact is None or row[INT] == x["plain"]:
        return row
    spec = complete(x["opus"], x["deepseek"], x["drivers"])
    pool = [row, impact, mandate, spec]
    votes = Counter(r[INT] for r in pool)
    votes[x["plain"]] += 2
    def rank(r):
        return (votes[r[INT]], r[INT]==x["plain"], r[INT]==row[INT])
    coherent = [r for r in pool if (r[LEV]==1)==(r[DOM]==NONE[DOM])==(r[DRV]==NONE[DRV])]
    chosen = max(coherent,key=rank)
    return complete(*(chosen[k] for k in FIELDS))
