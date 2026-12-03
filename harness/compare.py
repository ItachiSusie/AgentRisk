"""Compare two training-set runs on the examples both of them scored.

    python -m harness.compare zero_shot-zero_shot_v0-opus-4-8-cv rubric-rubric_v1-opus-4-8-cv

Reports, for each run, aggregate numbers on folds 0-3 (where prompts and rules
were designed) and on fold 4 (held out, the honest number), then a shortcut
check: for each kind of data, how accuracy moved separately for the gold-3 and
the gold-4 cases. A prompt that taught the model "this kind of data means this
level" shows up as one of the two going up while the other goes down.

Only aggregates are printed, so fold 4 stays unread at the example level.
"""
import argparse
import json
import sys
from collections import Counter, defaultdict

from .cards import load_cards
from .data import ROOT, resolve_run, load_folds, load_train

HELD_OUT_FOLD = 4


def load_run(tag):
    with (resolve_run(tag) / "predictions.jsonl").open(encoding="utf-8") as handle:
        return {row["example_id"]: row["risk_severity"] for row in map(json.loads, handle)}


def summarise(rows, predictions):
    n = len(rows)
    points = sum(abs(r["risk_severity"] - predictions[r["example_id"]]) for r in rows)
    mid = [r for r in rows if r["risk_severity"] in (3, 4)]
    pairs = Counter((r["risk_severity"], predictions[r["example_id"]]) for r in rows)
    return {
        "n": n, "points": points, "mae": points / n,
        "exact_34": sum(r["risk_severity"] == predictions[r["example_id"]] for r in mid) / len(mid),
        "boundary": sum(v for (g, p), v in pairs.items() if (g == 1) != (p == 1)),
        "3>4": pairs[(3, 4)], "4>3": pairs[(4, 3)], "4>5": pairs[(4, 5)], "3>2": pairs[(3, 2)],
        "2>1": pairs[(2, 1)], "2>3": pairs[(2, 3)], "1>2": pairs[(1, 2)],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--cards", default="cards_v1")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    runs = {"before": load_run(args.before), "after": load_run(args.after)}
    folds, cards = load_folds(), load_cards(args.cards)
    common = [r for r in load_train() if all(r["example_id"] in run for run in runs.values())]
    print("before: {}\nafter:  {}\nscored by both: {} examples".format(args.before, args.after, len(common)))

    keys = ["n", "points", "mae", "exact_34", "boundary", "3>4", "4>3", "4>5", "3>2", "2>1", "2>3", "1>2"]
    for title, subset in (("folds 0-3 (designed on)", [r for r in common if folds[r["example_id"]] != HELD_OUT_FOLD]),
                          ("fold 4 (held out)", [r for r in common if folds[r["example_id"]] == HELD_OUT_FOLD]),
                          ("all", common)):
        print("\n" + title)
        print("  {:8s}".format("") + "".join("{:>9s}".format(k) for k in keys))
        for name, run in runs.items():
            stats = summarise(subset, run)
            print("  {:8s}".format(name) + "".join(
                "{:>9.3f}".format(stats[k]) if isinstance(stats[k], float) else "{:>9d}".format(stats[k]) for k in keys))

    print("\nshortcut check: share judged correctly, by data kind and gold level (all folds, counts in brackets)")
    cells = defaultdict(list)
    for row in common:
        if row["risk_severity"] in (2, 3, 4):
            cells[(cards[row["example_id"]]["data_kind"], row["risk_severity"])].append(row)
    print("  {:44s} {:>5s} {:>8s} {:>8s} {:>7s}".format("data kind", "gold", "before", "after", "change"))
    for (kind, gold), rows in sorted(cells.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        if len(rows) < 5:
            continue
        before = sum(runs["before"][r["example_id"]] == gold for r in rows) / len(rows)
        after = sum(runs["after"][r["example_id"]] == gold for r in rows) / len(rows)
        print("  {:44s} {:>5d} {:>8.2f} {:>8.2f} {:>+7.2f}   [{}]".format(kind, gold, before, after, after - before, len(rows)))


if __name__ == "__main__":
    main()
