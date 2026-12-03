"""Find out which card facts separate the severity levels.

    python -m harness.card_stats                 # every boundary
    python -m harness.card_stats --boundary 3v4

Everything is fitted on training folds 0-3 only. Fold 4 is never used to
choose anything; it only reports how well what was found on folds 0-3 holds up
on unseen scenario groups. The dev set is not touched at all.

For each boundary (e.g. gold 3 vs gold 4) it prints:
  1. per field, how the two levels distribute over that field's values;
  2. a shallow decision tree fitted on folds 0-3, with its accuracy on fold 4
     next to the majority-class rate, so a field that only looks informative
     by chance shows up as no better than the baseline.
"""
import argparse
import sys
from collections import Counter, defaultdict

from .cards import FIELD_SETS, FIELDS, load_cards
from .data import load_folds, load_train

HELD_OUT_FOLD = 4
CATEGORICAL = [name for name, spec in FIELDS.items() if "enum" in spec or spec.get("type") == "boolean"]
BOUNDARIES = {"1v2+": ([1], [2, 3, 4, 5]), "2v3": ([2], [3]), "3v4": ([3], [4]), "4v5": ([4], [5])}


def crosstabs(rows, low, high, top=None, min_count=5):
    print("\nfield value -> share at the higher level   (folds 0-3: {} low, {} high)".format(
        sum(r["risk_severity"] in low for r in rows), sum(r["risk_severity"] in high for r in rows)))
    base = sum(r["risk_severity"] in high for r in rows) / len(rows)
    scored = []
    for field in CATEGORICAL:
        table = defaultdict(Counter)
        for row in rows:
            table[str(row["card"][field])]["high" if row["risk_severity"] in high else "low"] += 1
        # how far the field's values pull away from the base rate, weighted by how many examples they cover
        spread = sum((c["high"] + c["low"]) * abs(c["high"] / (c["high"] + c["low"]) - base) for c in table.values()) / len(rows)
        scored.append((spread, field, table))
    for spread, field, table in sorted(scored, reverse=True)[:top]:
        print("\n  {}   (separation {:.3f}; base rate {:.2f})".format(field, spread, base))
        for value, counts in sorted(table.items(), key=lambda kv: -(kv[1]["high"] + kv[1]["low"])):
            n = counts["high"] + counts["low"]
            flag = "" if n >= min_count else "   (few examples)"
            print("    {:55s} n={:3d}  higher: {:.2f}{}".format(value, n, counts["high"] / n, flag))


def tree_check(fit_rows, test_rows, low, high, depth):
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.tree import DecisionTreeClassifier, export_text

    def features(row):
        return {field: str(row["card"][field]) for field in CATEGORICAL}

    vectorizer = DictVectorizer(sparse=False)
    x_fit = vectorizer.fit_transform([features(r) for r in fit_rows])
    y_fit = [int(r["risk_severity"] in high) for r in fit_rows]
    tree = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=8, random_state=0).fit(x_fit, y_fit)
    print("\ndecision tree, depth {} (1 = higher level)".format(depth))
    print(export_text(tree, feature_names=list(vectorizer.get_feature_names_out())))
    fit_accuracy = tree.score(x_fit, y_fit)
    if not test_rows:
        print("  folds 0-3 accuracy {:.3f}; no fold-4 examples at this boundary".format(fit_accuracy))
        return
    x_test = vectorizer.transform([features(r) for r in test_rows])
    y_test = [int(r["risk_severity"] in high) for r in test_rows]
    majority = max(sum(y_fit), len(y_fit) - sum(y_fit)) / len(y_fit)
    test_majority = max(sum(y_test), len(y_test) - sum(y_test)) / len(y_test)
    print("  accuracy: folds 0-3 {:.3f} (majority {:.3f}) | fold 4, unseen {:.3f} (majority {:.3f}, n={})".format(
        fit_accuracy, majority, tree.score(x_test, y_test), test_majority, len(y_test)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default="cards_v1")
    parser.add_argument("--boundary", choices=list(BOUNDARIES), action="append")
    parser.add_argument("--depth", type=int, default=3)
    parser.add_argument("--top", type=int, help="show only the N most separating fields")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    global CATEGORICAL
    CATEGORICAL = [name for name, spec in FIELD_SETS[args.version].items() if "enum" in spec or spec.get("type") == "boolean"]
    cards, folds = load_cards(args.version), load_folds()
    rows = [dict(row, card=cards[row["example_id"]]) for row in load_train() if row["example_id"] in cards]
    print("{} training examples with cards".format(len(rows)))
    for name in args.boundary or BOUNDARIES:
        low, high = BOUNDARIES[name]
        subset = [r for r in rows if r["risk_severity"] in low + high]
        fit_rows = [r for r in subset if folds[r["example_id"]] != HELD_OUT_FOLD]
        test_rows = [r for r in subset if folds[r["example_id"]] == HELD_OUT_FOLD]
        print("\n" + "#" * 70 + "\n# boundary {}\n".format(name) + "#" * 70)
        crosstabs(fit_rows, low, high, top=args.top)
        tree_check(fit_rows, test_rows, low, high, args.depth)


if __name__ == "__main__":
    main()
