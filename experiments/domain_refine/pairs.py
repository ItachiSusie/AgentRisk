"""Score rival label sets by observed, scenario-isolated utility differences."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.domain_refine import model, run
from experiments.domain_refine.model import SAFE, FAMILY, indicators, families
from experiments.domain_refine.run import (record, data, check, digest, by_id, DOM,
                                           jaccard, evaluator_run, SPLITS, validate_prediction)

RUN = "20261230-domain-pairs-v1"
OUT = run.OUT.parent / RUN


def alternatives(views):
    """Only observed labels. Consider subsetting, exact agreement, and a synthesized pair."""
    labels = sorted(set().union(*views))
    material = [d for d in labels if d != SAFE]
    return [frozenset([d]) for d in labels] + list(map(frozenset, combinations(material, 2)))


def exact_families(ans, views):
    return {fam for fam, row in zip(FAMILY, views) if frozenset(row) == ans}


def features(ans, views, near, ordered):
    cols = [len(ans) - 1, int(SAFE in ans), .6 * len(exact_families(ans, views))]
    cols.extend(.45 * indicators(ans))
    support = [len(families(views, d)) for d in ans]
    cols.extend([.5 * min(support), .5 * max(support), float(near @ indicators(ans)) / len(ans)])
    for j, v in enumerate(views):
        r = frozenset(v)
        cols.extend([float(r == ans), jaccard(r, ans) if r else 0, .7 * (ans < r),
                     .7 * bool(r and r < ans)])
        if ordered and j in (2, 3, 4):
            cols.extend([float(bool(v and v[0] in ans)), float(len(v) > 1 and v[1] in ans)])
    return np.asarray(cols, dtype=float)


def training_pairs(views, near, target, ordered):
    choices = alternatives(views)
    dist = [(a, b, jaccard(a, target) - jaccard(b, target)) for a, b in combinations(choices, 2)]
    mass = sum(abs(d) for _, _, d in dist)
    if not mass:
        return
    table = {a: features(a, views, near, ordered) for a in choices}
    for a, b, delta in dist:
        if delta:
            x = table[a] - table[b]
            w = abs(delta) / (2 * mass)
            yield x, int(delta > 0), w
            yield -x, int(delta < 0), w


def fit_ranker(views, near, labels, ordered):
    examples = [e for i, target in labels.items()
                for e in training_pairs(views[i], near[i], target, ordered)]
    x, y, weight = zip(*examples)
    args = dict(fit_intercept=False, max_iter=500, tol=1e-8)
    # The default regularizer has unit strength. No development tuning.
    return LogisticRegression(**args).fit(x, y, sample_weight=weight).coef_[0]


def compatible(old, new, level):
    return not (SAFE in old and level == 1 or SAFE in new and level > 1)


def accept(old, alt, views, level, margin, synthetic=False):
    if old == alt or margin <= np.log(3) or not compatible(old, alt, level):
        return old
    if any(len(families(views, d)) < 2 for d in alt - old):
        return old
    needed = int(not synthetic) if old < alt or SAFE in old else 2
    return alt if len(exact_families(alt, views)) >= needed else old


def specialist(old, level, views):
    offer = frozenset(views[2])
    if not offer or not compatible(old, offer, level) or len(exact_families(offer, views)) < 2:
        return old
    return offer


def secondary(old, views):
    if SAFE in old or len(old) != 1:
        return old
    proposed = {frozenset(v) for v in views[2:5]
                if len(v) == 2 and v[0] in old and len(families(views, v[1])) >= 2}
    return next(iter(proposed)) if len(proposed) == 1 else old


def classify(views, near, current, level, rankers):
    old = frozenset(current)
    choices = alternatives(views)

    def preference(ordered):
        w = rankers[ordered]
        def value(s):
            return features(s, views, near, ordered) @ w
        best = max([old, *choices], key=value)
        return best, value(best) - value(old)

    alt, margin = preference(True)
    raw, delta = preference(False)
    kept = accept(old, alt, views, level, margin)
    add = old < kept or SAFE in old
    return dict(candidate=kept, add=kept if add else old, correct=old if add else kept,
                free=alt, unordered=accept(old, raw, views, level, delta),
                synthetic=accept(old, alt, views, level, margin, synthetic=True),
                secondary=secondary(old, views), specialist=specialist(old, level, views))


def predict(cache):
    rows, controls, partitions, manifest, files = run.load()
    for p in (Path(__file__), Path(run.__file__), Path(model.__file__), Path(data.__file__),
              ROOT / "experiments/domain_lab/model.py", ROOT / "src/common.py", ROOT / "src/evaluate.py",
              OUT / "protocol.md", ROOT / "data/raw/train.jsonl", ROOT / "data/raw/dev.jsonl"):
        files[str(p.relative_to(ROOT))] = digest(p)
    record(OUT / "frozen.json", dict(run_id=RUN, anchor=run.ANCHOR, sources=files,
           external_cache={p.name: h for p, h in data.qwen.DIGESTS.items()},
           partitions=[dict(split=s, fit=f, query=q) for s, f, q in partitions],
           versions=dict(numpy=np.__version__, sklearn=run.sklearn.__version__)))
    ids = sorted(rows)
    pos = {i: j for j, i in enumerate(ids)}
    kernel = np.mean(data.kernels(cache, ids), axis=0)
    groups = [manifest[i]["scenario_group"] for i in ids]
    gold = by_id(ROOT / "data/raw/train.jsonl")
    out = {s: {} for s in SPLITS}
    for s, fit, query in partitions:
        check(set(fit).isdisjoint(query), "Overlapping targets")
        labels = {i: gold[i][DOM] for i in fit}
        ref = {pos[i]: labels[i] for i in fit}
        nn = model.neighbors(kernel, groups, ref, list(ref), [pos[i] for i in fit + query])
        local = {i: nn[pos[i]] for i in fit + query}
        rankers = {ordered: fit_ranker(rows, local, labels, ordered) for ordered in (True, False)}
        for i in query:
            check(i not in out[s], "Duplicate example")
            current, prior, level = controls[s][i]
            classified = classify(rows[i], local[i], current, level, rankers)
            out[s][i] = dict(any=current, prior=prior, **{a: sorted(v) for a, v in classified.items()})
            for value in out[s][i].values():
                validate_prediction({DOM: value}, "task2a")
    for s in SPLITS:
        check(out[s].keys() == controls[s].keys(), "Dropped cases")
        record(OUT / (s + "-predictions.json"), out[s])
    record(OUT / "sealed.json", {p.name: digest(p) for p in [OUT / "frozen.json",
                                                            *sorted(OUT.glob("*-predictions.json"))]})


def score():
    for name, h in json.loads((OUT / "sealed.json").read_text()).items():
        check(digest(OUT / name) == h, "Changed predictions")
    for name, h in json.loads((OUT / "frozen.json").read_text())["sources"].items():
        check(digest(ROOT / name) == h, "Source drift")
    groups = by_id(ROOT / "data/raw/split_manifest.jsonl")
    for s in SPLITS:
        rows = json.loads((OUT / (s + "-predictions.json")).read_text())
        ids = sorted(rows)
        w = run.weights(ids, groups)
        file = "data/raw/" + ("dev" if s == "dev" else "train") + ".jsonl"
        gold = by_id(ROOT / file)
        summary, scores = {}, {}
        for name in sorted(rows[ids[0]]):
            labels = {i: rows[i][name] for i in ids}
            config = dict(run_id=RUN, model="combined", arm=name, task="task2a", cohort=s,
                          split="dev" if s == "dev" else "train-cv", data_file=file,
                          excluded_ids=sorted(gold.keys() - labels.keys()), anchor=run.ANCHOR,
                          sealed_sha256=digest(OUT / "sealed.json"))
            folder = ROOT / "results/combined/task2a" / f"domain-refine-pairs-{name}-{s}" / RUN
            result = evaluator_run(folder, config, DOM, labels)
            scores[name] = np.array([jaccard(labels[i], gold[i][DOM]) for i in ids])
            value = result["task2a_mean_jaccard"]
            check(result["complete"] and abs(value - scores[name].mean()) < 1e-10, "Evaluator mismatch")
            summary[name] = dict(jaccard=value,
                                 changes=sum(set(labels[i]) != set(rows[i]["any"]) for i in ids))
        for name in scores:
            for ctrl in ("any", "prior"):
                summary[name]["vs_" + ctrl] = run.compare(w, scores[name] - scores[ctrl])
        record(OUT / (s + "-summary.json"), dict(n=len(ids), arms=summary, seed=731,
               groups=len({groups[i]["scenario_group"] for i in ids}), draws=5000))
        print(s, {k: round(r["jaccard"], 5) for k, r in summary.items()}, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache-root", type=Path, default=ROOT)
    p.add_argument("--score", action="store_true")
    args = p.parse_args()
    with threadpool_limits(limits=1):
        if args.score:
            score()
        else:
            predict(args.cache_root)
