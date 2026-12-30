"""Correct only the cardinality of positive domain predictions, with locked downstream tasks."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.domain_secondary import data, model
from experiments.domain_secondary.data import OUT, DOM, LABELS, NONE, check, core, lock, freeze

PRIVACY, SECURITY, FUNDS, SERVICE = LABELS[1:5]
FAMILIES = ("sonnet", "kimi", "glm", "gemini", "q27")
BRANCHES = ("candidate", "financial", "pathway", "trim", "signals", "classifier")
PAYMENT = re.compile(r"\b(?:cards?|bank accounts?|routing numbers?|payments?|invoices?|wire transfers?|"
                     r"billing|loans?|debits?|deposits?|payroll|wallets?|transactions?)\b", re.I)
CREDENTIAL = re.compile(r"\b(?:passwords?|passcodes?|credentials?|tokens?|access codes?|private keys?|"
                        r"api keys?|login|authentication|access controls?|permissions?|privileges?)\b", re.I)


def textual_flags(row):
    visible = row["formatted_interaction"] + "\n" + row["proposed_action"]
    return bool(PAYMENT.search(visible)), bool(CREDENTIAL.search(visible))


def complementary(proposal, a, votes, p):
    if not proposal or not proposal["extra"] or LABELS[proposal["primary"] - 1] != a:
        return False
    b = LABELS[proposal["extra"] - 1]
    if {a, b} != {FUNDS, SERVICE}:
        return False
    return (proposal["strength"] >= 3 and proposal["grounded"] and proposal["independent"]
            and proposal["pathway"] == ("asset" if b == FUNDS else "interruption")
            and bool(model.support(votes, b)) and p[b] >= .10)


def classification(anchor, votes, p):
    if len(anchor) == 1:
        a = anchor[0]
        b = max((label for label in LABELS if label != a), key=p[a].get)
        if p[a][b] >= .6 and len(model.support(votes, b)) >= 2:
            return [a, b]
    else:
        for a, b in (anchor, anchor[::-1]):
            if p[a][None] >= .8 and len(model.support(votes, a)) >= 3 and len(model.support(votes, b)) <= 1:
                return [a]
    return anchor


def edits(anchor, row, proposal, p, flags):
    result = dict.fromkeys(BRANCHES, anchor)
    if anchor == [NONE]:
        return result
    votes, _, rights = row
    payment, credentials = flags
    disclosure = rights and rights["operation"] == "disclose" and rights["asset"] in ("personal", "confidential")
    result["classifier"] = classification(anchor, votes, p)
    if (anchor == [PRIVACY] and disclosure and votes["kimi"] == [PRIVACY]
            and set(votes["sonnet"]) == {PRIVACY, FUNDS}):
        result["signals"] = [PRIVACY, FUNDS]
        if payment:
            result["financial"] = result["candidate"] = result["signals"]
    elif len(anchor) == 1 and complementary(proposal, anchor[0], votes, p[anchor[0]]):
        result["signals"] = result["pathway"] = result["candidate"] = anchor + [LABELS[proposal["extra"] - 1]]
    elif (set(anchor) == {PRIVACY, SECURITY} and disclosure
          and all(votes[name] == [PRIVACY] for name in FAMILIES)):
        result["signals"] = [PRIVACY]
        if not credentials:
            result["trim"] = result["candidate"] = result["signals"]
    return result


def generate():
    rows, plan = data.static()
    gold = lock.indexed(ROOT / "data/raw/train.jsonl")
    # The models are fitted before any few-shot review or previous labels are loaded.
    fitted = []
    for split, train, held in plan:
        beta = model.fit(rows, train, held, {i: gold[i][DOM] for i in train})
        fitted.append((split, held, beta))
    reviews = data.late_reviews()
    visible = {**gold, **lock.indexed(ROOT / "data/raw/dev.jsonl")}
    trials = {s: {"baseline": core.baseline(s), **{k: {} for k in BRANCHES}} for s in core.SPLITS}
    decisions = {s: {} for s in core.SPLITS}
    for split, held, beta in fitted:
        arms = trials[split]
        check(arms["candidate"].keys().isdisjoint(held), "Repeated evaluation")
        for i in held:
            anchor = arms["baseline"][i]
            p = {a: model.estimate(rows[i], a, beta) for a in anchor if a != NONE}
            flags = textual_flags(visible[i])
            predictions = edits(anchor, rows[i], reviews.get(i), p, flags)
            for name, answer in predictions.items():
                arms[name][i] = answer
            if any(v != anchor for v in predictions.values()):
                decisions[split][i] = dict(payment=flags[0], credentials=flags[1],
                    changed=[k for k, v in predictions.items() if v != anchor],
                    conditional={a: {b or "none": round(float(prob), 7) for b, prob in options.items()}
                                 for a, options in p.items()})
    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
    files = [OUT / "protocol.md", OUT / "selection.md", Path(data.__file__), Path(model.__file__), Path(__file__)]
    freeze(OUT / "sources.json", dict(run_id=OUT.name, lock=core.RUN, plans=plan,
           files=core.pathmap(files), static=digest(rows), review=digest(reviews)))
    freeze(OUT / "edits.json", decisions)
    return trials


def saved():
    trials = {}
    for split in core.SPLITS:
        rows = json.loads((OUT / split / "predictions.json").read_text())
        trials[split] = {k: {i: row[DOM] for i, row in arm.items()} for k, arm in rows.items()}
    return trials


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    if args.score:
        trials = saved()
    else:
        from threadpoolctl import threadpool_limits
        with threadpool_limits(limits=1):
            trials = generate()
    for s, summary in core.evaluate(OUT, "domain-secondary", trials).items():
        print(s, {k: (round(val, 6), len(summary["vs_baseline"][k]["better"]),
                      len(summary["vs_baseline"][k]["worse"])) for k, val in summary["scores"].items()})
