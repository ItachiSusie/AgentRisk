"""Screen driver changes by predicted improvement in Jaccard on tuning groups only."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.fixed_level import data, predict, qwen, score, specialists
from experiments.fixed_level.data import DOM, DRV, LEV, INT, check, digest, encoded, lock
from experiments.static_crossfit import inputs
from experiments.task3_review.score import finish
from common import jaccard

RUN = "20261230-drivers-v1"
OUT = data.OUT.parent / RUN
METHODS = ("votes", "text", "candidate")


def evidence(static, x):
    """Exclude dynamically selected review masks and all retrieved answers."""
    drivers = [static["drivers"], x["expert_driver"]]
    domains = [static["domains"], static["deepseek"], x["expert_domain"]]
    for name in ("impact", "mandate"):
        drivers.append(static[name][DRV] if static[name] else None)
        domains.append(static[name][DOM] if static[name] else None)
    features = {("intervention", static["plain"])}
    for field, votes in ((DRV, drivers), (DOM, domains)):
        for source, vote in enumerate(votes):
            for label in vote or ():
                features.add((field, source, label))
    candidates = list(dict.fromkeys(tuple(sorted(d)) for d in drivers if d))
    return features, candidates


def choose(candidates, improvement):
    first = candidates[0]
    best = max(candidates, key=improvement.__getitem__)
    return best if improvement[best] - improvement[first] >= 0.10 else first


def estimate(records, labels, test):
    train = sorted(labels)
    check(set(train).isdisjoint(test) and train and test, "Overlapping or missing split")
    ids = train + sorted(test)
    n = len(train)
    features, options = zip(*(records[i] for i in ids))
    vocab = sorted(set.union(*features[:n]))
    votes = qwen.unit(np.array([[float(k in row) for k in vocab] for row in features]))
    h, x = qwen.representations(ids)[1]
    vectors = [qwen.unit(z - z[:n].mean(axis=0)) for z in (h, x)]
    source = votes @ votes[:n].T
    text = sum(v @ v[:n].T for v in vectors) / 2
    # Each column is an independent regression. Candidate enumeration uses no labels.
    answers = sorted(set().union(*options))
    gain = np.array([[jaccard(a, labels[i]) - jaccard(options[j][0], labels[i])
                      for a in answers] for j, i in enumerate(train)])
    result = {i: {} for i in ids[n:]}
    for method, kernel in zip(METHODS, (source, text, (source + text) / 2)):
        pred = kernel[n:] @ np.linalg.solve(kernel[:n] + np.eye(n), gain)
        for j, i in enumerate(ids[n:]):
            answer = choose(options[n+j], dict(zip(answers, pred[j])))
            result[i][method] = list(answer)
    return result


def screen():
    X = specialists.load(["tune"])["tune"]
    static, _, folds, _ = inputs.load()
    manifest = data.by_id(ROOT / score.holdout.MANIFEST)
    groups = {i: manifest[i]["scenario_group"] for i in X}
    records = {i: evidence(static[i], x) for i, x in X.items()}
    refs = data.references()
    out, gains = {}, {}
    for f in (0, 1):
        test = {i for i in X if folds[i] == f}
        train = X.keys() - test
        check({groups[i] for i in train}.isdisjoint(groups[i] for i in test), "Shared scenario")
        pred = estimate(records, {i: refs[i][DRV] for i in train}, test)
        for i in sorted(test):
            x = X[i]
            check(x["drivers"] == static[i]["drivers"], "Unexpected baseline")
            pred[i]["base"] = x["drivers"]
            out[i] = {a: predict.answer(x["level"], x["domains"], d, x["plain"])
                      for a, d in pred[i].items()}
        gains[f] = dict(n=len(test), groups=len({groups[i] for i in test}))
        for method in METHODS:
            delta = [jaccard(pred[i][method], refs[i][DRV]) - jaccard(X[i]["drivers"], refs[i][DRV])
                     for i in sorted(test)]
            gains[f][method] = dict(mean=sum(delta)/len(test), improved=sum(v>0 for v in delta),
                                    worsened=sum(v<0 for v in delta))
    check(out.keys() == X.keys(), "Incomplete split")
    combined = sum(a["candidate"]["mean"] * a["n"] for a in gains.values()) / len(X)
    passed = combined >= 0.01 and all(a["candidate"]["mean"] > 0 for a in gains.values())
    return out, dict(run_id=RUN, by_fold=gains, delta=combined, advance=passed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    write = parser.parse_args().write
    files = [Path(__file__).resolve(), Path(qwen.__file__), OUT/"protocol.md", data.OUT/"inputs.json",
             specialists.OUT/"tune/attempts.jsonl", ROOT/score.evidence.FOLDS,
             Path(score.__file__), Path(inputs.__file__), *qwen.DIGESTS.keys()]
    lock(OUT/"frozen.json", encoded({str(p.relative_to(ROOT)):digest(p) for p in files}), write)
    rows, result = screen()
    folder = OUT / "tune"
    if write:
        folder.mkdir()
    values = "".join(json.dumps(dict(example_id=i, arm=a, **row), sort_keys=True)+"\n"
                     for i in sorted(rows) for a, row in sorted(rows[i].items()))
    lock(folder / "predictions.jsonl", values, write)
    with TemporaryDirectory() as tmp:
        score.stage(Path(tmp), "tune", OUT, RUN)
        report = json.loads((Path(tmp) / folder.relative_to(ROOT) / "summary.json").read_text())
        arms = report["arms"]
        delta = arms["candidate"]["task2b_mean_jaccard"] - arms["base"]["task2b_mean_jaccard"]
        check(abs(delta - result["delta"]) < 1e-12, "Fold reconciliation failed")
        finish(Path(tmp), write)
    lock(folder/"screen.json", encoded(result), write)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
