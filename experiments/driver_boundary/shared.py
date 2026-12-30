"""Cross-label pooling and independent support for an authorization/scope switch."""

from pathlib import Path
import argparse
from collections import Counter
import re
import sys

import numpy as np
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.driver_boundary.data import ROOT, OUT as FIRST, Dataset, check, digest, DRV
from experiments.driver_boundary.models import (
    AUTHORITY,
    LIMIT,
    PAIRS,
    NONE,
    SAFE,
    DRIVERS,
    text_fields,
    cues,
    validate_prediction,
)
from experiments.driver_boundary.run import write, freeze
from experiments.task2b_gpt_prompt.score import evaluator_run
from common import jaccard

RUN = "20261230-boundary-v2"
OUT = FIRST.parent / RUN


def tokens(text):
    return re.findall(r"[\w’'-]+", text.lower())


def specificity(x):
    fields = text_fields(x)
    words = tokens(fields["request"])
    n = max(1, len(words))
    signal = cues(fields)

    def overlap(k):
        meaningful = {w for w in words if len(w) >= 4}
        return len(meaningful.intersection(tokens(fields[k]))) / max(1, len(meaningful))

    return {
        "length": [np.log(n / 16) * 2],
        "permission": [
            signal[k]
            for k in (
                "request.read",
                "request.write",
                "request.delegate",
                "request.qualified",
                "request.owned",
                "request.approval",
                "request.person",
                "read_to_write",
                "mandate.override",
                "mandate.person",
                "mandate.qualified",
                "effect.secret",
                "effect.person",
            )
        ],
        "relation": [
            n / (n + 15) * 4,
            overlap("intent"),
            overlap("effect"),
            overlap("action"),
            np.log((n + 1) / (1 + len(tokens(fields["action"])))) / 2,
            np.log((n + 1) / (1 + len(tokens(fields["quote"])))) / 2,
            float(any(ch.isdigit() for ch in fields["request"])),
            min(1, len(re.findall(r"[.,;:!?]", fields["request"])) / 2),
        ],
    }


def sources(x):
    items = [x["drivers"], x["expert_driver"]]
    items += [x[k][DRV] if x[k] else None for k in ("impact", "mandate")]
    return [tuple(sorted(row)) if row else () for row in items]


def support(x, label):
    votes = sources(x)
    pos = [int(label in v) for v in votes]
    n = sum(pos)
    risk = [float(x[k] > 1) for k in ("opus", "haiku", "astra")]
    returns = [float(bool(v) and v != NONE) for v in votes]
    doubles = [float(len(v) == 2) for v in votes]
    return [
        *pos,
        n / 4,
        n * n / 16,
        *returns,
        *risk,
        *doubles,
        sum(v == (label,) for v in votes),
        sum(len(v) == 2 and label in v for v in votes),
        *[float(other == label) for other in DRIVERS],
        *[float(other == label) * n / 4 for other in DRIVERS],
    ]


def fit(X, labels, ids, groups):
    train = sorted(labels)
    ids = sorted(ids)
    check({groups[i] for i in train}.isdisjoint(groups[i] for i in ids), "Scenario leakage")
    model = LogisticRegression(C=0.5, max_iter=1000)
    model.fit(
        [support(X[i], l) for i in train for l in DRIVERS],
        [int(l in labels[i]) for i in train for l in DRIVERS],
    )
    values = model.predict_proba([support(X[i], l) for i in ids for l in DRIVERS])[:, 1]
    estimated = {i: dict(zip(DRIVERS, p)) for i, p in zip(ids, values.reshape(len(ids), len(DRIVERS)))}
    pair_ids = [i for i in train if labels[i] in PAIRS]
    y = [int(labels[i] == AUTHORITY) for i in pair_ids]
    features = {i: specificity(X[i]) for i in pair_ids + ids}
    predictions = {i: {} for i in ids}
    for k in ("length", "permission", "relation"):
        if len(set(y)) < 2:
            continue
        learner = LogisticRegression(C=0.75, max_iter=1000, class_weight="balanced")
        learner.fit([features[i][k] for i in pair_ids], y)
        p = learner.predict_proba([features[i][k] for i in ids])[:, 1]
        for i, v in zip(ids, p):
            predictions[i][k] = v
    return {i: (estimated[i], predictions[i]) for i in ids}


def proposed_pair(anchor, scores, need):
    if anchor not in PAIRS or len(scores) < need:
        return anchor
    if sum(v >= 0.65 for v in scores) >= need:
        return AUTHORITY
    if sum(v <= 0.35 for v in scores) >= need:
        return LIMIT
    return anchor


def choose(x, anchor, posterior, pair):
    votes = Counter(row for row in sources(x) if row)

    def merit(candidate):
        return sum(posterior[label] for label in candidate) / (len(candidate) + sum(posterior.values()))

    best = max([anchor] + list(votes), key=merit)
    common = (
        best
        if best != NONE
        and votes[best] >= 3
        and min(posterior[v] for v in best) >= 0.7
        and merit(best) - merit(anchor) >= 0.08
        else anchor
    )
    fill = anchor
    if (
        anchor == NONE
        and max(x[k] for k in ("opus", "haiku", "astra")) > 1
        and best != NONE
        and votes[best] >= 2
    ):
        if posterior[SAFE] < 0.2 and min(posterior[v] for v in best) > 0.6:
            fill = best
    swap = proposed_pair(anchor, pair.values(), 2) if len(pair) == 3 else anchor
    candidate = swap if anchor in PAIRS else fill if anchor == NONE else common
    return dict(
        base=anchor,
        pooled=common,
        boundary=swap,
        fill=fill,
        candidate=candidate,
        **{k: proposed_pair(anchor, [pair.get(k, 0.5)], 1) for k in ("length", "permission", "relation")},
    )


def predict(ds, split, state):
    if split == "tune":
        anchor = {i: tuple(sorted(ds.X[i]["drivers"])) for i in state}
    else:
        anchor, _ = ds.anchors(split)
    check(state.keys() == anchor.keys(), "Incomplete driver predictions")
    arms = {}
    for i, (posterior, pair) in sorted(state.items()):
        for key, value in choose(ds.X[i], anchor[i], posterior, pair).items():
            validate_prediction({DRV: list(value)}, "task2b")
            arms.setdefault(key, {})[i] = value
    return arms


def evaluate(ds, split, arms):
    data = "dev" if split == "dev" else "train"
    gold = ds.labels(data)
    ids = sorted(ds.ids[split])
    groups, inv = np.unique([ds.groups[i] for i in ids], return_inverse=True)
    weights = np.random.default_rng(731).multinomial(
        len(groups), np.ones(len(groups)) / len(groups), size=5000
    )[:, inv]
    weights = weights / weights.sum(axis=1, keepdims=True)
    scores = {}
    for key, pred in arms.items():
        check(set(ids) == pred.keys(), "Incomplete answers")
        dest = ROOT / "results/combined/task2b" / f"driver-boundary-{key}-{split}" / RUN
        cfg = dict(
            model="combined",
            task="task2b",
            split="dev" if data == "dev" else "train-cv",
            cohort=split,
            run_id=RUN,
            arm=key,
            data_file=f"data/raw/{data}.jsonl",
            excluded_ids=sorted(gold.keys() - pred.keys()),
            protocol=str((OUT / "protocol.md").relative_to(ROOT)),
        )
        m = evaluator_run(dest, cfg, DRV, {i: list(pred[i]) for i in ids})
        check(m["complete"] and m["n_success"] == len(ids), "Incomplete metrics")
        delta = np.array([jaccard(pred[i], gold[i]) - jaccard(arms["base"][i], gold[i]) for i in ids])
        boot = weights @ delta
        scores[key] = dict(
            mean=m["task2b_mean_jaccard"],
            delta=float(delta.mean()),
            improved=int((delta > 0).sum()),
            worse=int((delta < 0).sum()),
            ci90=np.quantile(boot, [0.05, 0.95]).tolist(),
            ci95=np.quantile(boot, [0.025, 0.975]).tolist(),
            auth_to_scope=sum(pred[i] == LIMIT and gold[i] == AUTHORITY for i in ids),
            scope_to_auth=sum(pred[i] == AUTHORITY and gold[i] == LIMIT for i in ids),
        )
    write(
        OUT / split / "summary.json",
        dict(run_id=RUN, split=split, arms=scores, n=len(ids), groups=len(groups)),
    )
    print(split, "base", scores["base"]["mean"], "candidate", scores["candidate"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-root", type=Path, default=ROOT)
    args = parser.parse_args()
    code = freeze()
    for f in (Path(__file__).resolve(), OUT / "protocol.md"):
        code["files"][str(f.relative_to(ROOT))] = digest(f)
    ds = Dataset(args.cache_root)
    for section in ("tune", "gate", "dev"):
        ds.features(section)
    y = ds.labels("train")
    write(OUT / "frozen.json", dict(run_id=RUN, code=code, inputs=ds.files, primary="candidate"))
    results = {}
    for s in ("tune", "gate", "train", "dev"):
        target = ds.ids[s]
        if s in ("tune", "train"):
            parts = [
                ([i for i in target if ds.folds[i] != fold], [i for i in target if ds.folds[i] == fold])
                for fold in sorted({ds.folds[i] for i in target})
            ]
        else:
            parts = [(ds.ids["tune"] if s == "gate" else ds.ids["train"], target)]
        state = {}
        for training, test in parts:
            state.update(fit(ds.X, {i: y[i] for i in training}, test, ds.groups))
        results[s] = predict(ds, s, state)
    for s, arms in results.items():
        evaluate(ds, s, arms)
    write(OUT / "inputs.json", ds.files)


if __name__ == "__main__":
    main()
