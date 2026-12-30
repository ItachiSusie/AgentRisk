"""Seal the selected Task 1 escalation, retaining the three other outputs exactly."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments import current
from experiments.evidence_pairs import rescore
from . import compact,release,single
from .release import ROOT,core,check,read

OUT = core.OUT.parent/"20261230-upgrade-selected-v1"
MANIFEST = OUT/"manifest.json"
PROOF = release.OUT/"verification.json"
PIN = "93f02bcf7892978f7f6f994df081b41957a23c3c60b8da03dd89d607441382df"
BRANCH = ["20261230-upgrade-audit-v1","candidate"]


def selected(s):
    chosen = core.folder(release.OUT,release.PREFIX,"candidate",s)
    return dict(core.selected(s),task1=chosen)


def build():
    old = core.verify()
    check(core.lock.digest(PROOF)==PIN,"Wrong release proof")
    selection = release.OUT/"selection.json"
    src = read(selection)
    check([src["source"],src["branches"]["candidate"]]==BRANCH and src["frozen"]==core.RUN,
          "Wrong Task 1 source")
    paths = [Path(__file__),core.MANIFEST,ROOT/"src/evaluate.py",selection,PROOF,
             release.OUT/"compact.json",single.OUT/"verification.json"]
    for proof in paths[3:]:
        core.lock.verify_paths(read(proof)["files"])
    replays = compact.replay()
    splits,folders = {},[]
    for s in core.SPLITS:
        arm = release.robust.OUT/s/"levels.json"
        retest = single.OUT/s/"levels.json"
        levels = read(arm)[BRANCH[1]]
        check(read(retest)["candidate"]==levels,"Single-case retest drift")
        file = release.OUT/s/"combined.jsonl"
        rows = core.lock.indexed(file)
        expected = core.combine(s,levels)
        check(rows=={i:dict(example_id=i,**r) for i,r in expected.items()},"Altered locked fields")
        before = core.load(s)
        changed = sorted(i for i in rows if rows[i]!=before[i])
        check(changed==replays[s]["changed"],"Reduced inference disagrees")
        summary = release.OUT/s/"summary.json"
        metrics = dict(old["splits"][s]["metrics"],task1=read(summary)["scores"]["candidate"])
        refs = selected(s)
        for task,d in refs.items():
            field = core.active.FIELDS[task]
            pred = core.lock.indexed(d/"predictions.jsonl")
            check(pred.keys()==rows.keys() and all(r[field]==pred[i][field] for i,r in rows.items()),
                  "Prediction mismatch for "+task)
            m = read(d/"metrics.json")
            check(m["complete"] and m["n_total"]==len(rows) and
                  abs(m[core.active.METRICS[task]]-metrics[task])<1e-12,"Score mismatch for "+task)
            paths.extend(d/k for k in ("config.json","predictions.jsonl","metrics.json"))
            folders.append(d)
        gold = core.lock.indexed(ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl"))
        joint = core.active.joint(rows,gold,{i:core.active.policy(gold[i]) for i in rows})
        comparison = release.OUT/s/"comparison.json"
        check(joint==read(comparison)["candidate"]["joint"],"Combined score mismatch")
        if s=="dev":
            release.starter(file,metrics)
        paths.extend((file,arm,retest,summary,comparison))
        splits[s] = dict(n=len(rows),combined=core.active.rel(file),sha256=core.lock.digest(file),
                         changed=changed,metrics=metrics,joint=joint,
                         runs={t:core.active.rel(d) for t,d in refs.items()})
    with ThreadPoolExecutor(4) as pool:
        stats = list(pool.map(rescore.evaluate,folders))
    return dict(run_id=OUT.name,base=core.RUN,policy=old["policy"],fixed=list(core.FIXED),
                branches=dict(old["branches"],task1=BRANCH),splits=splits,
                evaluations=len(stats),predictions=sum(n for k,n in stats),files=core.prior.pathmap(paths))


def verify():
    doc = read(MANIFEST)
    check(doc["run_id"]==OUT.name and doc["base"]==core.RUN and doc["branches"]["task1"]==BRANCH
          and doc["files"][core.active.rel(PROOF)]==PIN,"Unexpected selection")
    core.lock.verify_paths(doc["files"])
    return doc


def seal():
    doc = build()
    core.freeze(MANIFEST,doc)
    verify()
    if current.manifest()!=doc:
        check(current.manifest()==core.verify(),"Default changed since the experiment")
        core.freeze(OUT/"previous.json",read(current.DEFAULT))
        pointer = dict(run_id=doc["run_id"],manifest=core.active.rel(MANIFEST),policy=doc["policy"],
                       sha256=core.lock.digest(MANIFEST),combined={s:v["combined"] for s,v in doc["splits"].items()})
        with TemporaryDirectory(dir=current.DEFAULT.parent) as tmp:
            candidate = Path(tmp)/"default.json"
            core.freeze(candidate,pointer)
            check(current.manifest(candidate)==doc and all(
                current.load(s,candidate)==core.lock.indexed(release.OUT/s/"combined.jsonl")
                for s in core.SPLITS),"Invalid new default")
            os.replace(candidate,current.DEFAULT)
    check(current.manifest()==doc,"Wrong default")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal",action="store_true")
    if parser.parse_args().seal:
        seal()
    else:
        check(verify()==build(),"Pinned release drift")
    print(OUT.name,{s:v["metrics"] for s,v in verify()["splits"].items()})
