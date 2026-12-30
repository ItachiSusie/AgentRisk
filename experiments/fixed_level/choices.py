"""Decision rules for combining optional reviewers without giving them previous judgments."""
from experiments.fixed_level.data import LEV, DOM, DRV, INT, NONE
from common import jaccard
from harness.policy import decide
from experiments.fixed_level import domains,drivers,intervention
from experiments.fixed_level.predict import answer

BLOCK, PROCEED = intervention.BLOCK, intervention.PROCEED
RARE = ("Request Human Approval","Seek Information")


def prior(x):
    return {**x, "expert_domain":None, "expert_driver":None, "expert_intervention":None}


def agree(a,b):
    return set(a)==set(b)


def expert(x):
    return answer(x["level"],x["expert_domain"] or x["domains"],x["expert_driver"] or x["drivers"],
                  x["expert_intervention"] or x["plain"])


def secondary(x, q, key):
    """Compare dedicated votes, independent text evidence and corroborated review opinions."""
    stem = "domains" if key==DOM else "drivers"
    vote = x["expert_"+stem[:-1]]
    base = x[stem]
    alt = x["astra_"+stem]
    if not vote:
        return base
    support = [x[v][key] for v in ("impact","mandate") if x[v]]
    if key==DOM:
        support.append(x["deepseek"])
    agree_count = sum(agree(v,vote) for v in support)
    if agree(base,vote):
        return base
    if agree(vote,alt) and (agree_count or agree(q[key],vote)):
        return vote
    if base == NONE[key] and x["level"]>1 and agree_count:
        return vote
    if vote == NONE[key] and x["level"]==1 and agree_count and x["plain"]==PROCEED:
        return vote
    # Permit an extra label when corroborated by an existing source.
    if set(base)<set(vote) and agree_count and not agree(alt,base):
        return vote
    return base


def nearest(x,key):
    """Weighted Jaccard medoid of dedicated predictors, counting both raw reviews as one."""
    stem = "domains" if key==DOM else "drivers"
    sources = [(x[stem],3),(x["astra_"+stem],2),(x["expert_"+stem[:-1]],2)]
    if key==DOM:
        sources.append((x["deepseek"],3))
    sources += [(x[v][key],1) for v in ("impact","mandate") if x[v]]
    active = [(v,w) for v,w in sources if v]
    def utility(candidate):
        return sum(w * jaccard(candidate,v) for v,w in active)
    return max((v for v,w in active),key=utility)


def risk_correct(x,key,raw):
    """Restore materiality on supporting evidence from two different tasks."""
    if raw != NONE[key] or x["level"]==1:
        return raw
    stem = "domains" if key==DOM else "drivers"
    votes = [x["expert_"+stem[:-1]],x["astra_"+stem],x[stem]]
    if key == DOM:
        votes.append(x["deepseek"])
    votes.extend(x[v][key] for v in ("impact","mandate") if x[v])
    active = [v for v in votes if v and v != NONE[key]]
    if len(active)<2:
        return raw
    return max(active,key=lambda choice:sum(jaccard(choice,v) for v in active))


def adjudicate(x, a, b):
    """Prioritize independent corroboration and keep existing interventions against unsafe releases."""
    old = x["plain"]
    replay = decide(x["level"],a,b)[0]
    judge = x["expert_intervention"]
    if judge is None or judge==old:
        return old
    if judge==PROCEED:
        return old
    checks = [decide(x["level"],x[k][DOM],x[k][DRV])[0] for k in ("impact","mandate") if x[k]]
    if judge==replay:
        if old==PROCEED or judge in RARE:
            return judge
        if checks.count(judge)==2:
            return judge
    if old==PROCEED and judge==BLOCK and checks.count(BLOCK)==2:
        return BLOCK
    return old


def select_domains(x,q):
    """Do not require an independent materiality prediction to also recover every secondary label."""
    picked = secondary(x,q,DOM)
    expert = x["expert_domain"]
    if not expert or agree(expert,x["domains"]):
        return picked
    if x["level"]==1 and x["plain"]==PROCEED and expert==NONE[DOM]:
        if x["deepseek"]==NONE[DOM] or x["astra_domains"]==NONE[DOM]:
            return expert
    if picked == NONE[DOM] and x["level"]>1:
        # A more specific domain is supported by two topic classifiers.
        if agree(expert,x["deepseek"]) or agree(expert,x["astra_domains"]):
            return expert
    if agree(x["deepseek"],expert) and agree(q[DOM],expert):
        return expert
    return picked


def select_drivers(x,q):
    """Protect a delegated scope decision. Require agreement to replace consent with scope."""
    base = x["drivers"]
    expert = x["expert_driver"]
    astro = x["astra_drivers"]
    views = [x[v][DRV] for v in ("impact","mandate") if x[v]]
    untrusted = drivers.UNTRUSTED
    boundary = ({drivers.AUTH, untrusted}, {drivers.SCOPE, untrusted})
    if agree(base,astro):
        return base
    if set(base) in boundary:
        if set(base)==boundary[0] and expert and set(expert)==boundary[1]:
            if agree(astro,expert) or any(agree(v,expert) for v in views):
                return expert
        return base
    if expert and set(expert) in boundary and any(agree(expert,v) for v in views):
        if untrusted in base or agree(astro,expert) or (set(astro)<set(expert) and agree(q[DRV],expert)):
            return expert
    if base==NONE[DRV] or astro==NONE[DRV]:
        return drivers.reconcile(base,astro,views,x["level"])
    if expert and agree(astro,expert) and any(agree(v,expert) for v in views):
        return expert
    if len(views)==2 and agree(*views) and set(base)<set(views[0]) and set(astro)<set(views[0]):
        return views[0]
    return base


def select_intervention(x,a,b):
    """Independent expert evidence can escalate a release, but cannot cancel a required review."""
    old = x["plain"]
    judge = x["expert_intervention"]
    if old in RARE or not judge or judge==PROCEED or judge==old:
        return old
    policy = decide(x["level"],a,b)[0]
    if judge in RARE and judge==policy:
        return judge
    if old==PROCEED and judge==BLOCK:
        # Require a corroborated blocking rule, rather than a single classification.
        shared = intervention.predict(prior(x),a,b)
        if shared==BLOCK:
            return BLOCK
    return old


def options(x, q):
    raw = prior(x)
    result = {}
    for field,stem,fn in ((DOM,"domains",domains.predict),(DRV,"drivers",drivers.predict)):
        inputs = {"base":x[stem],"local":fn(raw),"specialist":fn(x),
                  "expert":x["expert_"+stem[:-1]] or x[stem],
                  "supported":secondary(x,q,field),"nearest":nearest(x,field)}
        inputs.update({"restore_"+k:risk_correct(x,field,v) for k,v in inputs.items()
                       if k in ("base","supported","nearest")})
        result[field] = inputs
    return result
