"""Replay pre-declared text-only evidence on the locked 3-to-4 comparator."""
from collections import Counter
import json
from pathlib import Path
from experiments.upgrade_lock import core
from experiments.level_ensemble import run as old
from experiments.level_lock import snapshot
from . import model

OUT = core.ROOT/"results/analysis/upgrade-transfer/20261230-upgrade-transfer-v1"
PREFIX = "upgrade-transfer"
DEV = core.ROOT/"data/raw/dev.jsonl"


def design(folds,levels,data,groups,static):
    notes = Counter()
    for f in (0,1):
        fit = sorted(i for i,k in folds.items() if k==1-f)
        test = sorted(i for i,k in folds.items() if k==f and levels[i]==3)
        stats = model.infer(data,fit,test,old.training_labels(fit),groups)
        truth = old.training_labels(test)
        for i in test:
            notes[f"grade_{truth[i]}"] += 1
            for name,pred in model.variants(3,static[i]["domains"],data[i],stats[i]).items():
                if pred==4:
                    notes[name+("_good" if truth[i]>=4 else "_bad")] += 1
    return dict(notes)


def prepare():
    core.verify()
    levels = {s:core.baseline(s) for s in core.SPLITS}
    static = core.static()
    folds = json.loads(snapshot.FILE.read_text())["folds"]
    groups = core.lock.indexed(old.GROUPS)
    plan = list(old.partitions(folds,levels["dev"],groups))
    core.check(folds.keys()==levels["train"].keys() and set(plan[0][2])==levels["gate"].keys(),
               "Mismatched cohort")
    scenes = {i:r["scenario_group"] for i,r in groups.items()}
    paths = {Path(__file__),Path(model.__file__),Path(old.__file__),old.TRAIN,old.GROUPS,DEV,
             snapshot.FILE,snapshot.STATIC,core.MANIFEST,OUT/"protocol.md"}
    data = {}
    for path,keys in ((old.TRAIN,folds),(DEV,levels["dev"])):
        rows = core.lock.indexed(path)
        for i in sorted(keys):
            data[i] = model.views({k:rows[i][k] for k in model.FIELDS})
    audit = design(folds,levels["train"],data,scenes,static)
    core.freeze(OUT/"design.json",audit)
    paths.add(OUT/"design.json")
    trials = {s:{} for s in core.SPLITS}
    evidence = {s:{} for s in core.SPLITS}
    for s,fit,held in plan:
        target = [i for i in held if levels[s][i]==3]
        stats = model.infer(data,fit,target,old.training_labels(fit),scenes)
        for i in target:
            core.check(i not in evidence[s],"Duplicate target")
            evidence[s][i] = dict(stats[i],exposure=model.exposure(data[i]),
                                  private=model.PRIVATE in static[i]["domains"])
            arms = model.variants(levels[s][i],static[i]["domains"],data[i],stats[i])
            for name,v in arms.items():
                trials[s].setdefault(name,dict(levels[s]))[i] = v
    for s in core.SPLITS:
        core.check(trials[s]["baseline"]==levels[s] and
                   set(evidence[s])=={i for i,v in levels[s].items() if v==3},"Bad target set")
        path = OUT/s/"evidence.json"
        core.freeze(path,evidence[s])
        paths.add(path)
    core.freeze(OUT/"sources.json",dict(run_id=OUT.name,frozen=core.RUN,files=core.prior.pathmap(paths),
                partitions=[dict(split=s,fit=a,held=b) for s,a,b in plan]))
    return trials


if __name__=="__main__":
    result = core.evaluate(OUT,PREFIX,prepare())
    print({s:d["scores"]["candidate"] for s,d in result.items()})
