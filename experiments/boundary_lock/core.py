"""Promote the approved severity branch. Only 3/4 interchanges may be evaluated."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import json
from pathlib import Path
import re
import tempfile
import os

import numpy as np

from experiments import current
from experiments.severity_lock import core as previous
from experiments.severity_lock.core import (
    ROOT, LEV, DOM, DRV, INT, FIXED, SPLITS, check, freeze, lock, prior, compare,
    review, score, active, assemble, folder, static
)
from experiments.severity_review import release
from experiments.evidence_pairs import rescore

OUT = previous.OUT.parent/"20261230-boundary-lock-v1"
RUN = OUT.name
MANIFEST = OUT/"manifest.json"
PROOF = release.OUT/"verification.json"
PIN = "961ca78620487b2c53e8f4f0caeb9048cf003ebe4f8c6c58870691b2303c7b4d"
BRANCH = ["20261230-severity-repeat-v1","both"]


def selected(s):
    return dict(previous.promote.selected(s),task1=folder(release.OUT,release.PREFIX,"candidate",s))


def build():
    check(lock.digest(PROOF)==PIN,"Changed Task 1 release")
    lock.verify_paths(release.read(PROOF)["files"])
    base = previous.verify()
    old = previous.promote.verify()
    selection = release.read(release.OUT/"selection.json")
    check([selection["source"],selection["branches"]["candidate"]]==BRANCH,"Wrong branch")
    paths = [Path(__file__),OUT/"protocol.md",PROOF,previous.MANIFEST,previous.promote.MANIFEST,
             release.OUT/"selection.json",ROOT/"src/evaluate.py",score.GROUP_FILE]
    details,folders = {},[]
    for s in SPLITS:
        path = release.OUT/s/"combined.jsonl"
        source = release.stable.OUT/s/"levels.json"
        levels = release.read(source)[BRANCH[1]]
        rows = lock.indexed(path)
        expected = previous.combine(s,levels)
        check(rows=={i:dict(example_id=i,**v) for i,v in expected.items()},"Changed selected output")
        summary = release.OUT/s/"summary.json"
        metrics = dict(base["splits"][s]["metrics"],task1=release.read(summary)["scores"]["candidate"])
        refs = selected(s)
        for key,d in refs.items():
            pred = lock.indexed(d/"predictions.jsonl")
            field = active.FIELDS[key]
            check(pred.keys()==rows.keys() and all(pred[i][field]==r[field] for i,r in rows.items()),
                  "Unexpected "+key+" prediction")
            m = release.read(d/"metrics.json")
            check(m["complete"] and m["n_total"]==len(rows) and
                  abs(m[active.METRICS[key]]-metrics[key])<1e-12,"Metric drift")
            folders.append(d)
            paths.extend(d/k for k in ("config.json","predictions.jsonl","metrics.json"))
        fixed_file = OUT/s/"fixed.json"
        freeze(fixed_file,previous.fixed(s))
        paths.extend([path,source,summary,fixed_file])
        before = previous.load(s)
        gold = lock.indexed(ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl"))
        changed = sorted(i for i,r in rows.items() if r[LEV]!=before[i][LEV])
        details[s] = dict(n=len(rows),combined=active.rel(path),sha256=lock.digest(path),metrics=metrics,
            changed=changed,joint=active.joint(rows,gold,{i:active.policy(gold[i]) for i in rows}),
            runs={k:active.rel(v) for k,v in refs.items()})
    with ThreadPoolExecutor(4) as pool:
        stats = list(pool.map(rescore.evaluate,folders))
    return dict(run_id=RUN,base=old["run_id"],policy=old["policy"],fixed=list(FIXED),
                branches=dict(old["branches"],task1=BRANCH),splits=details,
                evaluations=len(stats),predictions=sum(n for k,n in stats),files=prior.pathmap(paths))


def verify():
    doc = release.read(MANIFEST)
    check(doc["run_id"]==RUN and doc["base"]==previous.promote.OUT.name and
          doc["branches"]["task1"]==BRANCH and doc["fixed"]==list(FIXED)
          and doc["files"][active.rel(PROOF)]==PIN,"Wrong selection")
    lock.verify_paths(doc["files"])
    return doc


def load(s):
    check(s in SPLITS,"Unknown cohort")
    info = release.read(MANIFEST)["splits"][s]
    path = ROOT/info["combined"]
    check(lock.digest(path)==info["sha256"],"Changed pinned predictions")
    rows = lock.indexed(path)
    check(len(rows)==info["n"],"Missing samples")
    return rows


def baseline(s):
    return {i:r[LEV] for i,r in load(s).items()}


def fixed(s):
    return {i:{k:r[k] for k in FIXED} for i,r in load(s).items()}


def seal():
    doc = build()
    freeze(MANIFEST,doc)
    verify()
    pointer = dict(run_id=RUN,policy=doc["policy"],manifest=active.rel(MANIFEST),
                   sha256=lock.digest(MANIFEST),combined={s:v["combined"] for s,v in doc["splits"].items()})
    if current.manifest()!=doc:
        check(current.manifest()==previous.promote.verify(),"Unexpected default")
        freeze(OUT/"previous.json",release.read(current.DEFAULT))
        with tempfile.TemporaryDirectory(dir=current.DEFAULT.parent) as tmp:
            path = Path(tmp)/"next.json"
            freeze(path,pointer)
            check(current.manifest(path)==doc and all(current.load(s,path)==load(s) for s in SPLITS),
                  "Bad pointer")
            os.replace(path,current.DEFAULT)
    check(current.manifest()==doc,"Promotion failed")


def constrained(old,fields,levels):
    rows = assemble(fields,levels)
    check(all(v==old[i] or {old[i],v}=={3,4} for i,v in levels.items()),"Outside 3/4 boundary")
    return rows


def combine(s,levels):
    verify()
    fields = fixed(s)
    check(fields==release.read(OUT/s/"fixed.json"),"Changed fixed fields")
    return constrained(baseline(s),fields,levels)


def evaluate(out,prefix,trials):
    doc = verify()
    check(set(trials)==set(SPLITS) and re.fullmatch("[a-z0-9-]+",prefix),"Bad cohorts or prefix")
    arms = trials["gate"].keys()
    check({"baseline","candidate"}<=arms and all(re.fullmatch("[a-z0-9_-]+",n) for n in arms),"Bad arms")
    groups = lock.indexed(score.GROUP_FILE)
    folds = review.cohorts()[2]
    reports = {}
    for s in SPLITS:
        old,fields = baseline(s),fixed(s)
        check(trials[s].keys()==arms and trials[s]["baseline"]==old,"Changed baseline")
        check(fields==release.read(OUT/s/"fixed.json"),"Changed fixed fields")
        for values in trials[s].values():
            constrained(old,fields,values)
        freeze(out/s/"levels.json",trials[s])
        ids = sorted(old)
        raw = ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl")
        gold = lock.indexed(raw)
        n,w = compare.weights(ids,groups)
        y = np.array([gold[i][LEV] for i in ids])
        orig = np.abs(np.array([old[i] for i in ids])-y)
        metrics = doc["splits"][s]["metrics"]
        meta = dict(run_id=out.name,frozen=RUN,n=len(ids),groups=n,seed=731,draws=len(w),
                    unchanged={t:v for t,v in metrics.items() if t!="task1"},scores={},vs_baseline={})
        for name,values in release.read(out/s/"levels.json").items():
            dest = folder(out,prefix,name,s)
            cfg = dict(task="task1",model="combined",run_id=out.name,cohort=s,
                       split="dev" if s=="dev" else "train-cv",arm=name,frozen=RUN,
                       source_run=doc["base"],data_file=active.rel(raw),excluded_ids=sorted(gold.keys()-old.keys()))
            rated = active.evaluator_run(dest,cfg,LEV,dict(sorted(values.items())))
            pred = np.array([values[i] for i in ids])
            loss = np.abs(pred-y)
            gain = orig-loss
            mae = rated["task1_mae"]
            check(rated["complete"] and rated["n_total"]==len(ids) and abs(mae-loss.mean())<1e-12,
                  "Metric mismatch")
            meta["scores"][name] = mae
            meta["vs_baseline"][name] = dict(compare.contrast(gain,ids,w),total=int(loss.sum()),
                exact=int((loss==0).sum()),large=int((loss>=2).sum()),
                gold3_pred4=int(((y==3)&(pred==4)).sum()),gold4_pred3=int(((y==4)&(pred==3)).sum()),
                gain_by_fold={str(f):int(sum(d for i,d in zip(ids,gain) if folds.get(i,-1)==f))
                              for f in sorted({folds.get(i,-1) for i in ids})})
        check(meta["scores"]["baseline"]==metrics["task1"],"Baseline mismatch")
        freeze(out/s/"summary.json",meta)
        reports[s] = meta
    return reports


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seal",action="store_true")
    if p.parse_args().seal:
        seal()
    else:
        check(verify()==build(),"Changed pinned inputs")
    print({s:d["metrics"] for s,d in verify()["splits"].items()})
