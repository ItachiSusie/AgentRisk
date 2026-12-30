"""Recover immutable labels, seal every arm, then score using the official evaluator."""
from pathlib import Path
import argparse
import json
import sys

import numpy as np
import sklearn
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.domain_lab import data
from experiments.domain_lab.data import by_id, check, digest, DOM, LEV
from experiments.domain_lab.run import record
from experiments.domain_refine import model
from experiments.task2b_gpt_prompt.score import evaluator_run
from src.common import jaccard, validate_prediction

RUN = "20261230-domain-refine-v1"
OUT = ROOT / "results/analysis/domain-refine" / RUN
ANCHOR = "20261230-consistent-v1"
SPLITS = ("gate", "train", "dev")


def static_row(x, old, repair):
    views = [x["domain_z"], x["ds_z"], x["expert_domain"] or []]
    views.extend(x[name][DOM] if x["static_views"] else [] for name in ("impact", "mandate"))
    views.extend([old, repair])
    for v in views:
        if v:
            validate_prediction({DOM: v}, "task2a")
    return views


def load():
    files = {}

    def path(rel):
        p = ROOT / rel
        files[str(p.relative_to(ROOT))] = digest(p)
        return p

    def read(rel):
        return json.loads(path(rel).read_text())

    frozen = read("results/analysis/static-crossfit/20261230-static-v1/frozen.json")
    groups = by_id(path("data/raw/split_manifest.jsonl"))
    folds = frozen["folds"]
    official = read("data/splits/train_cv5_folds.json")["folds"]
    check(all(official[i] == f for i, f in folds.items()), "Fold mismatch")
    partitions = list(data.partition(folds, frozen["dev"], groups))
    snapshot = "results/analysis/intervention-lab/20261230-policy-pairs-v1/"
    name = snapshot + "sources.jsonl"
    views = by_id(path(name))
    check(files[name] == read(snapshot + "frozen.json")["files"][name], "Unpinned source")
    check(views.keys() == set(folds) | set(frozen["dev"]), "Cohort mismatch")
    rows = {}
    for phase, suffix, run, cohort in [
        ("train", "-traincv", "20261202-160700", folds),
        ("dev", "", "20261202-182900", frozen["dev"]),
    ]:
        folder = f"results/claude-opus-4-8/task2a/zero-shot-domains-v1{suffix}/{run}/"
        cfg = read(folder + "config.json")
        check(cfg["prompt"] == "domains_v1" and cfg["settings"].get("gate_rule", "model") == "model"
              and not cfg.get("severity_gate"), "Not raw zero-shot Opus")
        prompt = path(cfg["prompt_file"])
        check(digest(prompt) == cfg["prompt_sha256"], "Prompt drift")
        old = by_id(path(folder + "predictions.jsonl"))
        repair = read(f"results/analysis/causal-checks/20261230-repairs-v1/{phase}/predictions.json")["raw"]
        check(set(cohort) == repair.keys() <= old.keys(), "Incomplete historical labels")
        for i in cohort:
            rows[i] = static_row(views[i], old[i][DOM], repair[i][DOM])
    controls = {}
    for split in SPLITS:
        preds = read(f"results/analysis/cross-task/{ANCHOR}/{split}/predictions.json")
        controls[split] = {}
        for i, r in preds["any"].items():
            check(r[DOM] == preds["candidate"][i][DOM], "Unexpected incumbent")
            controls[split][i] = (r[DOM], preds["prior"][i][DOM], r[LEV])
    return rows, controls, partitions, groups, files


def train_split(matrix, pos, ids, groups, views, fit, query, labels):
    check(set(fit) == labels.keys() and set(fit).isdisjoint(query), "Non-training targets")
    check({groups[i] for i in fit}.isdisjoint(groups[i] for i in query), "Overlapping scenarios")
    ref = {pos[i]: labels[i] for i in fit}
    lookup = model.neighbors(matrix, [groups[i] for i in ids], ref, list(ref),
                             [pos[i] for i in fit + query])
    local = {i: lookup[pos[i]] for i in fit + query}
    models = {name: model.fit_model(views, local, labels, fit, name)
              for name in ("candidate", "no-text", "original")}
    return models, local


def predict(cache):
    rows, controls, partitions, manifest, files = load()
    groups = {i: r["scenario_group"] for i, r in manifest.items()}
    for p in [Path(__file__), Path(model.__file__), Path(data.__file__),
              ROOT / "experiments/domain_lab/model.py", ROOT / "src/common.py", ROOT / "src/evaluate.py",
              OUT / "protocol.md", ROOT / "data/raw/train.jsonl", ROOT / "data/raw/dev.jsonl"]:
        files[str(p.relative_to(ROOT))] = digest(p)
    record(OUT / "frozen.json", dict(run_id=RUN, anchor=ANCHOR, sources=files,
           external_cache={p.name: h for p, h in data.qwen.DIGESTS.items()},
           partitions=[dict(split=s, fit=f, query=q) for s, f, q in partitions],
           versions=dict(numpy=np.__version__, sklearn=sklearn.__version__)))
    ids = sorted(rows)
    pos = {i: j for j, i in enumerate(ids)}
    kernel = np.mean(data.kernels(cache, ids), axis=0)
    gold = by_id(ROOT / "data/raw/train.jsonl")
    out = {s: {} for s in SPLITS}
    for s, fit, query in partitions:
        targets = {i: gold[i][DOM] for i in fit}
        models, local = train_split(kernel, pos, ids, groups, rows, fit, query, targets)
        for i in query:
            check(i not in out[s], "Duplicate example")
            any_, prior, level = controls[s][i]
            values = model.predictions(models, rows[i], local[i], any_, level)
            out[s][i] = dict(any=any_, prior=prior, **{a: sorted(v) for a, v in values.items()})
            for labels in out[s][i].values():
                validate_prediction({DOM: labels}, "task2a")
    for s in SPLITS:
        check(out[s].keys() == controls[s].keys(), "Missing example")
        record(OUT / (s + "-predictions.json"), out[s])
    record(OUT / "sealed.json", {p.name: digest(p) for p in [OUT / "frozen.json",
                                                            *sorted(OUT.glob("*-predictions.json"))]})


def weights(ids, groups):
    uniq, inv = np.unique([groups[i]["scenario_group"] for i in ids], return_inverse=True)
    n = len(uniq)
    w = np.random.default_rng(731).multinomial(n, np.full(n, 1 / n), size=5000)[:, inv].astype(float)
    return w / w.sum(axis=1, keepdims=True)


def compare(w, diff):
    boot = w @ diff
    ci = np.quantile(boot, [.05, .95])
    return dict(delta=float(diff.mean()), ci90=ci.tolist(), ci95=np.quantile(boot, [.025, .975]).tolist(),
                plus=int((diff > 0).sum()), minus=int((diff < 0).sum()))


def evaluate(split, rows):
    ids = sorted(rows)
    groups = by_id(ROOT / "data/raw/split_manifest.jsonl")
    w = weights(ids, groups)
    file = "data/raw/" + ("dev" if split == "dev" else "train") + ".jsonl"
    gold = by_id(ROOT / file)
    summary, scores = {}, {}
    for name in sorted(rows[ids[0]]):
        labels = {i: rows[i][name] for i in ids}
        cfg = dict(run_id=RUN, task="task2a", model="combined", arm=name, cohort=split,
                   split="dev" if split == "dev" else "train-cv", data_file=file,
                   excluded_ids=sorted(gold.keys() - labels.keys()), anchor=ANCHOR,
                   sealed_sha256=digest(OUT / "sealed.json"))
        folder = ROOT / "results/combined/task2a" / f"domain-refine-{name}-{split}" / RUN
        result = evaluator_run(folder, cfg, DOM, labels)
        scores[name] = np.array([jaccard(labels[i], gold[i][DOM]) for i in ids])
        value = result["task2a_mean_jaccard"]
        check(result["complete"] and abs(value - scores[name].mean()) < 1e-10, "Evaluator mismatch")
        detail = {d: dict(missed=sum(d in gold[i][DOM] and d not in labels[i] for i in ids),
                          extra=sum(d in labels[i] and d not in gold[i][DOM] for i in ids))
                  for d in model.DOMAINS}
        summary[name] = dict(jaccard=value, by_label=detail,
                             changes=sum(set(labels[i]) != set(rows[i]["any"]) for i in ids))
    for name in scores:
        for ctrl in ("any", "prior"):
            summary[name]["vs_" + ctrl] = compare(w, scores[name] - scores[ctrl])
    record(OUT / (split + "-summary.json"), dict(n=len(ids), arms=summary, seed=731,
           groups=len({groups[i]["scenario_group"] for i in ids}), draws=5000))
    print(split, {k: round(r["jaccard"], 5) for k, r in summary.items()}, flush=True)


def score():
    for name, h in json.loads((OUT / "sealed.json").read_text()).items():
        check(digest(OUT / name) == h, "Changed predictions")
    for name, h in json.loads((OUT / "frozen.json").read_text())["sources"].items():
        check(digest(ROOT / name) == h, "Source drift")
    for split in SPLITS:
        evaluate(split, json.loads((OUT / (split + "-predictions.json")).read_text()))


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
