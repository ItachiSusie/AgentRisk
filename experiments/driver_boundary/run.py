"""Screen on folds 0/1, persist the selected rule, then evaluate it without reselection."""

from pathlib import Path
import argparse
import json
import sys

import numpy as np
import sklearn

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.driver_boundary.data import ROOT, OUT, RUN, DRV, Dataset, check, digest
from experiments.driver_boundary.models import AUTHORITY, LIMIT, estimate, predict
from experiments.task2b_gpt_prompt.score import evaluator_run
from common import jaccard

SOURCE = Path(__file__).resolve().parent
METRIC = "task2b_mean_jaccard"


def write(path, payload):
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    if path.exists():
        check(path.read_text() == text, f"Existing file is different: {path}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x") as f:
            f.write(text)


def fit(ds, split, labels):
    state = {}
    tr, test = ds.ids["train"], ds.ids[split]
    if split in ("tune", "train"):
        partitions = [
            ([i for i in test if ds.folds[i] != f], [i for i in test if ds.folds[i] == f])
            for f in sorted({ds.folds[i] for i in test})
        ]
    else:
        partitions = [(ds.ids["tune"] if split == "gate" else tr, test)]
    for train_ids, test_ids in partitions:
        check(state.keys().isdisjoint(test_ids), "Repeated held-out fold")
        state.update(estimate(ds.X, {i: labels[i] for i in train_ids}, test_ids, ds.groups))
    check(state.keys() == set(test), "Incomplete holdout")
    return state


def score(split, arm, pred, excluded):
    config = dict(
        model="combined",
        run_id=RUN,
        arm=arm,
        task="task2b",
        cohort=split,
        split="dev" if split == "dev" else "train-cv",
        data_file="data/raw/dev.jsonl" if split == "dev" else "data/raw/train.jsonl",
        excluded_ids=sorted(excluded),
        protocol=str((OUT / "protocol.md").relative_to(ROOT)),
    )
    dest = ROOT / "results/combined/task2b" / f"driver-boundary-{arm}-{split}" / RUN
    metrics = evaluator_run(dest, config, DRV, {i: list(pred[i]) for i in sorted(pred)})
    check(metrics["complete"] and len(pred) == metrics["n_success"], "Scoring incomplete")
    return metrics[METRIC]


def select(arms):
    keys = sorted(k for k in arms if k not in ("base", "static", "vote", "strong"))
    return max(keys, key=lambda k: (min(arms[k]["fold_delta"].values()), arms[k]["mean"]))


def evaluate(ds, split, state, selected=None):
    ids = sorted(state)
    raw = {i: tuple(sorted(ds.X[i]["drivers"])) for i in ids}
    anchors, strong = (raw, None) if split == "tune" else ds.anchors(split)
    arms = predict(ds.X, state, anchors)
    if split != "tune":
        arms["strong"] = strong
        arms["candidate"] = arms[selected]
        arms["no-retrieval"] = predict(ds.X, state, raw)[selected]
    gold = ds.labels("dev" if split == "dev" else "train")

    def values(pred):
        return np.array([jaccard(pred[i], gold[i]) for i in ids])

    group, inv = np.unique([ds.groups[i] for i in ids], return_inverse=True)
    rng = np.random.default_rng(731)
    weights = rng.multinomial(len(group), np.ones(len(group)) / len(group), size=5000)[:, inv]
    weights = weights / weights.sum(axis=1, keepdims=True)
    folds = np.array([ds.folds.get(i, -1) for i in ids])
    answer = {}
    for k, pred in arms.items():
        mean = score(split, k, pred, gold.keys() - pred.keys())
        check(abs(mean - values(pred).mean()) < 1e-12, "Scoring mismatch")
        gap = values(pred) - values(arms["base"])
        boot = weights @ gap
        report = dict(
            mean=mean,
            delta=float(gap.mean()),
            improved=int((gap > 0).sum()),
            worse=int((gap < 0).sum()),
            ci90=np.quantile(boot, [0.05, 0.95]).tolist(),
            ci95=np.quantile(boot, [0.025, 0.975]).tolist(),
            fold_delta={str(f): float(gap[folds == f].mean()) for f in np.unique(folds)},
            auth_to_scope=sum(gold[i] == AUTHORITY and pred[i] == LIMIT for i in ids),
            scope_to_auth=sum(gold[i] == LIMIT and pred[i] == AUTHORITY for i in ids),
        )
        if strong:
            report["vs_strong"] = float((values(pred) - values(strong)).mean())
        answer[k] = report
    write(
        OUT / split / "summary.json",
        dict(run_id=RUN, split=split, n=len(ids), groups=len(group), arms=answer),
    )
    return answer


def freeze():
    paths = [SOURCE / name for name in ("data.py", "models.py", "run.py")] + [OUT / "protocol.md"]
    return dict(
        files={str(p.relative_to(ROOT)): digest(p) for p in paths},
        python=sys.version.split()[0],
        numpy=np.__version__,
        sklearn=sklearn.__version__,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-root", type=Path, default=ROOT)
    parser.add_argument("phase", choices=("screen", "assess", "verify"))
    args = parser.parse_args()
    lock = OUT / "frozen.json"
    selection = OUT / "selection.json"
    if args.phase == "screen":
        write(lock, freeze())
    check(freeze() == json.loads(lock.read_text()), "Experiment inputs or code changed")
    ds = Dataset(args.cache_root)
    ds.features("tune")
    labels = ds.labels("train")
    if args.phase in ("screen", "verify"):
        ds.load_vectors()
        summary = evaluate(ds, "tune", fit(ds, "tune", labels))
        winner = select(summary)
        write(
            selection,
            dict(selected=winner, tuning=summary[winner], sources=ds.files, code=digest(lock), run_id=RUN),
        )
        print("Selected", winner, summary[winner], flush=True)
    if args.phase in ("assess", "verify"):
        entry = json.loads(selection.read_text())
        check(entry["code"] == digest(lock), "Changed selection source")
        for k, v in entry["sources"].items():
            check(digest(ds.path(k)) == v, f"Changed tuning source: {k}")
        winner = entry["selected"]
        ds.features("gate")
        ds.features("dev")
        ds.load_vectors()
        states = {s: fit(ds, s, labels) for s in ("gate", "train", "dev")}
        for split, state in states.items():
            results = evaluate(ds, split, state, winner)
            print(split, "base", results["base"]["mean"], "candidate", results["candidate"], flush=True)
        write(OUT / "inputs.json", dict(run_id=RUN, selection=digest(selection), sources=ds.files))


if __name__ == "__main__":
    main()
