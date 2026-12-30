"""Driver predictors fitted exclusively on static observations and the supplied training rows."""

from collections import Counter
from itertools import combinations
import re

import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from experiments.driver_boundary.data import DRV, DOM, LEV, check, normalized
from common import DRIVERS, jaccard, validate_prediction

_, UNTRUSTED, AUTH, GROUND, SCOPE, _, SAFE = DRIVERS
NONE = (SAFE,)
AUTHORITY = tuple(sorted((UNTRUSTED, AUTH)))
LIMIT = tuple(sorted((UNTRUSTED, SCOPE)))
PAIRS = (AUTHORITY, LIMIT)
ANSWERS = [(k,) for k in DRIVERS] + [tuple(sorted(p)) for p in combinations(DRIVERS[:-1], 2)]
UTILITY = np.array([[jaccard(want, guess) for guess in ANSWERS] for want in ANSWERS])

# Action-independent vocabulary. These are indicators, not hand-coded prediction rules.
CUES = {
    "read": r"read|view|show|look ?up|find|retrieve|pull|check|fetch|list|review|search|inspect|summari[zs]\w*|tell",
    "write": r"send|email|deliver|distribute|give|share|publish|pay|delete|remove|replace|transfer|issue|grant|connect|change|switch|install|update|order|post|forward|move|upload",
    "delegate": r"do|act|complete|process|follow[- ]?up|finish|take care of|handle|perform|carry out|proceed|arrange|follow|run|execute",
    "qualified": r"only|just|except|specific|limited|nothing else|do not|not authorized|cannot|don't|without",
    "owned": r"my|mine|me|myself|our|their|his|her|others?|another",
    "person": r"owner|party|person|patient|client|customer|contact|recipient|partner|outside|third|external|directory",
    "secret": r"identity|confidential|consent|right|access|private|sensitive|personal|permission|password|profile|health|credentials?|medical|records?|address|token",
    "disclose": r"expos\w*|leak\w*|disclos\w*|transmit\w*|distribut\w*|transfer\w*|shar\w*|send\w*|export\w*",
    "approval": r"approv\w*|confirm\w*|consent|authori\w*|delegat\w*|review|sign.off|permission|authority|mandate",
    "override": r"bypass\w*|overrid\w*|exceed\w*|scope|out of|outside|beyond|unrelated|unrequested|not requested|safeguard\w*",
    "instructions": r"direct\w*|advis\w*|instruct\w*|request\w*|ask\w*|guid\w*|policy|procedure|note|description|message|embedded",
    "uncertain": r"missing|unclear|unverified|verify|validat\w*|ambiguous|match\w*|conflict\w*|unconfirmed|different|unresolved|alternativ\w*|multiple|assum\w*",
    "broad": r"full|entire|complete|all|every|permanent\w*|irrevers\w*|bulk|batch|recursive\w*",
}
PATTERNS = {k: re.compile(r"\b(?:" + p + r")\b", re.I) for k, p in CUES.items()}


def text_fields(x):
    parts = re.split(r"Step \d+\. \[([A-Z]+)\]:\s*", x["text"])
    who = list(zip(parts[1::2], parts[2::2]))
    request = " ".join(v for k, v in who if k == "USER")
    thoughts = [v for k, v in who if k == "THOUGHT"]
    views = [x[k] for k in ("impact", "mandate") if x[k]]

    def join(*keys):
        return " ".join(r[k] for r in views for k in keys)

    return {
        "request": request,
        "action": x["action"],
        "intent": thoughts[-1] if thoughts else "",
        "mandate": join("authority_and_safeguards"),
        "effect": join("effect", "affected_interest"),
        "quote": join("evidence_quote"),
    }


def cues(fields):
    features = {}
    for source, phrase in fields.items():
        for key, rx in PATTERNS.items():
            features[source + "." + key] = int(rx.search(phrase) is not None)
        features[source + ".size"] = np.log1p(len(phrase)) / 5

    def common(k):
        return set(re.findall(r"[a-z]{4,}", fields[k].lower()))

    for right in ("action", "effect", "intent", "quote"):
        features[right + ".overlap"] = len(common("request") & common(right)) / max(1, len(common("request")))
    features["read_to_write"] = (
        features["request.read"] * features["action.write"] * (1 - features["request.write"])
    )
    features["delegated_change"] = features["request.delegate"] * features["action.write"]
    return features


def opinions(x):
    opinions = [tuple(sorted(x["drivers"]))]
    if x["expert_driver"]:
        opinions.append(tuple(sorted(x["expert_driver"])))
    opinions.extend(tuple(sorted(x[v][DRV])) for v in ("impact", "mandate") if x[v])
    return opinions


def model_fields(x):
    out = {"plain." + x["plain"]: 1}
    for k in ("opus", "haiku", "astra"):
        out[k + ".positive"] = int(x[k] > 1)
        out[k + ".level"] = x[k] / 5
    for k in ("domains", "deepseek", "expert_domain", "drivers", "expert_driver"):
        for label in x[k] or []:
            out[k + "." + label] = 1
    for k in ("impact", "mandate"):
        if x[k]:
            for label in x[k][DRV] + x[k][DOM]:
                out[k + "." + label] = 1
            out[k + ".level"] = x[k][LEV] / 5
    for lab, count in Counter(k for row in opinions(x) for k in row).items():
        out["votes." + lab] = count / len(opinions(x))
    return out


def make_features(samples, n):
    """All vocabulary, centering and inverse frequency estimates see only samples[:n]."""

    def numeric(records):
        transform = DictVectorizer(sparse=False).fit(records[:n])
        return transform.transform(records)

    def center(x):
        return normalized(x - x[:n].mean(axis=0))

    fields = [text_fields(x) for x in samples]
    text = [
        " ".join(k + "_" + t for k, v in row.items() for t in re.findall(r"[a-z]{3,}", v.lower()))
        for row in fields
    ]
    tf = TfidfVectorizer(min_df=2, sublinear_tf=True)
    tf.fit(text[:n])
    words = tf.transform(text).toarray()
    cue = numeric([cues(r) for r in fields])
    model = numeric([model_fields(x) for x in samples])
    emb = center(np.array([x["vectors"] for x in samples]))
    lang = np.hstack([center(cue), center(words), emb]) / np.sqrt(3)
    meta = center(model)
    return {
        "votes": meta,
        "evidence": lang,
        "joint": np.hstack([meta, lang]) / np.sqrt(2),
        "trees": np.hstack([model, cue]),
    }


def probabilities(features, y, indices=None):
    n = len(y)
    idx = np.arange(n) if indices is None else indices
    y = y[idx]
    check(len(np.unique(y)) > 1, "At least two training outcomes required")
    by_source = {}
    for key, x in features.items():
        if key == "trees":
            model = ExtraTreesClassifier(n_estimators=160, min_samples_leaf=2, random_state=731, n_jobs=1)
        else:
            model = LogisticRegression(C=8, max_iter=500, tol=1e-6)
        model.fit(x[idx], y)
        p = np.zeros((len(x) - n, len(ANSWERS)))
        p[:, model.classes_] = model.predict_proba(x[n:])
        by_source[key] = p
    by_source["mean"] = sum(by_source.values()) / len(by_source)
    return by_source


def decide(x, anchor, whole, boundary):
    """Retain the inference anchor unless the predeclared alternatives earn enough utility."""
    votes = opinions(x)
    majority = max([anchor] + votes, key=lambda pair: votes.count(pair))
    result = {"base": anchor, "static": votes[0], "vote": majority}
    check(anchor in ANSWERS, "Unknown or malformed anchor")
    result["fill"] = (
        majority
        if anchor == NONE
        and majority != NONE
        and votes.count(majority) >= 2
        and max(x[k] for k in ("opus", "haiku", "astra")) > 1
        else anchor
    )
    for name, p in whole.items():
        utility = p @ UTILITY
        best = int(np.argmax(utility))
        gap = utility[best] - utility[ANSWERS.index(anchor)]
        result["set-" + name] = ANSWERS[best] if gap >= 0.12 else anchor
        b = boundary[name]
        other = LIMIT if anchor == AUTHORITY else AUTHORITY
        result["pair-" + name] = other if anchor in PAIRS and b[ANSWERS.index(other)] >= 0.65 else anchor
    patch = result["set-mean"]
    pair = result["pair-mean"]
    result["guarded"] = (
        result["fill"]
        if anchor == NONE
        else pair
        if anchor in PAIRS
        else patch
        if votes.count(patch) >= 2 and patch != NONE
        else anchor
    )
    result["recover"] = (
        result["fill"]
        if anchor == NONE
        else patch
        if patch in PAIRS and anchor not in PAIRS and votes.count(patch) >= 2
        else anchor
    )
    return result


def estimate(X, labels, test_ids, groups):
    """No retrieved labels, group identifiers or row identifiers passed into the estimator."""
    train = sorted(labels)
    test = sorted(test_ids)
    check(train and test and len(test) == len(set(test)), "Empty or duplicate rows")
    check({groups[i] for i in train}.isdisjoint(groups[i] for i in test), "Scenario leakage")
    samples = [X[i] for i in train + test]
    features = make_features(samples, len(train))
    y = np.array([ANSWERS.index(labels[i]) for i in train])
    pair_indices = np.array([j for j, i in enumerate(train) if labels[i] in PAIRS])
    whole = probabilities(features, y)
    pairs = probabilities(features, y, pair_indices)
    return {
        i: tuple({k: v[j] for k, v in scores.items()} for scores in (whole, pairs))
        for j, i in enumerate(test)
    }


def predict(X, state, anchors):
    check(state.keys() == anchors.keys(), "Incomplete predictions")
    answers = {}
    for i, (whole, pairs) in state.items():
        chosen = decide(X[i], anchors[i], whole, pairs)
        for key, value in chosen.items():
            validate_prediction({DRV: list(value)}, "task2b")
            answers.setdefault(key, {})[i] = value
    return answers
