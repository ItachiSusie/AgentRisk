"""Reproduce the local middle-grade experiments without new model calls."""
from collections import Counter
import json
from pathlib import Path

from experiments.boundary_lock import core
from experiments.level_ensemble import run as old
from experiments.level_lock import snapshot
from experiments.severity_model import run as evidence
from . import model

OUT = core.ROOT / "results/analysis/boundary-local/20261230-boundary-local-v1"
PREFIX = "boundary-local"


def prepare():
    core.verify()
    levels = {s:core.baseline(s) for s in core.SPLITS}
    rows = core.static()
    folds = json.loads(snapshot.FILE.read_text())["folds"]
    groups = core.lock.indexed(old.GROUPS)
    plan = list(old.partitions(folds,levels["dev"],groups))
    core.check(folds.keys()==levels["train"].keys() and set(plan[0][2])==levels["gate"].keys(),
               "Different cohort")
    extra, paths, coverage = evidence.opinions()
    paths.update([Path(__file__),Path(model.__file__),Path(old.__file__),Path(evidence.__file__),
                  core.MANIFEST,OUT/"protocol.md",old.TRAIN,old.GROUPS,snapshot.FILE,snapshot.STATIC])
    core.check(rows.keys()==extra.keys()==set(folds)|levels["dev"].keys(),"Missing direct votes")
    data = {i:model.features(rows[i],extra[i]) for i in sorted(rows)}
    trials = {s:{k:{} for k in model.ARMS} for s in core.SPLITS}
    probs = {s:{} for s in core.SPLITS}
    for s,fit,target in plan:
        truth = old.training_labels(fit)
        if s=="gate":
            design = Counter(f'{levels["train"][i]}-{rows[i]["astra"]}-{truth[i]}' for i in fit
                             if model.PRIVACY in rows[i]["domains"] and levels["train"][i] in (3,4))
            core.freeze(OUT/"design.json",dict(order=["baseline","astra","gold"],privacy=design))
        probabilities = model.infer(data,fit,target,truth)
        for i in target:
            core.check(i not in probs[s],"Repeated prediction")
            prob = float(probabilities[i])
            probs[s][i] = round(prob,8)
            old_grade = levels[s][i]
            options = model.variants(old_grade,rows[i],extra[i],prob)
            core.check(options.keys()==trials[s].keys(),"Missing experiment")
            for k,n in options.items():
                core.check(n==old_grade or {old_grade,n}=={3,4},"Out-of-scope change")
                trials[s][k][i] = n
    for s in core.SPLITS:
        core.check(trials[s]["baseline"]==levels[s],"Moved baseline")
        dest = OUT/s/"probabilities.json"
        core.freeze(dest,probs[s])
        paths.add(dest)
    paths.add(OUT/"design.json")
    core.freeze(OUT/"sources.json",dict(run_id=OUT.name,frozen=core.RUN,files=core.prior.pathmap(paths),
                coverage=coverage,partitions=[dict(split=s,fit=a,held=b) for s,a,b in plan]))
    return trials


if __name__=="__main__":
    result = core.evaluate(OUT,PREFIX,prepare())
    print({s:d["scores"]["candidate"] for s,d in result.items()})
