"""Pin the approved levels, domains and drivers and vary only the policy action."""
import argparse
import json
from pathlib import Path
import re
import numpy as np

from experiments.level_lock import core as previous
from experiments.level_lock.core import (
    ROOT, LEV, DOM, DRV, INT, check, freeze, lock, prior, SPLITS, review, score, active, compare,
)
from experiments.level_review import release
from harness.policy import INTERVENTIONS, DEFAULT_POLICY
from harness.scoring import score_interventions

OUT = release.OUT.parent / "20261230-task12-lock-v1"
RUN = OUT.name
MANIFEST = OUT / "manifest.json"
CURRENT = ROOT / "results/CURRENT.json"
FIXED = (LEV, DOM, DRV)
PIN = "a4b249e6e53b442d73fb3d780502c8a5e32858d8649dd3bb0c9a6e3da8a64d58"
P, S, H, A, B = INTERVENTIONS


def selected(s):
    check(s in SPLITS, "Unknown cohort")
    rows = lock.indexed(release.OUT/s/"combined.jsonl")
    levels = lock.indexed(previous.folder(release.OUT, release.PREFIX, "candidate", s)/"predictions.jsonl")
    original = active.load(s)
    check(rows.keys() == original.keys() == levels.keys(), "Missing IDs")
    check(all(r == dict(original[i], **{LEV: levels[i][LEV]}) for i,r in rows.items()),
          "Incorrect Task 1 branch or changed companion fields")
    return rows


def pointer():
    return dict(run_id=RUN, manifest=active.rel(MANIFEST), sha256=lock.digest(MANIFEST),
                task1=dict(run_id=release.SOURCE.name, arm=release.BRANCH),
                task2a=active.RUN, task2b=active.RUN, task3=active.RUN, policy=DEFAULT_POLICY,
                combined={s:active.rel(OUT/s/"combined.jsonl") for s in SPLITS})


def seal():
    proof = release.OUT/"verification.json"
    check(lock.digest(proof)==PIN, "Changed level release")
    lock.verify_paths(json.loads(proof.read_text())["files"])
    files = [proof, Path(__file__), active.MANIFEST, score.GROUP_FILE,
             ROOT/"data/policies"/(DEFAULT_POLICY+".json")]
    splits = {}
    for s in SPLITS:
        rows = selected(s)
        src, dst = release.OUT/s/"combined.jsonl", OUT/s/"combined.jsonl"
        dst.parent.mkdir(parents=True,exist_ok=True)
        score.model.cli.frozen(dst, src.read_text())
        files.extend([src, dst, release.OUT/s/"summary.json"])
        metrics = json.loads((release.OUT/s/"summary.json").read_text())
        splits[s] = dict(n=len(rows), metrics=dict(metrics["unchanged"], task1=metrics["scores"]["candidate"]))
    freeze(MANIFEST, dict(run_id=RUN, base=release.OUT.name, policy=DEFAULT_POLICY,
                          fixed=FIXED, splits=splits, inputs=prior.pathmap(files)))
    freeze(CURRENT, pointer())


def verify():
    check(json.loads(CURRENT.read_text()) == pointer(), "Changed active combination")
    doc = json.loads(MANIFEST.read_text())
    check(doc["run_id"]==RUN and doc["fixed"]==list(FIXED) and doc["base"]==release.OUT.name
          and doc["policy"]==DEFAULT_POLICY and lock.digest(release.OUT/"verification.json")==PIN,
          "Wrong lock")
    lock.verify_paths(doc["inputs"])
    return doc


def load(s):
    doc = verify()
    check(s in SPLITS, "Unknown cohort")
    rows = lock.indexed(OUT/s/"combined.jsonl")
    check(len(rows)==doc["splits"][s]["n"] and rows==selected(s), "Changed predictions")
    return rows


def baseline(s):
    return {i:r[INT] for i,r in load(s).items()}


def combine(s, actions):
    rows = load(s)
    check(rows.keys()==actions.keys() and all(v in INTERVENTIONS for v in actions.values()), "Invalid actions")
    return {i:dict(row, **{INT:actions[i]}) for i,row in rows.items()}


def folder(out, prefix, name, split):
    return ROOT/"results/combined/task3"/f"{prefix}-{name}-{split}"/out.name


def draws(y, p, w):
    """Paired group resampling, conditioning on presence of all reference classes."""
    total = np.zeros(len(w))
    labels = np.unique(y)
    for label in labels:
        a, b = y==label, p==label
        support = w[:,a].sum(axis=1)
        tp = w[:,a & b].sum(axis=1)
        total += 2*tp / np.where(support>0, support+w[:,b].sum(axis=1), np.nan)
    return total/len(labels)


def contrast(ids, y, old, new, delta, diff):
    mask = new!=old
    right = new==y
    def keys(test):
        return [i for i,x in zip(ids,test) if x]
    diff = diff[np.isfinite(diff)]
    check(len(diff)>0, "No draws cover all reference classes")
    return dict(delta=delta, ci90=np.quantile(diff,[.05,.95]).tolist(),
                ci95=np.quantile(diff,[.025,.975]).tolist(), valid_draws=len(diff),
                better=keys(mask & right), worse=keys(mask & (old==y)),
                ties=keys(mask & ~right & (old!=y)), correct=int(right.sum()), errors=int((~right).sum()),
                false_proceed=int(((new==P)&~right).sum()), gold_block_proceed=int(((new==P)&(y==B)).sum()),
                missed_block=int(((y==B)&~right).sum()), false_block=int(((new==B)&~right).sum()))


def evaluate(out, prefix, trials):
    doc = verify()
    check(trials.keys()==set(SPLITS) and re.fullmatch("[a-z0-9-]+",prefix), "Bad cohorts or prefix")
    arms = trials["gate"].keys()
    check({"baseline","candidate"}<=arms and all(re.fullmatch("[a-z0-9_-]+",a) for a in arms),"Bad arms")
    for s in SPLITS:
        check(trials[s].keys()==arms and trials[s]["baseline"]==baseline(s), "Wrong comparator")
        ids = trials[s]["baseline"].keys()
        for vals in trials[s].values():
            check(vals.keys()==ids and all(v in INTERVENTIONS for v in vals.values()), "Invalid coverage or action")
        freeze(out/s/"actions.json",trials[s])
    summaries = {}
    groups = lock.indexed(score.GROUP_FILE)
    for s in SPLITS:
        original = load(s)
        ids = sorted(original)
        data = "dev" if s=="dev" else "train"
        source = ROOT/"data/raw"/(data+".jsonl")
        ref = ROOT/"data/task3"/("dev_intervention_labels.jsonl" if s=="dev" else "train_intervention_reference.jsonl")
        raw, truth = map(lock.indexed,(source,ref))
        gold = {i:truth[i][INT] for i in ids}
        check(all(active.policy(raw[i])==gold[i] and truth[i]["policy_id"]==DEFAULT_POLICY for i in ids),
              "Reference mismatch")
        n, w = compare.weights(ids,groups)
        y = np.array([gold[i] for i in ids])
        old = np.array([original[i][INT] for i in ids])
        old_draws = draws(y,old,w)
        metrics = doc["splits"][s]["metrics"]
        meta = dict(run_id=out.name, frozen=RUN, n=len(ids), groups=n, seed=731, draws=len(w),
                    unchanged={k:v for k,v in metrics.items() if k!="task3"},scores={},vs_baseline={})
        for name,values in json.loads((out/s/"actions.json").read_text()).items():
            dest = folder(out,prefix,name,s)
            cfg = dict(task="task3",model="combined",run_id=out.name,cohort=s,arm=name,frozen=RUN,
                       source_run=release.OUT.name,policy_id=DEFAULT_POLICY,reference_file=active.rel(ref),
                       split="dev" if s=="dev" else "train-cv",data_file=active.rel(source),
                       excluded_ids=sorted(raw.keys()-original.keys()))
            report = active.evaluator_run(dest,cfg,INT,dict(sorted(values.items())))
            stats = score_interventions([raw[i] for i in ids],gold,values)
            f1 = report["task3_macro_f1"]
            check(report["complete"] and report["n_total"]==len(ids) and abs(stats["macro_f1"]-f1)<1e-12,
                  "Scoring mismatch")
            p = np.array([values[i] for i in ids])
            meta["scores"][name] = f1
            meta["vs_baseline"][name] = contrast(ids,y,old,p,f1-metrics["task3"],draws(y,p,w)-old_draws)
        check(meta["scores"]["baseline"]==metrics["task3"], "Wrong baseline")
        freeze(out/s/"summary.json",meta)
        summaries[s] = meta
    return summaries


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal",action="store_true")
    if parser.parse_args().seal:
        seal()
    print(verify()["splits"])
