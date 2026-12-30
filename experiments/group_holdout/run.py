"""Select on 0/1 without gate labels. Freeze the selection before generating held-out predictions."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import fmean, median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import jaccard, validate_prediction
from experiments.group_holdout import score
from experiments.task2b_gpt_prompt.score import by_id
from harness.policy import decide

OUT = ROOT / score.ANALYSIS
OP = "claude-opus-4-8"
DS = "deepseek-v4.1-flash-1017-openrouter"
ASTRA = "codex-gpt-6.2-astra-ultra"
NONE = {"risk_severity": 1, "risk_domains": ["No Material Harm"], "risk_drivers": ["No Material Risk"]}
LEV, DOM, DRV = NONE
INT = "intervention"
COMMON = {
    "opus": (OP, "task1/zero-shot-rubric-v2-traincv-samples5/20261201-231600", LEV),
    "haiku": ("claude-haiku-5-5", "task1/zero-shot-rubric-v2-traincv-samples5/20261202-023000", LEV),
    "direct": (OP, "task1/zero-shot-direct-v0-traincv/20261201-210200", LEV),
}
TUNE = {
    "domains": (OP, "task2a/zero-shot-domains-v4-traincv/20261202-220100", DOM),
    "deepseek": (DS, "task2a/zero-shot-domains-v4-traincv/20261204-090244", DOM),
    "drivers": (OP, "task2b/zero-shot-drivers-v2-traincv/20261203-010400", DRV),
    "legacy": (OP, "task2b/zero-shot-drivers-v1-traincv/20261202-235100", DRV),
}
GATE = {
    "domains": (OP, "task2a/few-shot-tfidf-k10-domains-v4-traincv/20261202-224700", DOM),
    "deepseek": (DS, "task2a/few-shot-tfidf-k10-domains-v4-traincv/20261204-091131", DOM),
    "drivers": (OP, "task2b/few-shot-tfidf-k10-drivers-v2-traincv/20261203-014300", DRV),
    "legacy": (OP, "task2b/few-shot-tfidf-k10-drivers-v1-traincv/20261203-002700", DRV),
    "gated": (DS, "task2a/few-shot-tfidf-k10-domains-v4-traincv-sevgate-either/20261205-081620", DOM),
    "plain": (OP, "task3/zero-shot-facts-v1-traincv/20261203-024900", INT),
    "retrieved": (OP, "task3/few-shot-tfidf-k10-facts-v1-traincv/20261203-043500", INT),
}


def check(ok, problem):
    if not ok:
        raise ValueError(problem)


def lock(path, data, write):
    if write:
        with path.open("x") as f:
            f.write(data)
    else:
        check(path.read_text() == data, f"Reproduction mismatch: {path}")


def encoded(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def split_groups(folds, groups, blocked):
    by_group = {}
    for i, f in folds.items():
        check(f in range(5) and by_group.setdefault(groups[i], f) == f, "Scenario straddles folds")
    return {name: sorted(i for i, f in folds.items() if f in keep and groups[i] not in blocked)
            for name, keep in [("tune", {0, 1}), ("gate", {2, 3, 4})]}


class Inputs:
    def __init__(self):
        self.files = {}
        for f in (Path(__file__).resolve(), OUT / "protocol.md", Path(score.__file__),
                  "harness/policy.py", "data/policies/illustrative-v1.json", "src/common.py"):
            self.source(f)
        self.folds = self.read("data/splits/train_cv5_folds.json")["folds"]
        self.groups = {i: r["scenario_group"] for i, r in by_id(self.source(score.MANIFEST)).items()
                       if r["split"] == "train"}
        check(self.folds.keys() == self.groups.keys(), "Training ID mismatch")
        self.excluded = set()
        for model, suffix, _ in [*COMMON.values(), *TUNE.values(), *GATE.values()]:
            cfg = self.read(Path("results") / model / suffix / "config.json")
            check(cfg["split"] == "train-cv" and cfg["data_file"] == score.DATA, suffix)
            self.excluded.update(self.groups[i] for i in cfg.get("excluded_ids", []))
        cases = self.read("results/analysis/privacy-diagnosis/20261230-diagnosis-v1/diagnosis.json")["cases"]
        self.reviewed = {r["scenario_group"] for r in cases}
        self.ids = split_groups(self.folds, self.groups, self.excluded | self.reviewed)

    def source(self, path):
        path = ROOT / path
        self.files[str(path.relative_to(ROOT))] = sha256(path.read_bytes()).hexdigest()
        return path

    def read(self, path):
        return json.loads(self.source(path).read_text())

    def features(self, phase):
        tune = phase == "tune"
        ids = self.ids[phase]
        X = {i: {} for i in ids}
        def add(name, file, key):
            data = by_id(self.source(file))
            for i in ids:
                X[i][name] = data[i][key]

        for name, (model, suffix, key) in (COMMON | (TUNE if tune else GATE)).items():
            check(not tune or "/zero-shot-" in suffix, "Retrieval not allowed for tuning this source")
            add(name, Path("results") / model / suffix / "predictions.jsonl", key)

        run = "20261207-082826" if tune else "20261204-192141"
        add("astra", f"results/{ASTRA}/task1/zero-shot-facts-v5/{run}/predictions.jsonl", LEV)
        for name, key, origin in (("domains", DOM, "task2a-gpt-prompt/20261204-astra-ultra-direct-effect"),
                                  ("drivers", DRV, "task2b-gpt-prompt/20261204-astra-ultra-auth-scope")):
            base = Path("results/analysis")
            folder = (base / "severity-override/20261207-astra-ultra/tune" / name if tune
                      else base / origin / "gate")
            shots = by_id(self.source(folder / "input-index.jsonl"))
            for i in ids:
                pool = shots[i]["shot_ids"]
                check(len(set(pool)) == len(pool) == 10 and
                      all(self.folds[j] != self.folds[i] and (not tune or self.folds[j] in (0, 1))
                          for j in pool), f"Example overlap: {i}")
            add("astra_" + name, folder / ("predictions.jsonl" if tune else "baseline.jsonl"), key)
        return X


def medoid(values, weights):
    """Choose an actual prediction with maximal weighted agreement. Listed order breaks ties."""
    return max(values, key=lambda v: sum(w * jaccard(v, y) for y, w in zip(values, weights)))


def options(x):
    levels = [x["opus"], x["haiku"], x["astra"]]
    domains = [x["domains"], x["deepseek"], x["astra_domains"]]
    drivers = [x["drivers"], x["legacy"], x["astra_drivers"]]
    opinions = {LEV: levels, DOM: domains, DRV: drivers}
    # Give each task one vote, regardless of how often a model was sampled.
    safe = sum(v.count(NONE[field]) >= 2 for field, v in opinions.items()) >= 2
    alternatives = {
        LEV: {"opus": levels[0], "median": median(levels),
              "confirmed": levels[1] if levels[1] == x["direct"] else levels[0]},
        DOM: {"opus": domains[0], "deepseek": domains[1], "astra": domains[2],
              "consensus": medoid(domains, [1, 1, 1]), "weighted": medoid(domains, [2, 2, 1])},
        DRV: {"opus": drivers[0], "legacy": drivers[1], "astra": drivers[2],
              "consensus": medoid(drivers, [1, 1, 1]), "weighted": medoid(drivers, [2, 1, 2])},
    }
    for key, recipes in alternatives.items():
        risk = [v for v in opinions[key] if v != NONE[key]]
        for name, original in list(recipes.items()):
            clear = NONE[key] if safe else original
            recipes[name + "_clear"] = clear
            # Restore only a value that a source actually predicted.
            recipes[name + "_both"] = risk[0] if not safe and clear == NONE[key] and risk else clear
    return alternatives

def fit(X, gold, folds):
    choices = {i: options(x) for i, x in X.items()}
    report = {}
    for field in NONE:
        scores = {}
        for key in next(iter(choices.values()))[field]:
            loss = {0: [], 1: []}
            for i, candidates in choices.items():
                pred, ref = candidates[field][key], gold[i][field]
                loss[folds[i]].append(abs(pred - ref) if field == LEV else 1 - jaccard(pred, ref))
            a, b = [fmean(v) for v in loss.values()]
            scores[key] = dict(fold0=a, fold1=b, loss=(a+b)/2 + abs(a-b)/4)
        best = min(scores, key=lambda k: (round(scores[k]["loss"], 12),
                                          int(k.endswith("_clear")) + 2*int(k.endswith("_both"))))
        report[field] = dict(selected=best, losses=scores)
    return report


def predictions(x, chosen):
    variants = options(x)
    fields = {key: variants[key][chosen[key]["selected"]] for key in NONE}
    validate_prediction(fields)
    result = decide(*(fields[k] for k in NONE))[0]
    # When neither secondary source corroborates the other, retain the retrieved decision.
    vote = x["plain"] if x["plain"] == result else x["retrieved"]
    original = {LEV: x["opus"], DOM: x["domains"], DRV: x["drivers"], INT: x["plain"]}
    return {"base": original, "strong": {**original, DOM: x["gated"], INT: x["retrieved"]},
            "candidate": {**fields, INT: vote}, "replay": {**fields, INT: result}}


def freeze(write=False):
    inp = Inputs()
    X = inp.features("tune")
    gold = by_id(inp.source("data/raw/train_tune_01.jsonl"))
    check(gold.keys() == {i for i, f in inp.folds.items() if f in (0, 1)}, "Tuning set changed")
    chosen = fit(X, gold, inp.folds)
    summary = dict(run_id=score.RUN_ID, selected=chosen, ids=inp.ids,
                   fold_counts={s:dict(Counter(inp.folds[i] for i in ids)) for s, ids in inp.ids.items()},
                   groups={s:len({inp.groups[i] for i in ids}) for s, ids in inp.ids.items()},
                   calibrated=sorted(inp.excluded), reviewed=sorted(inp.reviewed), files=inp.files)
    lock(OUT / "selection.json", encoded(summary), write)
    print("Selection", {k: v["selected"] for k, v in chosen.items()}, summary["fold_counts"], summary["groups"])
    return inp, chosen


def predict(write=False):
    inp, chosen = freeze(False)
    X = inp.features("gate")
    rows = [dict(arm=arm, example_id=i, **r) for i, x in X.items()
            for arm, r in predictions(x, chosen).items()]
    payload = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
    lock(ROOT / score.SOURCE, payload, write)
    manifest = dict(run_id=score.RUN_ID, files=inp.files, predictions_sha256=sha256(payload.encode()).hexdigest())
    lock(OUT / "manifest.json", encoded(manifest), write)
    print("Predictions", len(X), "cases,", len(rows), "rows")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--select", action="store_true", help="Write the frozen selection once")
    group.add_argument("--predict", action="store_true", help="Write predictions from the locked selection")
    args = p.parse_args()
    if args.select:
        freeze(True)
    else:
        predict(args.predict)
