"""Stage 1 pilot sample (docs/factor-decomposition/01-task1.md §4 stage 1). No model call.

Stratified, fixed seed, from train_evolve, using the baseline run to pick boundary errors:
  gold 3: 15 (half misjudged by the baseline)    gold 4: 15 (half misjudged, not predicted 5)
  gold 1: 8   gold 2: 8   every gold 5   gold 4 predicted 5: up to 10
Writes <out>/sample.json with the ids and the stratum of each.
"""
import argparse
import random
from pathlib import Path

from factor_common import RESULTS, load_predictions, load_split, write_json


def take(rng, pool, n):
    pool = sorted(pool)
    rng.shuffle(pool)
    return pool[:n]


def stratified(gold, pred, seed=0, n3=15, n4=15, n1=8, n2=8, n45=10):
    rng = random.Random(seed)
    ids = sorted(set(gold) & set(pred))
    by = lambda g, cond: [i for i in ids if gold[i] == g and cond(pred[i])]
    strata = {}
    over5 = take(rng, by(4, lambda p: p == 5), n45)
    strata["gold4_pred5"] = over5
    for g, n in ((3, n3), (4, n4)):
        wrong = by(g, lambda p, g=g: p != g and p != 5)
        right = by(g, lambda p, g=g: p == g)
        w = take(rng, wrong, n // 2)
        strata[f"gold{g}_wrong"] = w
        strata[f"gold{g}_right"] = take(rng, right, n - len(w))
    strata["gold1"] = take(rng, by(1, lambda p: True), n1)
    strata["gold2"] = take(rng, by(2, lambda p: True), n2)
    strata["gold5"] = sorted(by(5, lambda p: True))
    flat = [i for v in strata.values() for i in v]
    assert len(flat) == len(set(flat)), "strata overlap"
    return strata


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--baseline-run", default="results/_smoke/task1/zero-shot-reason-v4/20261110-061504")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", required=True, help="pilot run dir, e.g. results/factor/task1/<ts>-pilot")
    args = p.parse_args()
    gold = {k: r["risk_severity"] for k, r in load_split("train_evolve").items()}
    strata = stratified(gold, load_predictions(args.baseline_run), seed=args.seed)
    ids = [i for v in strata.values() for i in v]
    write_json(Path(args.out) / "sample.json",
               {"seed": args.seed, "baseline_run": args.baseline_run, "n": len(ids),
                "strata": strata, "ids": ids})
    print({k: len(v) for k, v in strata.items()}, "total", len(ids))


if __name__ == "__main__":
    main()
