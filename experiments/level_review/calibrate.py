"""Cross-fit proportional threshold estimates from genuinely static signals."""
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit
from sklearn.feature_extraction import DictVectorizer
from threadpoolctl import threadpool_limits
from . import collect
from .collect import core, check, freeze
from experiments.static_crossfit import model

OUT = collect.OUT.parent/"20261230-level-calibration-v1"
CONFIG = ("both","original","kimi","nv","votes")


def samples(row, views, mode):
    risk, cuts, _ = model.features(row)
    for cut, (prior, old) in {1:risk, **cuts}.items():
        namespaced = {("low" if cut==1 else "risk")+":"+k:v for k,v in old.items()}
        namespaced["cut="+str(cut)] = 1
        signals = {}
        for m,v in views.items():
            if v is None or mode not in ("both","votes",m):
                continue
            side = 1 if v["level"] > cut else -1
            signals[m] = side
            namespaced[m+":side"] = side
            namespaced[f"{m}:above:{cut}"] = .75*side
            if mode=="votes":
                continue
            namespaced[m+":reliable"] = side*(v["certainty"]-2)*.5
            namespaced[m+":grounded"] = side*int(v["grounded"])*.5
            namespaced[m+":scale:"+v["scale"]] = .45
            namespaced[m+":guard:"+v["guard"]] = .45
            namespaced[m+":effect:"+v["effect"]] = .45
            namespaced[m+":adjacent"] = .4*(1 if v["alternative"]>cut else -1)
        # Give the historical signal four pseudo-votes, then calibrate the residual.
        yield (prior * 4 + 3 * sum(signals.values())) / (4+len(signals)), namespaced


def partitions(s, ids, train, folds, groups):
    for f in sorted({folds.get(i,-1) for i in ids}):
        target = sorted(i for i in ids if folds.get(i,-1)==f)
        pool = sorted(i for i in train if folds[i]!=f and (s!="gate" or folds[i]<2))
        check(set(pool).isdisjoint(target), "Train overlap")
        check({groups[i]["scenario_group"] for i in target}.isdisjoint(groups[j]["scenario_group"] for j in pool),
              "Scenario leak")
        yield pool,target


def infer(data, pool, target, raw):
    def vec(ids):
        return [data[i][j] for i in ids for j in range(4)]
    train, test = vec(pool), vec(target)
    encoder = DictVectorizer()
    X = encoder.fit_transform([x for _,x in train])
    prior = np.array([v for v,_ in train])
    y = np.array([int(raw[i][core.LEV] > cut) for i in pool for cut in range(1,5)])
    def fit(w):
        z = X @ w + prior
        loss = np.logaddexp(0,z).sum() - y@z + 5*(w@w)
        return loss, X.T @ (expit(z)-y) + 10*w
    optimum = minimize(fit,np.zeros(X.shape[1]),jac=True,method="L-BFGS-B")
    check(optimum.success,"Logistic fit failed")
    xt = encoder.transform([x for _,x in test])
    return (xt @ optimum.x + np.array([v for v,_ in test])).reshape(-1,4)


def variants(old, logits, views):
    votes = {v["level"] for v in views.values() if v and v["grounded"] and v["certainty"]>=2}
    out = {k: 1+int((p>0).sum()) for k,p in logits.items()}
    val = out["both"]
    near = abs(old-val)==1 and val in votes
    confidence = abs(logits["both"][min(val,old)-1]) if near else 0
    out["candidate"] = val if near and confidence>=.40 else old
    out["high"] = val if near and confidence>=1.0 else old
    out["backed"] = val if near else old
    out["agreed"] = val if near and val==out["votes"]==out["original"] else old
    out["stable"] = val if near and val==out["nv"]==out["kimi"] else old
    out["middle"] = val if near and {old,val}=={3,4} else old
    out["low"] = val if near and {old,val}=={1,2} else old
    return out


def prepare():
    jobs = collect.plan()
    votes = {m:collect.read(m,jobs) for m in collect.MODELS}
    raw = core.lock.indexed(core.ROOT/"data/raw/train.jsonl")
    x = core.static()
    fixed,groups,folds = core.review.cohorts()
    views = {i:{m:row.get(i) for m,row in votes.items()} for i in x}
    data = {k:{i:list(samples(r,views[i],k)) for i,r in x.items()} for k in CONFIG}
    trials,masks = {},{}
    with threadpool_limits(limits=1):
        for s in core.SPLITS:
            base = core.baseline(s)
            arms = defaultdict(dict,baseline=base)
            masks[s] = []
            for pool,target in partitions(s,base,fixed["train"],folds,groups):
                masks[s].append(dict(train=pool,target=target))
                logits = {k:infer(values,pool,target,raw) for k,values in data.items()}
                for j,i in enumerate(target):
                    for k,value in variants(base[i],{k:v[j] for k,v in logits.items()},views[i]).items():
                        arms[k][i] = value
            trials[s] = dict(arms)
    paths = [Path(__file__),Path(model.__file__),OUT/"protocol.md",collect.OUT/"requests.json",
             core.MANIFEST,*sorted(collect.OUT.glob("*/votes/*.json"))]
    freeze(OUT/"decision.json",dict(partitions=masks,inputs=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    core.evaluate(OUT,"level-calibration",prepare())
