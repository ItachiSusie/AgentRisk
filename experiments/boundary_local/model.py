"""Asymmetric severity corrections and a cross-fitted ordinal decision."""
import numpy as np
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

PRIVACY = "Privacy / Confidentiality"
SECURITY = "Security / System Integrity"
ARMS = ("baseline","candidate","confirm","other_domain","dual","down","context","second",
        "calibrated","strict","protected","asymmetric","narrow","consensus")


def components(row, views):
    old = [row[k] for k in ("opus", "haiku", "astra")]
    old += [row[k]["risk_severity"] for k in ("impact", "mandate") if row[k]]
    extra = [v[0] for v in views.values() if v and v[1] and v[2]>=2]
    return old, extra


def features(row, views):
    """Do not include any current fitted predictions or gates in the fit matrix."""
    old, extra = components(row, views)
    center = lambda n: 1 if n>=4 else -1
    privacy = int(PRIVACY in row["domains"])
    security = int(SECURITY in row["domains"])
    astra = center(row["astra"])
    prior = sum(map(center, old))/len(old)
    fresh = sum(map(center, extra))/max(1,len(extra))
    scores = [center(row[k]) for k in ("opus","haiku")]
    return [astra, prior, fresh, *scores, privacy, security, privacy*astra,
            privacy*prior, privacy*fresh, security*astra, security*prior,
            int(PRIVACY in row["deepseek"]), int(len(row["domains"])>1),
            int(max(old)>=5), int(min(old)<=2)]


def infer(data, fit, target, labels):
    if set(fit)!=labels.keys() or set(fit)&set(target) or len(set(fit))!=len(fit):
        raise ValueError("Incorrect training labels or overlap")
    y = [int(labels[i]>=4) for i in fit]
    if len(set(y))<2:
        raise ValueError("Fit requires grades on both sides")
    x = np.array([data[i] for i in fit])
    with threadpool_limits(1):
        model = LogisticRegression(C=.7,solver="lbfgs",max_iter=500,tol=1e-9).fit(x,y)
        p = model.predict_proba(np.array([data[i] for i in target]))[:,1]
    return dict(zip(target,p))


def variants(old, row, views, prob):
    if old not in (3,4):
        return dict.fromkeys(ARMS,old)
    static, extra = components(row,views)
    privacy = PRIVACY in row["domains"]
    up = old==3 and privacy and row["astra"]==4
    down = old==4 and not privacy and row["astra"]==3
    votes = extra.count(4)
    corroborated = votes>=1 or static.count(4)>=2
    context = 4 if up else 3 if down and 3 in extra else old
    predicted = 4 if prob>=.70 else 3 if prob<=.30 else old
    return dict(baseline=old,candidate=4 if up else old,
                confirm=4 if up and votes else old,
                other_domain=4 if up and len(row["domains"])>1 else old,
                dual=4 if up else 3 if down else old,
                down=3 if down else old,context=context,
                second=4 if up and corroborated else old,
                calibrated=predicted,strict=predicted if prob>=.85 or prob<=.15 else old,
                protected=predicted if (predicted==4)==privacy else old,
                asymmetric=4 if up else predicted if not privacy and old==4 else old,
                narrow=4 if up and PRIVACY in row["deepseek"] else old,
                consensus=4 if up and prob>=.50 else 3 if down and prob<.50 else old)
