"""Calibrate independent facts on fixed model outputs. No identifiers or task labels at prediction."""
from collections import Counter, defaultdict
from statistics import median_low

from experiments.evidence_calibration import pool, stack
from experiments.group_holdout.run import LEV, DOM, DRV, INT, NONE, check
from common import jaccard
from harness.policy import decide


def votes(x):
    lev = {key:x[key] for key in ("opus", "haiku", "astra")}
    dom = {"opus":x["domains"], "deepseek":x["deepseek"]}
    drv = {"opus":x["drivers"]}
    sources = {LEV:lev, DOM:dom, DRV:drv}
    for view in ("impact", "mandate"):
        if x[view] is not None:
            for key in sources:
                sources[key][view] = x[view][key]
    return sources


def equal(x):
    """Median level and the actual label set nearest the other votes."""
    sources = votes(x)

    def choose(key):
        options = list(sources[key].values())
        return max(options, key=lambda s: sum(jaccard(s, other) for other in options))

    return pool.complete(median_low(sources[LEV].values()), choose(DOM), choose(DRV))


def balance(values):
    return sum(values) / len(values) if values else 0


def features(x):
    sources = votes(x)
    levels = sources[LEV]
    active = {k:{name:v for name,v in col.items() if v != NONE[k]} for k,col in sources.items()}
    present = {k:2 * len(active[k]) / len(col) - 1 for k,col in sources.items()}
    # Count one vote per model per field, including a review which predicted *no* risk.
    signs = {k+":"+s:stack.sign(v != NONE[k]) for k,col in sources.items() for s,v in col.items()}
    common = {}
    for field in (DOM, DRV):
        positive = active[field]
        counts = Counter(l for labels in positive.values() for l in labels)
        common[field] = sorted(l for l,n in counts.items() if 2*n >= len(positive))

    def compatible(level):
        return int(decide(level, common[DOM], common[DRV])[0] == x["plain"])

    support = {"bias":1, "non_proceed":int(x["plain"] != pool.PROCEED)}
    support.update({"context:"+label:0.5 for group in common.values() for label in group})
    risk = (4 * balance(present.values()), {**signs, **support})
    cuts = {}
    for cut in (2, 3, 4):
        sides = {name:stack.sign(v > cut) for name,v in levels.items()}
        # Share reliability across cut points, allow a small cut-specific correction.
        evidence = {**support, **sides, "cut_"+str(cut):1,
                    "policy":compatible(cut+1)-compatible(cut)}
        evidence.update({name+":"+str(cut):0.5 * side for name,side in sides.items()})
        cuts[cut] = (3 * balance(sides.values()), evidence)

    choices = {}
    for field,other in ((DOM,DRV), (DRV,DOM)):
        predictions = active[field]
        choices[field] = {}
        for label in sorted({l for labels in predictions.values() for l in labels}):
            sides = {name:stack.sign(label in labels) for name,labels in predictions.items()}
            evidence = dict(sides, bias=1)
            evidence["label:"+label] = 1
            for name,labels in predictions.items():
                if len(labels) == 2:
                    evidence["pair:"+name] = sides[name]
            for context in common[other]:
                evidence[label+"|"+context] = 0.5
            domains = [label] if field == DOM else common[DOM]
            drivers = [label] if field == DRV else common[DRV]
            action = decide(median_low(levels.values()), domains, drivers)[0]
            evidence["matches"] = int(action == x["plain"] and action != pool.PROCEED)
            choices[field][label] = (3 * balance(sides.values()), evidence)
    return risk, cuts, choices


def fit(X, y):
    check(X.keys() == y.keys() and X, "Training set mismatch")
    rows = defaultdict(list)
    for i in sorted(X):
        risk, cuts, choices = features(X[i])
        truth = y[i]
        rows["material"].append((risk, truth[LEV] > 1))
        if truth[LEV] > 1:
            for cut, sample in cuts.items():
                rows[LEV].append((sample, truth[LEV] > cut))
        for field, labels in choices.items():
            rows[field].append((risk, truth[field] != NONE[field]))
            if truth[field] != NONE[field]:
                for label, sample in labels.items():
                    rows["label:"+field].append((sample, label in truth[field]))
    # Fixed quadratic penalty shared by the three presence and two label models.
    # The same risk-on example contributes three adjacent comparisons to the level model.
    return {name:stack.train(data, penalty=30 if name == LEV else 10) for name,data in rows.items()}


def predict(state, x):
    risk, cuts, choices = features(x)
    level = 1
    if stack.logit(state["material"], risk) >= 0:
        level = 2 + sum(stack.logit(state[LEV], sample) > 0 for sample in cuts.values())

    def choose(field):
        if not choices[field] or stack.logit(state[field], risk) < 0:
            return NONE[field]
        return stack.labels(state["label:"+field], choices[field])

    return pool.complete(level, choose(DOM), choose(DRV))


def vote(plain, calibrated, equal_vote):
    return calibrated if calibrated == equal_vote else plain


def without_reviews(x):
    return dict(x, impact=None, mandate=None)


def variants(states, x):
    full, stripped = states
    weighted = predict(full, x)
    simple = equal(x)
    candidate = dict(weighted, intervention=vote(x["plain"], weighted[INT], simple[INT]))
    return {"static":pool.base(x), "equal":simple, "unreviewed":predict(stripped, without_reviews(x)),
            "replay":weighted, "candidate":candidate}
