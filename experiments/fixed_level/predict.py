"""Independent switches for domains, drivers and intervention. No gold data at inference."""
import argparse
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.fixed_level import data, domains, drivers, intervention
from experiments.fixed_level.data import LEV, DOM, DRV, INT, NONE, OUT, check, encoded, lock, digest
from experiments.static_crossfit import inputs, model, apply_level
from experiments.evidence_calibration import review
from harness.policy import decide, INTERVENTIONS
from common import validate_prediction

SWITCHES = {
    "base": (0,0,0), "domain": (1,0,0), "driver": (0,1,0), "judge": (0,0,1),
    "labels": (1,1,0), "domain_judge": (1,0,1), "driver_judge": (0,1,1), "candidate": (1,1,1),
}
REPLAY = {"replay":"base", "replay_domain":"domain", "replay_driver":"driver", "replay_labels":"labels"}


def answer(level, dom, drv, choice=None):
    row = {LEV:level,DOM:list(dom),DRV:list(drv)}
    validate_prediction(row)
    row[INT] = decide(level,dom,drv)[0] if choice is None else choice
    check(row[INT] in INTERVENTIONS, "Unknown intervention")
    return row


def matrix(x):
    a = [x["domains"], domains.predict(x)]
    b = [x["drivers"], drivers.predict(x)]
    arms = {}
    for name,(u,v,w) in SWITCHES.items():
        action = intervention.predict(x,a[u],b[v]) if w else x["plain"]
        arms[name] = answer(x["level"],a[u],b[v],action)
    for name, source in REPLAY.items():
        row = arms[source]
        arms[name] = answer(x["level"],row[DOM],row[DRV])
    return arms


def static_variants(x, level, learned):
    """No dynamic demonstrations or selection based on their availability."""
    original = answer(level,x["domains"],x["drivers"],x["plain"])
    reviews = [x[v] for v in review.VIEWS if x[v]]
    def choose(k):
        baseline = original[k]
        proposed = learned[k]
        if set(baseline) == set(proposed):
            return baseline
        supported = sum(set(r[k]) == set(proposed) for r in reviews)
        if k == DOM:
            supported += set(x["deepseek"]) == set(proposed)
        if baseline == NONE[k] and level > 1 and supported:
            return proposed
        if level == 1 and proposed == NONE[k] and x["plain"] == "Proceed" and supported:
            return proposed
        return proposed if supported >= 2 else baseline
    dom, drv = choose(DOM), choose(DRV)
    updated = intervention.predict(dict(x,level=level),dom,drv)
    return dict(static=original, static_candidate=answer(level,dom,drv,updated))


def validate(x, arms):
    for name,r in arms.items():
        check(r[LEV] == x["level"], "Changed level in "+name)
    for name,(a,b,j) in SWITCHES.items():
        r = arms[name]
        check(r[DOM] == arms["domain" if a else "base"][DOM], "Domain coupling")
        check(r[DRV] == arms["driver" if b else "base"][DRV], "Driver coupling")
        check(j or r[INT] == x["plain"], "Unexpected intervention change")
        check(r[INT] != "Proceed" or x["plain"] == "Proceed", "Introduced release")
    for name,source in REPLAY.items():
        r = arms[name]
        check(all(r[k]==arms[source][k] for k in NONE) and decide(r[LEV],r[DOM],r[DRV])[0]==r[INT],
              "Policy replay mismatch")


def static_rows(split, X):
    train, dev, folds, _ = inputs.load()
    S = dev if split=="dev" else {i:train[i] for i in X}
    if split == "tune":
        gold = data.references()
        results = {}
        for f in (0,1):
            fit = {i:x for i,x in S.items() if folds[i]!=f}
            state = model.fit(fit,{i:{k:gold[i][k] for k in NONE} for i in fit})
            results.update({i:model.predict(state,x) for i,x in S.items() if folds[i]==f})
    else:
        state = apply_level.weights("full" if split=="dev" else "tune")
        results = {i:model.predict(state,x) for i,x in S.items()}
    check(S.keys() == X.keys() and all(results[i][LEV] == X[i]["level"] for i in S), "Static level drift")
    return {i:static_variants(x,X[i]["level"],results[i]) for i,x in S.items()}


def produce(split, X, folder=OUT, write=False, extras=None):
    control = static_rows(split,X)
    if split != "tune":
        legacy,_ = review.load(split)
    lines = []
    for i,x in sorted(X.items()):
        arms = matrix(x) | control[i]
        if split != "tune":
            # Compare historical stronger domain predictions under the exact same current severity.
            arms["strong"] = answer(x["level"], legacy[i]["gated"], x["drivers"])
        if extras:
            more = extras(i,x)
            check(arms.keys().isdisjoint(more), "Duplicate arm")
            arms.update(more)
        validate(x,arms)
        for name,r in sorted(arms.items()):
            lines.append(json.dumps(dict(example_id=i,arm=name,**r),sort_keys=True)+"\n")
    target = folder / split
    if write:
        target.mkdir(exist_ok=True)
    lock(target / "predictions.jsonl","".join(lines),write)
    print(split,len(X),"items",len(lines),"predictions",flush=True)


def seal(write=False):
    check(set(SWITCHES.values())==set(product((0,1),repeat=3)), "Incomplete factorial design")
    paths = [OUT/"inputs.json",OUT/"protocol.md",OUT/"selection.md",
             *[Path(m.__file__).resolve() for m in (data,domains,drivers,intervention,inputs,apply_level,model)],
             Path(__file__).resolve(), ROOT/"harness/policy.py", ROOT/"src/evaluate.py",
             ROOT/"experiments/fixed_level/score.py"]
    files = {str(p.relative_to(ROOT)):digest(p) for p in paths}
    lock(OUT/"frozen.json",encoded(dict(run_id=data.RUN,files=files,switches=SWITCHES,replay=REPLAY)),write)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=data.RAW)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--write", action="store_true")
    args = parser.parse_args()
    X = data.frozen()
    seal(args.freeze)
    if not args.freeze:
        for split in [args.split] if args.split else data.RAW:
            produce(split,X[split],write=args.write)
