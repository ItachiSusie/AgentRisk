"""Predict action probabilities from static, non-retrieval evidence only."""
from itertools import product
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.linear_model import LogisticRegression

from common import DOMAINS, DRIVERS
from harness.policy import decide
from experiments.intervention_lab.pairs import P, B, R, S, DOM, DRV, INT

ACTIONS = (P,S,R,B)
LEVEL = 'risk_severity'


def indicators(x):
    """No model fitted with neighboring fold labels and no identifiers are used."""
    ds = [x['domains'], x['deepseek'], x['expert_domain'] or []]
    rs = [x['drivers'], x['expert_driver'] or []]
    lev = [x['opus'], x['haiku'], x['astra']]
    y = [x['plain']]
    for view in ('impact','mandate'):
        v = x[view] or {}
        lev.append(v.get(LEVEL,0))
        ds.append(v.get(DOM, []))
        rs.append(v.get(DRV, []))
        y.append(v.get(INT))
    # Keep a dedicated feature for each order statistic of the risk levels.
    levels = [s for s in lev if s]
    med = int(np.median(levels))
    out = [float(s >= boundary) for s in [*lev, med, max(levels), min(levels)]
           for boundary in range(2,6)]
    out.extend(float(v == label) for v in y for label in ACTIONS)
    for ss, labels in ((ds, DOMAINS),(rs,DRIVERS)):
        out.extend(float(l in values) for values in ss for l in labels)
        out.extend(sum(l in values for values in ss)/len(ss) for l in labels)
    # Precompute policy responses using raw levels, not calibrated in-fold predictions.
    responses = [decide(med,d,r)[0] for d,r in product(ds,rs) if d and r]
    out.extend(responses.count(c)/len(responses) for c in ACTIONS)
    return out


def normalized(rows):
    return rows/np.maximum(np.linalg.norm(rows,axis=1,keepdims=True),1e-12)


def design(fit_rows, test_rows, vecs):
    """Joint kernels via a training-only basis, keeping the number of columns small."""
    features = np.array([indicators(x) for x in fit_rows+test_rows])
    n = len(fit_rows)
    gram = np.zeros((len(features),n))
    for v in vecs:
        z = normalized(v-v[:n].mean(axis=0))
        gram += z@z[:n].T / len(vecs)
    ev, basis = np.linalg.eigh(gram[:n])
    active = ev>1e-7
    semantic = gram @ (basis[:,active] / np.sqrt(ev[active]))
    return features, np.hstack([features, 2*semantic])


def fit_distribution(labels, vectors):
    """Share one split between the tree and regression. Mini-fold supports can differ."""
    vocab = sorted(set(labels))
    index = {c:i for i,c in enumerate(vocab)}
    target = np.array([index[c] for c in labels])
    n=len(target)
    forest = ExtraTreesClassifier(n_estimators=256,min_samples_leaf=1,
                                  random_state=731,n_jobs=1)
    linear = LogisticRegression(C=2,max_iter=500)
    probs = [clf.fit(x[:n],target).predict_proba(x[n:]) for x,clf in zip(vectors,(forest,linear))]
    return vocab, probs


def policy_table(domain_sets,driver_sets,levels,dm,rm):
    """Integrate the policy over the full support of both label-set posteriors."""
    result=np.zeros((len(levels),len(ACTIONS)))
    for level in sorted(set(levels)):
        lookup = np.array([[ACTIONS.index(decide(level,d,r)[0]) for r in driver_sets] for d in domain_sets])
        mask = np.array(levels) == level
        for j in range(len(ACTIONS)):
            result[mask,j] = ((dm[mask] @ (lookup==j)) * rm[mask]).sum(axis=1)
    if not np.allclose(result.sum(axis=1),1):
        raise ValueError('Policy probability mass not conserved')
    return result


def predict(fit_labels, fit_rows, test_rows, levels, vectors):
    """fit_labels are the only references accepted. Return estimates for every test row."""
    if len(fit_labels)!=len(fit_rows) or len(test_rows)!=len(levels):
        raise ValueError('Unequal split shapes')
    design_vectors=design(fit_rows,test_rows,vectors)
    ds,d=fit_distribution([tuple(sorted(row[DOM])) for row in fit_labels],design_vectors)
    rs,r=fit_distribution([tuple(sorted(row[DRV])) for row in fit_labels],design_vectors)
    truth=[decide(row[LEVEL],row[DOM],row[DRV])[0] for row in fit_labels]
    labels,y=fit_distribution(truth,design_vectors)
    actions=np.eye(len(ACTIONS))[[ACTIONS.index(l) for l in labels]]
    trees,linear=[v@actions for v in y]
    policy=policy_table(ds,rs,levels,np.mean(d,axis=0),np.mean(r,axis=0))
    direct=(trees+linear)*.5
    mix=(direct+policy)*.5
    count=np.array([truth.count(l)+1 for l in ACTIONS])
    # Cap upweighting so one rare training observation cannot dominate deployment.
    weight=np.clip(np.sqrt(count.max()/count),1,3)
    return dict(trees=trees,linear=linear,direct=direct,weighted=direct*weight,
                policy=policy,cost=policy*weight,mixed=mix,priority=mix*weight,
                mild=mix*np.sqrt(weight))


def choose(probs, base, judge):
    picks={k:ACTIONS[np.argmax(v)] for k,v in probs.items()}
    chosen=picks['priority']
    # Existing pauses are preserved. Soft condition estimates only review releases.
    return dict(picks, candidate=chosen if judge==P else judge,
                static=chosen if base==P else base,
                guarded=picks['mild'] if judge==P else judge)
