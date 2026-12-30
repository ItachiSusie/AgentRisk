"""Freeze the reviewed Task 3 winner, independently rescore the four selected outputs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from experiments import current
from experiments.action_lock import core
from experiments.action_lock.core import ROOT, LEV, INT, active, check, lock, freeze, prior
from experiments.evidence_pairs import rescore
from . import release, guard

OUT = core.OUT.parent/"20261230-all-lock-v1"
MANIFEST = OUT/"manifest.json"
PIN = "808048e1ba4b5108eee196d06c3b293b134267d98832cbce923d920b6005b398"


def selected(split):
    return {
        "task1": core.previous.folder(core.release.OUT,core.release.PREFIX,"candidate",split),
        "task2a": active.folder("task2a",split),
        "task2b": active.folder("task2b",split),
        "task3": core.folder(release.OUT,release.PREFIX,"candidate",split),
    }


def build():
    proof = release.OUT/"verification.json"
    check(lock.digest(proof)==PIN,"Unexpected Task 3 release")
    lock.verify_paths(json.loads(proof.read_text())["files"])
    lock.verify_paths(json.loads((release.OUT/"sources.json").read_text())["files"])
    source = json.loads((release.OUT/"selection.json").read_text())["candidate"]
    check(source==[guard.OUT.name,"both"],"Task 3 must be the conservative arm")
    paths = [proof,core.MANIFEST,release.OUT/"selection.json",ROOT/"src/evaluate.py",
             ROOT/"data/policies"/(core.DEFAULT_POLICY+".json"),Path(__file__)]
    details,folders = {},[]
    for s in core.SPLITS:
        old = core.load(s)
        file = release.OUT/s/"combined.jsonl"
        new = lock.indexed(file)
        arm = guard.OUT/s/"actions.json"
        actions = json.loads(arm.read_text())["both"]
        check(new==core.combine(s,actions),"Changed upstream fields or incorrect Task 3 choice")
        report = json.loads((release.OUT/s/"summary.json").read_text())
        scores = dict(report["unchanged"],task3=report["scores"]["candidate"])
        refs = selected(s)
        for name,dest in refs.items():
            field = active.FIELDS[name]
            values = lock.indexed(dest/"predictions.jsonl")
            check(values.keys()==new.keys() and all(values[i][field]==v[field] for i,v in new.items()),
                  "Wrong predictions for "+name)
            metric = json.loads((dest/"metrics.json").read_text())
            check(metric["complete"] and metric["n_total"]==len(new) and
                  abs(metric[active.METRICS[name]]-scores[name])<1e-12,"Score mismatch")
            folders.append(dest)
            paths.extend(dest/n for n in ("predictions.jsonl","config.json","metrics.json"))
        gold = lock.indexed(ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl"))
        truth = {i:active.policy(gold[i]) for i in new}
        changed = [i for i in sorted(old) if old[i][INT]!=new[i][INT]]
        check(all(old[i][INT]!=truth[i] and new[i][INT]==truth[i] for i in changed),
              "Unexpected error changes in selected release")
        details[s] = dict(combined=active.rel(file),sha256=lock.digest(file),n=len(new),metrics=scores,
                          changed=changed,joint=active.joint(new,gold,truth),
                          runs={k:active.rel(v) for k,v in refs.items()})
        paths.extend([file,arm,release.OUT/s/"summary.json"])
    with ThreadPoolExecutor(4) as pool:
        stats = list(pool.map(rescore.evaluate,folders))
    return dict(run_id=OUT.name,policy=core.DEFAULT_POLICY,previous=core.RUN,
                branches=dict(task1=[core.release.SOURCE.name,core.release.BRANCH],
                              task2a=[active.RUN,"selected"],task2b=[active.RUN,"selected"],task3=source),
                splits=details,evaluations=len(stats),predictions=sum(n for k,n in stats),files=prior.pathmap(paths))


def verify():
    doc = json.loads(MANIFEST.read_text())
    check(doc["run_id"]==OUT.name and doc["branches"]["task3"]==[guard.OUT.name,"both"]
          and doc["files"][active.rel(release.OUT/"verification.json")]==PIN,"Unexpected selection")
    lock.verify_paths(doc["files"])
    return doc


def seal():
    doc = build()
    freeze(MANIFEST,doc)
    verify()
    freeze(current.DEFAULT,dict(run_id=OUT.name,policy=doc["policy"],manifest=active.rel(MANIFEST),
           sha256=lock.digest(MANIFEST),combined={s:v["combined"] for s,v in doc["splits"].items()}))
    check(current.manifest()==doc,"Wrong default")
    for s in core.SPLITS:
        check(current.load(s)==lock.indexed(release.OUT/s/"combined.jsonl"),"Wrong default rows")


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seal",action="store_true")
    if p.parse_args().seal:
        seal()
    else:
        check(verify()==build(),"Pinned results changed")
    print(OUT.name,{s:r["metrics"] for s,r in verify()["splits"].items()})
