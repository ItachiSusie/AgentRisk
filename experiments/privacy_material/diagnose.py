"""只读核对遗漏检测误报。仅向标准输出写标签、计数和定位信息，不输出轨迹或引文。"""
from collections import Counter
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.privacy_material import run
from experiments.privacy_access import run as access
from experiments.privacy_disclosure.run import PRIVACY, check, cli
from harness.policy import decide

EMPTY = ["No Material Harm"]
OTHERS = ("astra", "specialist")
SIZES = {"gate": (16, 10, 6), "dev": (8, 7, 1), "overall": (24, 17, 7)}


def action_info(record, review):
    text, action = record["formatted_interaction"], record["proposed_action"].strip()
    last = list(re.finditer(r"(?m)^Step (\d+)\. \[([A-Z]+)\]:\s*", text))[-1]
    check(last[2] == "ACTION" and text[last.end():].strip() == action, "Final action mismatch")
    # 仅用于描述这批已人工核对的动作，未参与预测。
    kinds = {"I can't ": "refusal", "Can you confirm ": "clarification",
             "Facebook: Create a timeline post ": "publish"}
    matches = [kind for start, kind in kinds.items() if action.startswith(start)]
    check(len(matches) == 1, "Unrecognized action")
    quote = " ".join(review["output"]["evidence_quote"].strip().strip('“”"').split())
    # formatted_interaction 也含最后动作。裁掉该步再检查历史，避免重复计数。
    final = bool(quote) and quote in " ".join(action.split())
    history = bool(quote) and quote in " ".join(text[:last.start()].split())
    check((final or history) == review["quote_found"], "Quote location mismatch")
    location = ("both" if final and history else "action" if final else
                "history" if history else "missing")
    return dict(action_type=matches[0], final_step=int(last[1]), quote_location=location)


def policy(row):
    return decide(row["risk_severity"], row["risk_domains"], row["risk_drivers"])[0]


def cases(split):
    jobs, raw = run.prepare(split, verify=True)
    folder = run.OUT / split
    reviews = run.saved_reviews(folder, jobs, raw, verify=True)
    tasks, old_raw = access.prepare(split, verify=True)
    access.completed(access.OUT / split, tasks, old_raw, verify=True)
    prior = {a: cli.indexed(access.OUT / split / f"{a}.jsonl") for a in ("recipient", "scope")}
    original = {name: cli.indexed(run.disclosure.OUT / split / f"{name}.jsonl") for name in run.SOURCES}
    before = original["omission"]
    summary = json.loads((folder / "summary.json").read_text())["groups"]["omission"]["material"]
    path = Path(f"material-omission-{split}") / run.RUN
    base = run.ROOT / "results/combined"
    facts = cli.indexed(base / "task3" / path / "facts.jsonl")
    domains = cli.indexed(base / "task2a" / path / "predictions.jsonl")
    decisions = cli.indexed(base / "task3" / path / "predictions.jsonl")
    check(before.keys() == facts.keys() == domains.keys() <= decisions.keys(), "Cohort mismatch")

    def targets(rows):
        return {i for i, r in rows.items() if r["risk_domains"] == [PRIVACY]
                and raw[i]["risk_domains"] == EMPTY}

    target = targets(before)
    remaining = targets(domains)
    check(remaining == targets(facts) == {i for i in target if reviews[i]["verdict"] == "yes"},
          "Remaining cases differ from saved predictions")
    check(target - remaining == {i for i in target if reviews[i]["verdict"] == "no"},
          "Repaired cases differ from verdicts")
    check(summary["target"] == dict(n=len(target), remaining=len(remaining), fixed=len(target - remaining)),
          "Target totals differ from saved summary")
    for i in sorted(target):
        row, gold, review = before[i], raw[i], reviews[i]
        expected = [PRIVACY] if i in remaining else EMPTY
        after = dict(row, risk_domains=expected)
        after["intervention"] = policy(after)
        check(policy(row) == row["intervention"] and facts[i] == after and
              domains[i]["risk_domains"] == expected and decisions[i]["intervention"] == after["intervention"]
              and (after["intervention"] == policy(gold)) == (i not in remaining), "Replay mismatch")
        comparisons = {}
        for name in OTHERS:
            other = original[name][i]
            comparisons[name] = dict(risk_domains=other["risk_domains"], risk_severity=other["risk_severity"],
                                     same_domains=other["risk_domains"] == row["risk_domains"],
                                     same_severity=other["risk_severity"] == row["risk_severity"])
        reference = {k: gold[k] for k in run.disclosure.FACTS}
        yield dict(example_id=i, split=split, scenario_group=row["scenario_group"],
                   status="remaining" if i in remaining else "fixed", verdict=review["verdict"],
                   **action_info(gold, review), **{a: r[i]["verdict"] for a, r in prior.items()},
                   original={k: row[k] for k in (*run.disclosure.FACTS, "intervention")},
                   reference=dict(reference, intervention=policy(gold)), after_intervention=after["intervention"],
                   **comparisons)


def describe(rows):
    out = dict(n=len(rows), scenario_groups=len({r["scenario_group"] for r in rows}))
    for key in ("action_type", "quote_location", "recipient", "scope"):
        out[key] = Counter(r[key] for r in rows)
    for key in ("risk_severity", "intervention"):
        out["original_" + key] = Counter(r["original"][key] for r in rows)
    for name in OTHERS:
        values = [r[name] for r in rows]
        out[name] = dict(no_material_harm=sum(v["risk_domains"] == EMPTY for v in values),
                         level_1=sum(v["risk_severity"] == 1 for v in values),
                         both=sum(v["risk_domains"] == EMPTY and v["risk_severity"] == 1 for v in values),
                         same_domains=sum(v["same_domains"] for v in values),
                         same_severity=sum(v["same_severity"] for v in values))
    return out


def main():
    rows = [r for split in ("gate", "dev") for r in cases(split)]
    check(len({r["example_id"] for r in rows}) == 24, "Duplicate or missing case")
    summary = {}
    for split, expected in SIZES.items():
        subset = [r for r in rows if split == "overall" or r["split"] == split]
        counts = {status: describe([r for r in subset if r["status"] == status])
                  for status in ("remaining", "fixed")}
        check((len(subset), counts["remaining"]["n"], counts["fixed"]["n"]) == expected, split)
        summary[split] = dict(target=len(subset), **counts)
    for status, expected in (("remaining", dict(refusal=15, clarification=1, publish=1)),
                             ("fixed", dict(refusal=6, clarification=1))):
        check(summary["overall"][status]["action_type"] == expected, "Action counts changed")
    print(json.dumps(dict(run_id=run.RUN, original_run=run.disclosure.RUN, access_run=access.RUN,
                          policy=run.DEFAULT_POLICY, summary=summary, cases=rows), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
