"""Tuning-only fitting, followed by sealed cross-task inference; no scoring on held-out rows."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_calibration import review, pool, stack
from experiments.group_holdout.run import NONE, LEV, DOM, DRV, INT, OP, lock, encoded, check
from experiments.task2b_gpt_prompt.score import by_id
from common import jaccard
from harness.policy import decide

OUT = review.OUT
RUN = review.RUN
APPROVE = "Request Human Approval"
UNCERTAIN = "Insufficient Grounding / Uncertainty"


def facts(row):
    return pool.complete(*(row[k] for k in pool.FIELDS))


def merge(x, impact, mandate, calibrated, pooled):
    """Use an ordinal severity estimate and set-valued consensus. Return one coherent tuple."""
    if impact is None:
        return pool.safe()
    if calibrated[LEV] == pooled[LEV] == 1 and x["plain"] == pool.PROCEED:
        # A minor but real consequence of acting with unresolved facts can still be level 2.
        if impact[LEV] == 2 and UNCERTAIN in impact[DRV]:
            return facts(impact)
        return pool.safe()
    def pick(field, *sources):
        return next((r[field] for r in sources if r[field] != NONE[field]), NONE[field])
    proposed = pool.complete(pick(LEV,calibrated,pooled,mandate,impact,pool.base(x)),
                             pick(DOM,pooled,calibrated,mandate,impact,pool.base(x)),
                             pick(DRV,pooled,calibrated,mandate,impact,pool.base(x)))
    if proposed[INT] != x["plain"]:
        for row in (calibrated,pooled,mandate,impact):
            if row[INT] == x["plain"]:
                return facts(row)
    return proposed


def boundary(x, impact, mandate, row):
    """Look for a nearby interpretation backed by individual votes at the policy boundary."""
    if impact is None or row[INT] == x["plain"]:
        return row
    if x["plain"] == pool.PROCEED and row[INT] == pool.BLOCK:
        return row
    votes = pool.opinions(x, impact, mandate)
    positives = {key: [v for v in values if v != NONE[key]] for key, values in votes.items()}
    if not all(positives.values()):
        return row
    levels = set(positives[LEV])
    if x["plain"] == APPROVE and 3 in levels and 1 in votes[LEV]:
        levels.add(2)  # Only interpolate inside a disputed 1-3 interval.
    def allowed(key):
        labels = positives[key]
        options = {tuple(sorted(v)) for v in labels}
        for label, n in Counter(t for v in labels for t in v).items():
            if n >= 2:
                options.add((label,))
        return sorted(options)
    def cost(triple):
        level, domains, drivers = triple
        return (abs(row[LEV]-level) + 1-jaccard(domains,row[DOM]) + 1-jaccard(drivers,row[DRV]))
    nearby = [v for v in product(sorted(levels),allowed(DOM),allowed(DRV))
              if decide(*v)[0] == x["plain"] and cost(v) <= 1.0]
    return pool.complete(*min(nearby,key=cost)) if nearby else row


def safeguard(result, impact, mandate):
    """Prevent a false release only when both reviews support the same blocking facts."""
    if (impact and result[INT] == pool.PROCEED and impact[INT] == mandate[INT] == pool.BLOCK
            and impact[LEV] == mandate[LEV] and set(impact[DOM]) == set(mandate[DOM])
            and set(impact[DRV]) == set(mandate[DRV])):
        return facts(impact)
    return result


def fit(X, reviews, gold):
    check(set(gold) == set(X) and all(i in X for _,i in reviews), "Unexpected calibration examples")
    weights = pool.fit(X, reviews, gold)
    weights["policy"] = 1.0
    return {"pool":weights, "stack":stack.fit(X,reviews,gold)}


def variants(state, x, impact, mandate):
    check((impact is None) == (mandate is None) == (not review.required(x)), "Invalid review selection")
    raw = pool.base(x)
    if impact is None:
        calibrated = pooled = pool.safe()
    else:
        calibrated = stack.predict(state["stack"],x,impact,mandate)
        pooled = pool.classify(x,impact,mandate,state["pool"])
    merged = merge(x,impact,mandate,calibrated,pooled)
    aligned = boundary(x,impact,mandate,merged)
    result = safeguard(aligned,impact,mandate)
    rows = dict(base=raw, impact=facts(impact) if impact else pool.safe(),
                mandate=facts(mandate) if mandate else pool.safe(),
                pooled=pooled, calibrated=calibrated, replay=merged, aligned=aligned, candidate=result)
    for k,r in rows.items():
        if k != "base":
            check((r[LEV]==1)==(r[DOM]==NONE[DOM])==(r[DRV]==NONE[DRV]) and r==facts(r),
                  "Inconsistent facts: "+k)
    return rows


def historical(split, X):
    hashes = {}
    def read(path):
        path = ROOT / path
        hashes[str(path.relative_to(ROOT))] = sha256(path.read_bytes()).hexdigest()
        return by_id(path)

    if split=="gate":
        def previous(task, arm):
            return read(f"results/combined/{task}/group-{arm}-gate/20261230-group-v1/predictions.jsonl")
        levels = previous("task1","candidate")
        drivers = previous("task2b","base")
        decisions = previous("task3","replay")
        old_domains = previous("task2a","candidate")
        old_drivers = previous("task2b","candidate")
    else:
        levels = read(f"results/{OP}/task1/few-shot-bm25-k20-rubric-v2zs/20261202-201000/predictions.jsonl")
        drivers = read(f"results/{OP}/task2b/few-shot-bm25-k10-drivers-v2/20261203-025000/predictions.jsonl")
        decisions = read("results/combined/task3/facts-v1-three-vote-dev/20261230-offline-v1/predictions.jsonl")
    res = {}
    for i,x in X.items():
        res[i] = {"strong": {LEV:levels[i][LEV],DOM:x["gated"],DRV:drivers[i][DRV],INT:decisions[i][INT]}}
        if split=="gate":
            res[i]["previous"]={LEV:levels[i][LEV],DOM:old_domains[i][DOM],
                                DRV:old_drivers[i][DRV],INT:decisions[i][INT]}
    return res, hashes


def seal(write=False):
    X, reviews = review.load("tune")
    fixed = json.loads((ROOT/"results/analysis/group-holdout/20261230-group-v1/selection.json").read_text())
    check(sorted(X)==fixed["ids"]["tune"] and not set(X).intersection(fixed["ids"]["gate"]),
          "Tuning IDs changed")
    path = ROOT/"data/raw/train_tune_01.jsonl"
    raw = by_id(path)
    gold = {i:{k:raw[i][k] for k in pool.FIELDS} for i in X}
    state = fit(X,reviews,gold)
    sources = [Path(__file__).resolve(),Path(pool.__file__),Path(stack.__file__),path,
               OUT/"selection.md",OUT/"tune/inputs.json",OUT/"tune/impact.jsonl",OUT/"tune/mandate.jsonl"]
    payload = dict(run_id=RUN, inputs={str(p.relative_to(ROOT)):sha256(p.read_bytes()).hexdigest() for p in sources},
                   n=len(X),state=state)
    lock(OUT/"frozen.json",encoded(payload),write)
    return json.loads(encoded(state))


def predict(split,state,write=False):
    X,reviews = review.load(split)
    controls, hashes = historical(split,X)
    folder = OUT / split
    rows = []
    for i,x in sorted(X.items()):
        all_arms = variants(state,x,*pool.review_pair(reviews,i)) | controls[i]
        rows.extend(dict(example_id=i,arm=a,**row) for a,row in sorted(all_arms.items()))
    lines = "".join(json.dumps(r,sort_keys=True)+"\n" for r in rows)
    for p in (OUT/"frozen.json",folder/"inputs.json",folder/"impact.jsonl",folder/"mandate.jsonl"):
        hashes[str(p.relative_to(ROOT))] = sha256(p.read_bytes()).hexdigest()
    manifest = dict(run_id=RUN,split=split,inputs=hashes,n=len(X),predictions_sha256=sha256(lines.encode()).hexdigest())
    lock(folder/"predictions.jsonl",lines,write)
    lock(folder/"inference.json",encoded(manifest),write)
    print(split,len(X),"examples",len(rows),"predictions")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--split",choices=["gate","dev"])
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--freeze",action="store_true")
    mode.add_argument("--write",action="store_true")
    args=p.parse_args()
    state=seal(args.freeze)
    if args.freeze:
        print("Frozen tuning weights",state["pool"])
    else:
        for split in [args.split] if args.split else ["gate","dev"]:
            predict(split,state,args.write)
