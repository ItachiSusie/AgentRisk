"""Which fact causes the intervention errors of a Subtask 3 run?

    python -m harness.facts intervention-facts_v1-opus-4-8-cv
    python -m harness.facts RUN --folds gate                           # the folds that decide whether a change is kept
    python -m harness.facts RUN --policy illustrative-v1 --errors     # list the wrong tune-fold examples too

The intervention is the policy applied to three predicted facts, so every wrong intervention traces
back to a wrong level, domain or driver. For a training run this prints

  - how good each fact is on its own terms (the Subtask 1, 2a and 2b metrics);
  - Macro-F1 when one fact, or two, are replaced by the annotation ("what would fixing it buy");
  - for each wrong intervention, the smallest set of facts whose annotation repairs it.

It reads the first draw of each example from runs/<tag>/details.jsonl. The same model outputs can be
scored under another policy with --policy, without asking the model again.

--errors lists examples from the tune folds (0-1) only, whatever --folds says: the gate folds decide
whether a change is kept, and nobody reads their errors (see harness/gate.py).
"""
import argparse
import itertools
import json
import sys
from collections import Counter

from predictors.intervention import facts_of

from . import policy, tasks
from .data import ROOT, resolve_run, load_folds, load_train
from .gate import FOLD_SETS, TUNE_FOLDS
from .scoring import format_interventions_report, score_interventions

FACTS = ("level", "domains", "drivers")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run", help="run folder under runs/")
    parser.add_argument("--policy", default=policy.DEFAULT_POLICY)
    parser.add_argument("--folds", choices=sorted(FOLD_SETS), default="all", help="score only these folds")
    parser.add_argument("--errors", action="store_true",
                        help="list each wrong tune-fold example with predicted and annotated facts")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    with (resolve_run(args.run) / "details.jsonl").open(encoding="utf-8") as handle:
        details = [row for row in map(json.loads, handle) if row["output"]]  # refused-default rows have no facts
    fold_of = load_folds()
    details = [row for row in details if fold_of[row["example_id"]] in FOLD_SETS[args.folds]]
    train = {row["example_id"]: row for row in load_train()}
    examples = [train[row["example_id"]] for row in details]
    gold_facts = {i: (row["risk_severity"], sorted(row["risk_domains"]), sorted(row["risk_drivers"])) for i, row in train.items()}
    pred_facts = {row["example_id"]: facts_of(row["output"]) for row in details}
    decide = lambda facts: policy.decide(*facts, policy_id=args.policy)[0]
    reference = {row["example_id"]: decide(gold_facts[row["example_id"]]) for row in examples}

    def with_gold(example_id, which):
        """The predicted facts with the facts at positions `which` replaced by the annotation."""
        return tuple(gold_facts[example_id][k] if k in which else pred_facts[example_id][k] for k in range(3))

    def macro_f1(which):
        return score_interventions(examples, reference, {i: decide(with_gold(i, which)) for i in pred_facts})["macro_f1"]

    n = len(details)
    jaccard = tasks.jaccard
    print("{}  under policy {}  ({} folds, {} examples, first draw)".format(args.run, args.policy, args.folds, n))
    print("\nthe facts on their own terms")
    print("  level    MAE {:.4f}   exact {:.3f}".format(
        sum(abs(gold_facts[i][0] - pred_facts[i][0]) for i in pred_facts) / n,
        sum(gold_facts[i][0] == pred_facts[i][0] for i in pred_facts) / n))
    for k, name in ((1, "domains"), (2, "drivers")):
        print("  {}  Jaccard {:.4f}   exact {:.3f}".format(
            name, sum(jaccard(gold_facts[i][k], pred_facts[i][k]) for i in pred_facts) / n,
            sum(gold_facts[i][k] == pred_facts[i][k] for i in pred_facts) / n))

    print("\nMacro-F1 of the intervention when facts are taken from the annotation")
    print("  {:28s} {:.4f}".format("none (the run as it is)", macro_f1(())))
    for size in (1, 2):
        for which in itertools.combinations(range(3), size):
            print("  {:28s} {:.4f}".format(" + ".join(FACTS[k] for k in which), macro_f1(which)))

    wrong = [i for i in sorted(pred_facts) if decide(pred_facts[i]) != reference[i]]
    repairs = Counter()
    repaired_by = {}
    for i in wrong:
        for size in (1, 2, 3):
            fixes = [which for which in itertools.combinations(range(3), size) if decide(with_gold(i, which)) == reference[i]]
            if fixes:
                break
        repaired_by[i] = " or ".join(" + ".join(FACTS[k] for k in which) for which in fixes)
        repairs[repaired_by[i]] += 1
    print("\n{} wrong interventions; smallest set of facts whose annotation repairs each".format(len(wrong)))
    for name, count in repairs.most_common():
        print("  {:3d}  {}".format(count, name))

    print("\n" + format_interventions_report(
        score_interventions(examples, reference, {i: decide(pred_facts[i]) for i in pred_facts}), aggregate_only=True))
    if args.errors:
        show = lambda facts: "level {} | {} | {}".format(facts[0], " + ".join(facts[1]), " + ".join(facts[2]))
        print("\nwrong examples in the tune folds (reference <- predicted intervention)")
        for i in [i for i in wrong if fold_of[i] in TUNE_FOLDS]:
            print("  {}  {} <- {}   repair: {}".format(i, reference[i], decide(pred_facts[i]), repaired_by[i]))
            print("      annotated  " + show(gold_facts[i]))
            print("      predicted  " + show(pred_facts[i]))


if __name__ == "__main__":
    main()
