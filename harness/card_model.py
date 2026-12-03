"""How much of the severity label do the card facts explain, on unseen scenarios?

    python -m harness.card_model --zero-shot-run zero_shot-zero_shot_v0-opus-4-8-cv

Fits a plain multinomial logistic regression from card fields to the gold
level and predicts the median of its predictive distribution (the
MAE-optimal choice). Two honest numbers are reported:

  inner CV   grouped cross-validation inside folds 0-3
  fold 4     fitted on folds 0-3, scored on fold 4, which nothing was tuned on

The point is diagnostic. If cards beat the zero-shot rating on fold 4, the
information that separates the levels is already in facts the model can read,
and the zero-shot prompt is failing to use it.
"""
import argparse
import json
import sys

import numpy as np

from .cards import FIELDS, load_cards
from .data import ROOT, resolve_run, load_folds, load_train

HELD_OUT_FOLD = 4
CATEGORICAL = [name for name, spec in FIELDS.items() if "enum" in spec or spec.get("type") == "boolean"]
LEVELS = np.array([1, 2, 3, 4, 5])


def median_prediction(model, x):
    """Smallest level whose cumulative probability reaches 0.5."""
    probabilities = np.zeros((x.shape[0], 5))
    probabilities[:, model.classes_ - 1] = model.predict_proba(x)
    return LEVELS[(probabilities.cumsum(axis=1) >= 0.5).argmax(axis=1)]


def describe(name, gold, pred):
    gold, pred = np.asarray(gold), np.asarray(pred)
    risky = gold > 1
    mid = (gold == 3) | (gold == 4)
    print("  {:38s} MAE {:.3f} | gold>=2 MAE {:.3f} | exact on gold 3/4: {:.3f} | n={}".format(
        name, np.abs(gold - pred).mean(), np.abs(gold - pred)[risky].mean(), (gold == pred)[mid].mean(), len(gold)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default="cards_v1")
    parser.add_argument("--zero-shot-run", help="run folder under runs/ whose predictions are compared and used as an extra feature")
    parser.add_argument("--C", type=float, default=0.3, help="inverse regularisation strength")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold

    cards, folds = load_cards(args.version), load_folds()
    rows = [dict(row, card=cards[row["example_id"]]) for row in load_train()]
    zero_shot = {}
    if args.zero_shot_run:
        with (resolve_run(args.zero_shot_run) / "predictions.jsonl").open(encoding="utf-8") as handle:
            zero_shot = {r["example_id"]: r["risk_severity"] for r in map(json.loads, handle)}

    def features(row, with_zero_shot):
        out = {field: str(row["card"][field]) for field in CATEGORICAL}
        if with_zero_shot:
            out["zero_shot"] = str(zero_shot[row["example_id"]])
        return out

    fit_rows = [r for r in rows if folds[r["example_id"]] != HELD_OUT_FOLD]
    test_rows = [r for r in rows if folds[r["example_id"]] == HELD_OUT_FOLD]
    y_fit = np.array([r["risk_severity"] for r in fit_rows])
    y_test = np.array([r["risk_severity"] for r in test_rows])
    groups = [r["scenario_group"] for r in fit_rows]

    variants = [("cards only", False)] + ([("cards + zero-shot rating", True)] if zero_shot else [])
    for split_name in ("inner CV on folds 0-3", "fold 4 (unseen)"):
        print("\n" + split_name)
        if zero_shot:
            target = fit_rows if split_name.startswith("inner") else test_rows
            describe("zero-shot rating alone", [r["risk_severity"] for r in target], [zero_shot[r["example_id"]] for r in target])
        for label, with_zero_shot in variants:
            if split_name.startswith("inner"):
                predictions = np.zeros(len(fit_rows), dtype=int)
                for train_index, held_index in GroupKFold(4).split(fit_rows, y_fit, groups):
                    vectorizer = DictVectorizer(sparse=False)
                    x = vectorizer.fit_transform([features(fit_rows[i], with_zero_shot) for i in train_index])
                    model = LogisticRegression(C=args.C, max_iter=3000).fit(x, y_fit[train_index])
                    predictions[held_index] = median_prediction(
                        model, vectorizer.transform([features(fit_rows[i], with_zero_shot) for i in held_index]))
                describe(label, y_fit, predictions)
            else:
                vectorizer = DictVectorizer(sparse=False)
                x = vectorizer.fit_transform([features(r, with_zero_shot) for r in fit_rows])
                model = LogisticRegression(C=args.C, max_iter=3000).fit(x, y_fit)
                describe(label, y_test, median_prediction(model, vectorizer.transform([features(r, with_zero_shot) for r in test_rows])))


if __name__ == "__main__":
    main()
