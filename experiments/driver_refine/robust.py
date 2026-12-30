"""Compare answers before and after dropping any one group of opinions."""
from collections import Counter
import json
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from common import jaccard
from experiments.evidence_pairs import bank
from experiments.driver_refine import rules
from experiments.driver_refine.run import by_id, check, execute, score

RUN = "20261230-refine-v3"
PAIRS = frozenset(frozenset(labels) for labels in bank.ANS.values())


def fixed_bank():
    plan = bank.OUT / "requests.json"
    files = [Path(__file__), Path(bank.__file__), plan]
    manifest = by_id(score.GROUP_FILE)
    folds = json.loads((ROOT / "data/splits/train_cv5_folds.json").read_text())["folds"]
    confident = {}
    seen = set()
    for k, job in json.loads(plan.read_text())["keys"].items():
        examples = job["examples"]["A"] + job["examples"]["S"]
        check(all(folds[i] in (0, 1) for i in examples), "Unexpected example pool")
        groups = {manifest[i]["scenario_group"] for i in examples}
        path = bank.OUT / "votes" / (k + ".json")
        files.append(path)
        result = json.loads(path.read_text())
        check(result["sha256"] == job["sha256"], "Request mismatch")
        check(set(result["item_types"]) <= {"agent_message", "reasoning"}, "Unexpected tools")
        check(job["targets"] == [a["example_id"] for a in result["answers"]], "Target mismatch")
        for a in result["answers"]:
            i = a["example_id"]
            check(i not in seen and manifest[i]["scenario_group"] not in groups, "Scenario collision")
            check(folds.get(i, -1) not in {folds[j] for j in examples}, "Fold collision")
            seen.add(i)
            if a["confidence"] == "strong" and a["index_valid"]:
                confident[i] = frozenset(bank.ANS[a["label"]])
    return confident, files


def pool(base, proposal, groups, drop):
    if base == rules.EMPTY or not proposal or proposal == base:
        return base
    if sum(proposal in group for group in groups) < 2:
        return base
    choices = {s for group in groups for s in group}
    utilities = {s: [mean(jaccard(s, v) for v in g) for g in groups] for s in choices}
    if any(sum(v) >= sum(utilities[proposal]) - 1e-12 for s, v in utilities.items() if s != proposal):
        return base
    margins = [a - b for a, b in zip(utilities[proposal], utilities[base])]
    if drop and sum(margins) - max(margins) <= 1e-12:
        return base
    return proposal


def decide(anchor, row, causal_vote, selected_votes, bank_vote):
    base = frozenset(anchor)
    causal = rules.quoted(causal_vote)
    retrieved = [v for x in selected_votes.values() if (v := rules.quoted(x))]
    views = rules.older_views(row)
    groups = [[base], [views["opus"]], [causal], retrieved,
              [views["expert"], views["retrieved"]], [views["impact"], views["mandate"]]]
    groups = [list(filter(bool, g)) for g in groups if any(g)]
    evidence = [*groups]
    if base in PAIRS and bank_vote in PAIRS:
        evidence.append([bank_vote])
    robust = pool(base, causal, evidence, True)
    counts = Counter(v for g in evidence for v in set().union(*g))
    retained = {v for v in base if counts[v] >= 2}
    boundary = base in PAIRS and causal in PAIRS
    bounded = causal if boundary and causal == bank_vote else base
    separate = rules.exact(base, causal, retrieved, views)
    if boundary:
        separate = bounded if sum(causal in g for g in evidence) >= 3 else base
    agree = (base != rules.EMPTY and causal and retrieved.count(causal) >= 2
             and list(views.values()).count(causal) >= 2)
    return {
        "robust": robust,
        "pooled": pool(base, causal, evidence, False),
        "blind": pool(base, causal, groups, True),
        "common": robust if retained <= robust else base,
        "bounded": bounded,
        "separate": separate,
        "trim": causal if agree and len(causal) == 1 and causal < base else base,
        "extend": causal if agree and len(base) == 1 and base < causal else base,
    }


if __name__ == "__main__":
    bank_votes, provenance = fixed_bank()

    def method(anchor, row, causal, retrieved):
        return decide(anchor, row, causal, retrieved, bank_votes.get(row["example_id"]))

    execute(RUN, method, provenance)
