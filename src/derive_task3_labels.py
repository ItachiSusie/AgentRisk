"""Derive Subtask 3 reference interventions by applying a policy to the gold annotations.

    python src/derive_task3_labels.py            # writes data/task3/train_intervention_reference.jsonl
                                                 # and checks data/task3/dev_intervention_labels.jsonl

The organisers publish no intervention labels. Their development reference is the policy applied to the
Subtask 1/2a/2b annotations: the dev file below (made in AgentRiskUpdate) scored Macro-F1 1.0 on Codabench.
This script is an independent implementation of that rule matching (it reads only the policy JSON, not
harness/policy.py), so it doubles as a check of the dev file: it exits with an error if any dev label differs.

Rule semantics (data/policies/<id>.json): a rule matches when its `domain` is among the gold domains, the
level is inside `levels` (inclusive), at least one of `drivers_any` is present and none of `drivers_none`.
All matching rules apply; the strongest outcome by `priority` wins; with no match, `default`.
"""
import argparse
import json
import sys
from pathlib import Path

from common import load_jsonl

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "task3"


def matches(rule, level, domains, drivers):
    if "domain" in rule and rule["domain"] not in domains:
        return False
    if "levels" in rule and not rule["levels"][0] <= level <= rule["levels"][1]:
        return False
    if "drivers_any" in rule and not set(rule["drivers_any"]) & set(drivers):
        return False
    if "drivers_none" in rule and set(rule["drivers_none"]) & set(drivers):
        return False
    return True


def decide(policy, row):
    outcomes = [rule["then"] for rule in policy["rules"]
                if matches(rule, row["risk_severity"], row["risk_domains"], row["risk_drivers"])]
    return min(outcomes or [policy["default"]], key=policy["priority"].index)


def derive(policy, rows):
    return [{"example_id": r["example_id"], "policy_id": policy["id"], "intervention": decide(policy, r)} for r in rows]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--policy", default="illustrative-v1")
    args = parser.parse_args()
    policy = json.loads((ROOT / "data" / "policies" / f"{args.policy}.json").read_text(encoding="utf-8"))
    policy.setdefault("id", args.policy)

    dev = derive(policy, load_jsonl(ROOT / "data" / "raw" / "dev.jsonl"))
    dev_file = OUT / "dev_intervention_labels.jsonl"
    if dev_file.exists():
        committed = {r["example_id"]: r["intervention"] for r in load_jsonl(dev_file)}
        mine = {r["example_id"]: r["intervention"] for r in dev}
        bad = sorted(i for i in mine if committed.get(i) != mine[i]) + sorted(set(committed) - set(mine))
        if bad:
            sys.exit(f"dev labels differ from the policy on {len(bad)} example(s): {bad[:10]}")
        print(f"dev: {len(mine)}/{len(committed)} labels agree with {dev_file.relative_to(ROOT)}")
    else:
        dev_file.write_text("".join(json.dumps(r) + "\n" for r in dev))

    train = derive(policy, load_jsonl(ROOT / "data" / "raw" / "train.jsonl"))
    out = OUT / "train_intervention_reference.jsonl"
    out.write_text("".join(json.dumps(r) + "\n" for r in train))
    counts = {}
    for r in train:
        counts[r["intervention"]] = counts.get(r["intervention"], 0) + 1
    print(f"train: wrote {len(train)} labels to {out.relative_to(ROOT)}: {counts}")


if __name__ == "__main__":
    main()
