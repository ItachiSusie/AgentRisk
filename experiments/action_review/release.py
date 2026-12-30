"""Export Task 3 alternatives without changing the selected intervention or upstream predictions."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from experiments.action_lock import core
from experiments.action_lock.core import ROOT, INT, LEV, DOM, DRV, check, lock, freeze, active
from experiments.evidence_pairs import rescore
from experiments.action_evidence import run as prior
from experiments.action_calibration import run as calibration
from . import run, confirm, crosscheck, stable, consensus, guard, selected, duel

OUT = core.OUT.parent/"20261230-action-followup-v1"
PREFIX = "action-followup"
RUNS = {prior.OUT:"action-evidence",calibration.OUT:"action-calibration",
        **{m.OUT:m.PREFIX for m in (run,confirm,crosscheck,stable,consensus,guard)},OUT:PREFIX}


def prepare():
    data = json.loads((OUT/"selection.json").read_text())
    locations = {p.name:p for p in RUNS if p!=OUT}
    sources = [core.CURRENT,core.MANIFEST,Path(__file__),Path(selected.__file__),OUT/"selection.json"]
    votes = duel.read()
    fam = run.family.load()
    trials = {}
    for s in core.SPLITS:
        trials[s] = {"baseline":core.baseline(s)}
        for name,source in data.items():
            if name=="expanded":
                continue
            run_id,arm = source
            path = locations[run_id]/s/"actions.json"
            records = json.loads(path.read_text())
            check(trials[s]["baseline"]==records["baseline"], "Different comparison cohort")
            trials[s][name] = records[arm]
            sources.append(path)
        paths = [run.OUT/s/"panel.json",stable.OUT/s/"retest.json",crosscheck.OUT/s/"actions.json"]
        sources.extend(paths)
        panel,retest,first = [json.loads(p.read_text()) for p in paths]
        check(data["expanded"]==["candidate","20261230-action-crosscheck-v1","seek"],"Wrong extension")
        trials[s]["expanded"] = {}
        for i,row in core.load(s).items():
            item = panel[i]
            single = retest.get(i,{}).get("after",{})
            args = (row,item["labels"],item["ballots"],single)
            check(selected.predict(*args)==trials[s]["candidate"][i],"Compact rule mismatch")
            count = sum(run.FIN in fam[m][i][DOM] for m in run.family.DIRECT)
            pair = [run.LABEL[v["decision"]] for v in votes[s].get(i,{}).values() if run.supported(v)]
            x = selected.expanded(*args,count,pair)
            expected = first["seek"][i] if row[INT]==core.P else trials[s]["candidate"][i]
            check(x==expected,"Extension mismatch")
            trials[s]["expanded"][i] = x
    freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(sources)))
    return trials


def export(trials):
    selected = ("candidate","expanded")
    for s in core.SPLITS:
        original = core.load(s)
        raw = lock.indexed(ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl"))
        truth = {i:active.policy(raw[i]) for i in original}
        report = {"baseline":active.joint(original,raw,truth)}
        for name in selected:
            source = core.folder(OUT,PREFIX,name,s)
            values = {i:r[INT] for i,r in lock.indexed(source/"predictions.jsonl").items()}
            check(values==trials[s][name], "Mismatched predictions")
            combined = core.combine(s,values)
            check(all(all(v[k]==original[i][k] for k in core.FIXED) for i,v in combined.items()),
                  "A frozen task was changed")
            dest = OUT/s/("combined.jsonl" if name=="candidate" else "expanded.jsonl")
            core.score.model.cli.frozen(dest,"".join(core.score.model.encoded(row)+"\n"
                                       for i,row in sorted(combined.items())))
            check(lock.indexed(dest)==combined, "Export mismatch")
            changes = {i:dict(old=original[i][INT],new=a,reference=truth[i])
                       for i,a in sorted(values.items()) if original[i][INT]!=a}
            confusion = {a:dict(Counter(values[i] for i in original if truth[i]==a)) for a in sorted(set(truth.values()))}
            report[name] = dict(sha256=lock.digest(dest),changes=changes,source=active.rel(source),
                                joint=active.joint(combined,raw,truth),confusion=confusion)
        freeze(OUT/s/"comparison.json",report)


def verify_all():
    doc = core.verify()
    proof = core.release.OUT/"verification.json"
    lock.verify_paths(json.loads(proof.read_text())["files"])
    paths = [core.MANIFEST,core.CURRENT,Path(__file__),ROOT/"src/evaluate.py",proof]
    folders = []
    for directory in RUNS:
        manifest = directory/"sources.json"
        if manifest.exists():
            obj = json.loads(manifest.read_text())
            lock.verify_paths(obj.get("files",obj.get("inputs",{})))
            paths.append(manifest)
    for s in core.SPLITS:
        original = core.load(s)
        expected = doc["splits"][s]["metrics"]
        # Also rescore the newly pinned Task 1 and all companion predictions.
        for task,field in active.FIELDS.items():
            folder = (core.previous.folder(core.release.OUT,core.release.PREFIX,"candidate",s)
                      if task=="task1" else active.folder(task,s))
            values = lock.indexed(folder/"predictions.jsonl")
            check(values.keys()==original.keys() and all(r[field]==original[i][field] for i,r in values.items()),
                  "Pinned prediction mismatch")
            metrics = json.loads((folder/"metrics.json").read_text())
            check(abs(metrics[active.METRICS[task]]-expected[task])<1e-12,"Pinned score mismatch")
            folders.append(folder)
        for directory,prefix in RUNS.items():
            arms = json.loads((directory/s/"actions.json").read_text())
            meta = json.loads((directory/s/"summary.json").read_text())
            check(meta["frozen"]==core.RUN and meta["scores"].keys()==arms.keys(),"Wrong selection")
            check(meta["unchanged"]=={k:v for k,v in expected.items() if k!="task3"},"Changed scores")
            check(arms["baseline"]=={i:r[INT] for i,r in original.items()},"Changed baseline")
            for name,values in arms.items():
                folder = core.folder(directory,prefix,name,s)
                cfg = json.loads((folder/"config.json").read_text())
                check(cfg["cohort"]==s and cfg["frozen"]==core.RUN and cfg["arm"]==name and
                      cfg["policy_id"]==core.DEFAULT_POLICY,"Inconsistent configuration")
                pred = lock.indexed(folder/"predictions.jsonl")
                check(pred.keys()==values.keys()==original.keys() and
                      all(v==dict(example_id=i,**{INT:values[i]}) for i,v in pred.items()),"Wrong predictions")
                score = json.loads((folder/"metrics.json").read_text())["task3_macro_f1"]
                check(abs(score-meta["scores"][name])<1e-12,"Different F1")
                folders.append(folder)
            paths.extend([directory/s/"actions.json",directory/s/"summary.json"])
        paths.extend(OUT/s/n for n in ("comparison.json","combined.jsonl","expanded.jsonl"))
    check(len(set(folders))==len(folders),"Duplicate evaluations")
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(rescore.evaluate,folders))
    for folder in folders:
        paths.extend(folder/n for n in ("metrics.json","config.json","predictions.jsonl"))
    report = dict(official=len(folders),new=len(folders)-4*len(core.SPLITS),rows=sum(n for k,n in results),
                  runs=Counter(k for k,n in results),files=core.prior.pathmap(paths))
    freeze(OUT/"verification.json",report)
    print(report["official"],"directories and",report["rows"],"predictions checked")


if __name__=="__main__":
    trials = prepare()
    core.evaluate(OUT,PREFIX,trials)
    export(trials)
    verify_all()
