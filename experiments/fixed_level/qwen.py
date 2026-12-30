"""Use already computed, unsupervised final-action representations. Fit on explicit training IDs only."""
import json
import numpy as np

from experiments.fixed_level.data import ROOT, DOM, DRV, INT, LEV, NONE, check
from experiments.fixed_level import data
from experiments.fixed_level.specialists import ACTIONS
from common import DOMAINS, DRIVERS
from harness.policy import decide

CACHE = ROOT / "cache/joint-vs-separate"
FEATURES = CACHE / "features.npz"
DIGESTS = {
    FEATURES:"64b7f563c0046d7b2412ae14b7fba486624e0a22515e37675cf6ba577c640e9f",
    CACHE/"meta.json":"80a081061bc3a47b7a3c8e60fbf697362943ea1a3af64af342c67de175c49da0"
}
LABELS = {DOM:DOMAINS, DRV:DRIVERS, INT:ACTIONS}


def verify():
    for path,h in DIGESTS.items():
        check(data.digest(path)==h,"Changed Qwen feature source")
    meta = json.loads((CACHE / "meta.json").read_text())
    check(meta["tasks"] == ["task1","task2a","task2b","task3"], "Task order changed")
    for split,h in meta["data_sha256"].items():
        check(data.digest(ROOT / "data/raw" / (split+".jsonl")) == h, "Dataset drift")


def unit(a):
    return a / np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-10)


def representations(ids):
    verify()
    with np.load(FEATURES, allow_pickle=False) as rows:
        index = {str(i):k for k,i in enumerate(rows["ids"])}
        check(len(index)==len(rows["ids"]) and set(ids)<=index.keys(), "Incomplete features")
        order = [index[i] for i in ids]
        h = rows["h"][order,1:].astype(np.float64)
        x = rows["x"][order,1:].astype(np.float64)
        norm = rows["norm_weight"].astype(np.float64)
    return [(unit(h[:,k]*norm),unit(x[:,k])) for k in range(3)]


def targets(rows,k):
    def labels(y):
        return y[k] if k!=INT else [decide(y[LEV],y[DOM],y[DRV])[0]]
    return np.array([[float(l in labels(y)) for l in LABELS[k]] for y in rows])


def regress(vectors,train_indices,test_indices,y,penalty):
    # Compute both means on training samples only. Each representation gets equal kernel weight.
    check(set(train_indices).isdisjoint(test_indices), "Evaluation label in fit")
    design, cross = 0,0
    for f in vectors:
        mean = f[train_indices].mean(axis=0)
        train = unit(f[train_indices]-mean)
        test = unit(f[test_indices]-mean)
        design += train @ train.T / len(vectors)
        cross += test @ train.T / len(vectors)
    center = y.mean(axis=0)
    weights = np.linalg.solve(design+penalty*np.eye(len(y)), y-center)
    return (center + cross @ weights).clip(0,1)


def infer(train_labels,test_ids,penalty=0.5):
    fit = sorted(train_labels)
    test = sorted(test_ids)
    check(not set(fit).intersection(test), "Training split overlaps inference")
    enc = representations(fit+test)
    tr,te = list(range(len(fit))),list(range(len(fit),len(fit)+len(test)))
    out = {i:{} for i in test}
    for field,vec in zip(LABELS,enc):
        y = targets([train_labels[i] for i in fit],field)
        scores = regress(vec,tr,te,y,penalty)
        for i,row in zip(test,scores):
            out[i][field] = {l:round(float(s),7) for l,s in zip(LABELS[field],row)}
    return out


def labels(scores,key,threshold=0.40):
    ranked = sorted(LABELS[key], key=scores.get, reverse=True)
    first = ranked[0]
    if first in NONE[key]:
        return [first]
    second = next(k for k in ranked[1:] if k not in NONE[key])
    return [first,second] if scores[second]>=threshold else [first]


def plain(x,q):
    return {LEV:x["level"], DOM:labels(q[DOM],DOM), DRV:labels(q[DRV],DRV),
            INT:max(q[INT],key=q[INT].get)}


def assisted(x,q):
    """Only let the text model arbitrate opinions already given by a dedicated label source."""
    from experiments.fixed_level import intervention
    def pick(k):
        key = "domains" if k==DOM else "drivers"
        main = x[key]
        alt = x["astra_"+key]
        options = [main,alt] + ([x["deepseek"]] if k==DOM else [])
        vote = labels(q[k],k)
        if not any(set(vote)==set(y) for y in options[1:]):
            return main
        if vote == NONE[k] and x["level"]>1:
            return main
        if main == NONE[k] and x["level"]==1:
            return main
        return vote
    a,b = pick(DOM),pick(DRV)
    expert = max(q[INT],key=q[INT].get)
    return {LEV:x["level"], DOM:a, DRV:b, INT:intervention.predict(dict(x,expert_intervention=expert),a,b)}
