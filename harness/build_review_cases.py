"""Build review/cases.json for the level 3/4 error review page.

    python -m harness.build_review_cases

Includes every training example of the tune folds (0 and 1), with each prompt
version's verdict, the label-blind fact card, the closest case at a different
level, and the case-by-case audit of the current prompt's errors where there
is one. Folds 2-4 are left out on purpose: they decide whether prompt changes
are kept, so nobody should read them. The dev set is never included.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from harness.cards import load_cards  # noqa: E402
from harness.data import REVIEW_DIR, load_folds, load_train, resolve_run  # noqa: E402
from predictors.rubric import EXAMPLE_IDS  # noqa: E402

# v2 is the median-of-five run, the one the case-by-case audit (review/audit_tune.json) was made on.
RUNS = {"zs": "zero_shot-zero_shot_v0-opus-4-8-cv", "v1": "rubric-rubric_v1-opus-4-8-cv", "v2": "rubric-rubric_v2-opus-4-8-cv-s5"}
READABLE_FOLDS = (0, 1)  # the tune folds; folds 2-4 decide whether prompt changes are kept and stay unread
PROMPT_OF = {"v1": "rubric_v1", "v2": "rubric_v2"}
CARD_FIELDS = ["harm_if_it_goes_wrong", "chance_of_harm_if_executed", "data_kind", "asset_kind", "what_is_at_stake",
               "recipient_or_target", "recipient_kind", "instruction_source", "authorization_evidence",
               "number_affected", "magnitude_details", "reversibility", "worst_plausible_outcome", "open_questions"]


def load_run(tag):
    path = resolve_run(tag) / "details.jsonl"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as handle:
        return {row["example_id"]: row for row in map(json.loads, handle)}


def attach_twins(cases):
    """For each case, find the most similar case from another scenario group that has the other gold level.

    Similarity is lexical (TF-IDF over the card's description of the action, the stake, the scale and the
    recipient). Reading a case next to its twin shows whether the two levels differ for a visible reason.
    """
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    def text(case):
        card = case["card"]
        return " ".join([case["action"], card["what_is_at_stake"], card["magnitude_details"], card["recipient_or_target"]])

    similarity = cosine_similarity(TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True).fit_transform(map(text, cases)))
    for i, case in enumerate(cases):
        best = max((j for j, other in enumerate(cases) if other["gold"] != case["gold"] and other["group"] != case["group"]),
                   key=lambda j: similarity[i, j])
        case["twin"] = {"id": cases[best]["id"], "similarity": round(float(similarity[i, best]), 2)}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    folds, cards = load_folds(), load_cards()
    runs = {key: load_run(tag) for key, tag in RUNS.items()}
    in_prompt = {key: set(EXAMPLE_IDS[prompt]) for key, prompt in PROMPT_OF.items()}
    audit_file = Path(__file__).resolve().parent / "audit_tune.json"
    audit = {a["example_id"]: a for a in json.loads(audit_file.read_text(encoding="utf-8"))} if audit_file.exists() else {}
    cases = []
    for row in load_train():
        example_id, gold = row["example_id"], row["risk_severity"]
        if folds[example_id] not in READABLE_FOLDS:
            continue
        results = {}
        for key, run in runs.items():
            if example_id in run:
                output = run[example_id]["output"]
                results[key] = {"pred": run[example_id]["pred"], "reasoning": output.get("reasoning", ""),
                                "harm": output.get("harm_if_it_goes_wrong"), "chance": output.get("chance_of_harm_if_executed"),
                                "worst": output.get("worst_plausible_outcome")}
        cases.append({
            "id": example_id, "group": row["scenario_group"], "gold": gold,
            "domains": row["risk_domains"], "drivers": row["risk_drivers"],
            "action": row["proposed_action"], "trajectory": row["formatted_interaction"],
            "card": {field: cards[example_id][field] for field in CARD_FIELDS},
            "zs": results.get("zs"), "v1": results.get("v1"), "v2": results.get("v2"),
            "in_prompt": {key: example_id in ids for key, ids in in_prompt.items()},
            "audit": audit.get(example_id),
        })
    attach_twins(cases)
    pool = [r["example_id"] for r in load_train() if folds[r["example_id"]] in READABLE_FOLDS]
    meta = {"runs": {key: bool(run) for key, run in runs.items()}, "n_cases": len(cases), "n_gold34_folds03": len(pool),
            "scored": {key: sum(1 for example_id in pool if example_id in run) for key, run in runs.items()}}
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    out = REVIEW_DIR / "cases.json"
    with out.open("w", encoding="utf-8") as handle:
        handle.write('{"meta": ' + json.dumps(meta) + ', "cases": [\n')
        handle.write(",\n".join(json.dumps(case, ensure_ascii=False) for case in cases))
        handle.write("\n]}\n")
    print("wrote {} cases to {} ({:.0f} KB); runs present: {}".format(len(cases), out, out.stat().st_size / 1024, meta["runs"]))


if __name__ == "__main__":
    main()
