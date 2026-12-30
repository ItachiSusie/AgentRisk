"""Conservative driver repair and fixed-policy flip accounting using static model inputs."""

from pathlib import Path
from collections import Counter
import argparse
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.driver_boundary.models import (
    ANSWERS,
    PAIRS,
    NONE,
    GROUND,
    UNTRUSTED,
    UTILITY,
    AUTHORITY,
    LIMIT,
)
from experiments.driver_boundary.data import ROOT, Dataset, check, digest, by_id, DOM, DRV, LEV
from experiments.driver_boundary.run import write, freeze
from experiments.driver_boundary import shared
from experiments.task2b_gpt_prompt.score import evaluator_run
from common import DRIVERS, jaccard, validate_prediction
from harness.policy import decide

RUN = "20261230-boundary-v3"
OUT = shared.OUT.parent / RUN
MASK = np.array([[int(k in ans) for k in DRIVERS] for ans in ANSWERS])
NO_HARM = ["No Material Harm"]


def utility(posterior):
    """Condition independent Bernoulli estimates on the legal answer set."""
    p = np.clip(np.array([posterior[k] for k in DRIVERS]), 1e-5, 1 - 1e-5)
    distribution = np.prod(np.where(MASK, p, 1 - p), axis=1)
    return (distribution / distribution.sum()) @ UTILITY


def fill(x, votes):
    domains = [x["domains"], x["deepseek"], x["expert_domain"]] + [
        x[k][DOM] for k in ("impact", "mandate") if x[k]
    ]
    positive = [r for r in domains if r and r != NO_HARM]
    if not positive or max(x[k] for k in ("opus", "haiku", "astra")) <= 1:
        return NONE
    real = Counter(v for v in votes if v and v != NONE)
    if not real:
        return NONE
    best, count = real.most_common(1)[0]
    if count >= 3:
        return best
    # Even a level-2 risk may need additional information.
    if sum(GROUND in v for v in votes) >= 2:
        return best if count >= 2 and GROUND in best else (GROUND,)
    return NONE


def choose(x, anchor, post, scores):
    votes = shared.sources(x)
    current = Counter(v for v in votes if v and v != NONE)
    best, count = current.most_common(1)[0] if current else (NONE, 0)
    quality = utility(post)
    gap = quality[ANSWERS.index(best)] - quality[ANSWERS.index(anchor)]
    candidate = anchor
    repair = fill(x, votes) if anchor == NONE else anchor
    joint = best if count >= 3 and gap >= 0.10 else anchor
    consensus = best if count >= 3 else anchor
    untrusted = anchor
    if anchor == NONE:
        candidate = repair
    else:
        if UNTRUSTED not in anchor and sum(UNTRUSTED in v for v in votes) >= 3:
            if count >= 2 and len(best) == 2 and UNTRUSTED in best and post[UNTRUSTED] >= 0.70:
                untrusted = best
        switch = joint in PAIRS and anchor in PAIRS and joint != anchor
        if joint != anchor and (not switch or count == 4):
            candidate = joint
        elif untrusted != anchor:
            candidate = untrusted
    pooled = shared.choose(x, anchor, post, scores)["pooled"]
    free = ANSWERS[int(np.argmax(quality))]
    return dict(
        base=anchor,
        pooled=pooled,
        fill=repair,
        consensus=consensus,
        projected=free,
        corroborated=joint,
        untrusted=untrusted,
        candidate=candidate,
    )


def predict(ds, split, labels):
    target = ds.ids[split]
    if split in ("train", "tune"):
        parts = [
            ([i for i in target if ds.folds[i] != f], [i for i in target if ds.folds[i] == f])
            for f in sorted({ds.folds[i] for i in target})
        ]
    else:
        parts = [(ds.ids["tune" if split == "gate" else "train"], target)]
    states = {}
    for train, test in parts:
        states.update(shared.fit(ds.X, {i: labels[i] for i in train}, test, ds.groups))
    check(states.keys() == set(target), "Missing prediction")
    static = {i: tuple(sorted(ds.X[i]["drivers"])) for i in target}
    anchors = static if split == "tune" else ds.anchors(split)[0]
    arms = {}
    for i in sorted(states):
        x = ds.X[i]
        pred = choose(x, anchors[i], *states[i])
        pred["static"] = static[i]
        pred["static-candidate"] = choose(x, static[i], *states[i])["candidate"]
        for k, v in pred.items():
            validate_prediction({DRV: list(v)}, "task2b")
            arms.setdefault(k, {})[i] = v
    return arms


def policy(ds, split, arms, gold):
    """Count the interventions changed by the driver alone under each frozen domain."""
    file = "fixed-level/20261230-routing-v1" if split != "train" else "protected-review/20261230-protected-v2"
    original = ds.lines(f"results/analysis/{file}/{split}/predictions.jsonl")

    def arm(key):
        return by_id([r for r in original if r["arm"] == key])

    base = arm("base" if split != "train" else "isolated")
    check(set(base) == set(ds.ids[split]), "Missing frozen fields")
    for i, x in base.items():
        check(set(x[DRV]) == set(arms["base"][i]), "Driver baseline differs")
    events = {}
    for name, domain in (("base", base), ("strong", arm("strong"))):
        effect = []
        for i, row in base.items():

            def action(s):
                return decide(row[LEV], domain[i][DOM], arms[s][i])[0]

            old, new = action("base"), action("candidate")
            if old != new:
                ref = gold[i]
                truth = decide(ref[LEV], ref[DOM], ref[DRV])[0]
                effect.append(dict(example_id=i, original=old, candidate=new, reference=truth))
        events[name] = effect
    return events


def evaluate(ds, split, arms):
    data = "dev" if split == "dev" else "train"
    gold = by_id(ds.lines(f"data/raw/{data}.jsonl"))
    ids = sorted(ds.ids[split])
    refs = {i: tuple(sorted(gold[i][DRV])) for i in ids}
    groups, inv = np.unique([ds.groups[i] for i in ids], return_inverse=True)
    weights = np.random.default_rng(731).multinomial(
        len(groups), np.ones(len(groups)) / len(groups), size=5000
    )[:, inv]
    weights = weights / weights.sum(axis=1, keepdims=True)
    metrics = {}
    for k, pred in arms.items():
        dest = ROOT / "results/combined/task2b" / f"driver-boundary-{k}-{split}" / RUN
        cfg = dict(
            model="combined",
            run_id=RUN,
            task="task2b",
            arm=k,
            cohort=split,
            split="dev" if data == "dev" else "train-cv",
            data_file=f"data/raw/{data}.jsonl",
            excluded_ids=sorted(gold.keys() - pred.keys()),
            protocol=str((OUT / "protocol.md").relative_to(ROOT)),
        )
        result = evaluator_run(dest, cfg, DRV, {i: list(pred[i]) for i in ids})
        check(result["complete"] and result["n_success"] == len(ids), "Missing score")
        vs = arms["static"] if k.startswith("static") else arms["base"]
        delta = np.array([jaccard(pred[i], refs[i]) - jaccard(vs[i], refs[i]) for i in ids])
        draws = weights @ delta
        metrics[k] = dict(
            mean=result["task2b_mean_jaccard"],
            delta=float(delta.mean()),
            improved=int((delta > 0).sum()),
            worse=int((delta < 0).sum()),
            ci90=np.quantile(draws, [0.05, 0.95]).tolist(),
            ci95=np.quantile(draws, [0.025, 0.975]).tolist(),
            auth_to_scope=sum(pred[i] == LIMIT and refs[i] == AUTHORITY for i in ids),
            scope_to_auth=sum(pred[i] == AUTHORITY and refs[i] == LIMIT for i in ids),
        )
    changes = policy(ds, split, arms, gold) if split != "tune" else None
    write(
        OUT / split / "summary.json",
        dict(arms=metrics, split=split, run_id=RUN, n=len(ids), groups=len(groups), policy_flips=changes),
    )
    print(split, "base", metrics["base"]["mean"], "candidate", metrics["candidate"], flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-root", type=Path, default=ROOT)
    args = parser.parse_args()
    code = freeze()
    for f in (Path(__file__).resolve(), Path(shared.__file__), OUT / "protocol.md"):
        code["files"][str(f.relative_to(ROOT))] = digest(f)
    ds = Dataset(args.cache_root)
    for section in ("tune", "gate", "dev"):
        ds.features(section)
    y = ds.labels("train")
    write(OUT / "frozen.json", dict(run_id=RUN, code=code, inputs=ds.files, primary="candidate"))
    results = {s: predict(ds, s, y) for s in ("tune", "gate", "train", "dev")}
    for s, arms in results.items():
        evaluate(ds, s, arms)
    write(OUT / "inputs.json", ds.files)


if __name__ == "__main__":
    main()
