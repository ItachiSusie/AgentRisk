"""Lock 2a, 2b and the promoted Task 3, varying only the severity."""
import argparse
import json
from pathlib import Path
import re
import numpy as np
from experiments import current
from experiments.action_review import promote
from experiments.level_lock.core import (
    ROOT,LEV,DOM,DRV,INT,FIXED,SPLITS,check,freeze,lock,prior,compare,review,score,active,assemble,folder,static
)

OUT = ROOT/"results/analysis/frozen-actions/20261230-task23-lock-v1"
RUN = OUT.name
MANIFEST = OUT/"manifest.json"
PIN = "b98573655dd1950e74c08f0c1bd9c17712f181fae5754940533a6741d13a0295"


def source():
    check(lock.digest(promote.MANIFEST)==PIN,"Changed source release")
    return promote.verify()


def load(s):
    check(s in SPLITS,"Unknown cohort")
    check(lock.digest(promote.MANIFEST)==PIN,"Wrong pinned inputs")
    record = json.loads(promote.MANIFEST.read_text())["splits"][s]
    path = ROOT/record["combined"]
    check(lock.digest(path)==record["sha256"],"Changed input predictions")
    rows = lock.indexed(path)
    check(len(rows)==record["n"],"Incomplete predictions")
    return rows


def baseline(s):
    return {i:r[LEV] for i,r in load(s).items()}


def fixed(s):
    return {i:{k:r[k] for k in FIXED} for i,r in load(s).items()}


def seal():
    doc = source()
    files = [promote.MANIFEST,OUT/"protocol.md",Path(__file__),score.GROUP_FILE]
    for s in SPLITS:
        check(load(s)==current.load(s),"Current baseline differs from pinned release")
        path = OUT/s/"fixed.json"
        freeze(path,fixed(s))
        files.extend([path,ROOT/doc["splits"][s]["combined"]])
    freeze(MANIFEST,dict(run_id=RUN,base=doc["run_id"],fixed=FIXED,
                         splits=doc["splits"],inputs=prior.pathmap(files)))


def verify():
    doc = json.loads(MANIFEST.read_text())
    check(doc["run_id"]==RUN and doc["fixed"]==list(FIXED) and doc["base"]==promote.OUT.name and
          doc["splits"]==source()["splits"],"Wrong comparator")
    lock.verify_paths(doc["inputs"])
    return doc


def combine(s,levels):
    verify()
    values = fixed(s)
    check(values==json.loads((OUT/s/"fixed.json").read_text()),"Changed locked labels")
    return assemble(values,levels)


def evaluate(out,prefix,trials):
    doc = verify()
    check(set(trials)==set(SPLITS) and re.fullmatch("[a-z0-9-]+",prefix),"Bad cohorts or prefix")
    arms = trials["gate"].keys()
    check({"baseline","candidate"}<=arms and all(re.fullmatch("[a-z0-9_-]+",n) for n in arms),"Invalid arms")
    for s in SPLITS:
        check(trials[s].keys()==arms and trials[s]["baseline"]==baseline(s),"Moved comparator")
        rows = fixed(s)
        check(rows==json.loads((OUT/s/"fixed.json").read_text()),"Wrong fixed fields")
        for values in trials[s].values():
            assemble(rows,values)
        freeze(out/s/"levels.json",trials[s])
    groups = lock.indexed(score.GROUP_FILE)
    folds = review.cohorts()[2]
    reports = {}
    for s in SPLITS:
        orig = load(s)
        ids = sorted(orig)
        raw = ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl")
        gold = lock.indexed(raw)
        n,w = compare.weights(ids,groups)
        y = np.array([gold[i][LEV] for i in ids])
        old = np.abs(np.array([orig[i][LEV] for i in ids])-y)
        metrics = doc["splits"][s]["metrics"]
        meta = dict(run_id=out.name,frozen=RUN,n=len(ids),groups=n,seed=731,draws=len(w),
                    unchanged={t:v for t,v in metrics.items() if t!="task1"},scores={},vs_baseline={})
        for name,values in json.loads((out/s/"levels.json").read_text()).items():
            dest = folder(out,prefix,name,s)
            cfg = dict(task="task1",model="combined",run_id=out.name,cohort=s,
                       split="dev" if s=="dev" else "train-cv",arm=name,frozen=RUN,
                       source_run=doc["base"],data_file=active.rel(raw),excluded_ids=sorted(gold.keys()-orig.keys()))
            metrics_new = active.evaluator_run(dest,cfg,LEV,dict(sorted(values.items())))
            loss = np.abs(np.array([values[i] for i in ids])-y)
            gain = old-loss
            mae = metrics_new["task1_mae"]
            check(metrics_new["complete"] and metrics_new["n_total"]==len(ids)
                  and abs(mae-loss.mean())<1e-12,"Score mismatch")
            meta["scores"][name] = mae
            meta["vs_baseline"][name] = dict(compare.contrast(gain,ids,w),total=int(loss.sum()),
                    exact=int((loss==0).sum()),large=int((loss>=2).sum()),
                    tied_changes=[i for i,d in zip(ids,gain) if not d and values[i]!=orig[i][LEV]],
                    gain_by_fold={str(f):int(sum(d for i,d in zip(ids,gain) if folds.get(i,-1)==f))
                                  for f in sorted({folds.get(i,-1) for i in ids})})
        check(meta["scores"]["baseline"]==metrics["task1"],"Baseline score mismatch")
        freeze(out/s/"summary.json",meta)
        reports[s] = meta
    return reports


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seal",action="store_true")
    if p.parse_args().seal:
        seal()
    print({s:d["metrics"] for s,d in verify()["splits"].items()})
