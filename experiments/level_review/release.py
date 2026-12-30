"""Create a reproducible Task 1 preview with the three approved fields frozen."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from pathlib import Path
import json
from . import collect, support, join, confirm, repeat, anchor, calibrate
from .collect import core, check, freeze, ROOT
from experiments.combined_release import ranking
from experiments.evidence_pairs import rescore

OUT = core.OUT.parent / "20261230-level-followup-v1"
PREFIX = "level-followup"
SOURCE = support.OUT
BRANCH = "strict"
RUNS = {
    **{path: "level-"+name for path,name in (
        (collect.OUT,"impact"),(anchor.OUT,"anchor"),(calibrate.OUT,"calibration"),
        (join.OUT,"join"),(confirm.OUT,"independent"),(repeat.OUT,"repeat"),(support.OUT,"support"))},
    **{ROOT/f"results/analysis/level-{n}/20261230-level-{n}-v1": "level-"+n for n in ("evidence","ensemble")},
    OUT:PREFIX,
}


def prepare():
    trials = {}
    paths = [Path(__file__), OUT/"selection.md", core.MANIFEST, SOURCE/"decision.json",
             ranking.BOARD/"snapshot.json", Path(ranking.__file__)]
    for s in core.SPLITS:
        p = SOURCE/s/"levels.json"
        v = json.loads(p.read_text())
        base = core.baseline(s)
        check(v["baseline"]==base, "Changed comparator")
        expanded = {i:join.agree(old,v[BRANCH][i],v["anchored"][i]) for i,old in base.items()}
        trials[s] = dict(baseline=base, candidate=v[BRANCH], expanded=expanded,
                         previous=v["without_sol"], anchored=v["anchored"], original=v["candidate"])
        paths.append(p)
    freeze(OUT/"selection.json",dict(source=SOURCE.name,branch=BRANCH,files=core.prior.pathmap(paths)))
    return trials


def write_combined(s, levels, dest, src):
    rows = core.combine(s,levels)
    before = core.active.load(s)
    check(all(old[k]==rows[i][k] for i,old in before.items() for k in core.FIXED),"Changed frozen field")
    payload = "".join(core.score.model.encoded(dict(example_id=i,**r))+"\n" for i,r in sorted(rows.items()))
    directory = OUT/s
    target = directory/dest
    core.score.model.cli.frozen(target,payload)
    check(core.lock.indexed(target)=={i:dict(example_id=i,**r) for i,r in rows.items()},"Export mismatch")
    gold = core.lock.indexed(ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl"))
    truth = {i:core.active.policy(gold[i]) for i in rows}
    old_joint = core.active.joint(before,gold,truth)
    new_joint = core.active.joint(rows,gold,truth)
    flips = {i:dict(old=before[i][core.LEV], new=r[core.LEV], reference=gold[i][core.LEV])
             for i,r in rows.items() if r[core.LEV]!=before[i][core.LEV]}
    return dict(sha256=core.lock.digest(target),source=core.active.rel(src),
                joint_baseline=old_joint, joint=new_joint, changes=flips)


def export(trials):
    core.lock.verify_paths(json.loads((OUT/"selection.json").read_text())["files"])
    board = json.loads((ranking.BOARD/"snapshot.json").read_text())
    metrics = dict(core.verify()["splits"]["dev"]["metrics"])
    leaders = {"baseline":ranking.estimate(board,metrics)}
    for s in core.SPLITS:
        details = {}
        for name,dest in (("candidate","combined.jsonl"), ("expanded","expanded.jsonl")):
            folder = core.folder(OUT,PREFIX,name,s)
            levels = {i:r[core.LEV] for i,r in core.lock.indexed(folder/"predictions.jsonl").items()}
            check(levels==trials[s][name],"Task 1 export drift")
            details[name] = write_combined(s,levels,dest,folder)
            if s=="dev":
                score = json.loads((folder/"metrics.json").read_text())["task1_mae"]
                leaders[name] = ranking.estimate(board,dict(metrics,task1=score))
        freeze(OUT/s/"comparison.json",dict(lock=core.RUN, source=SOURCE.name, branch=BRANCH, **details))
    freeze(OUT/"rank-estimate.json",dict(snapshot=core.active.rel(ranking.BOARD/"snapshot.json"), **leaders))


def verify_all():
    doc = core.verify()
    paths,folders,rows = [],[],0
    for s in core.SPLITS:
        previous = core.active.load(s)
        fixed = {i:{k:r[k] for k in core.FIXED} for i,r in previous.items()}
        check(fixed==json.loads((core.OUT/s/"fixed.json").read_text()),"Altered task fields")
        for path,prefix in RUNS.items():
            arms = json.loads((path/s/"levels.json").read_text())
            summary = json.loads((path/s/"summary.json").read_text())
            check(summary["frozen"]==core.RUN and summary["scores"].keys()==arms.keys(),"Wrong locked snapshot")
            check(arms["baseline"]=={i:r[core.LEV] for i,r in previous.items()},"Moved baseline")
            check(summary["unchanged"]=={t:v for t,v in doc["splits"][s]["metrics"].items() if t!="task1"},
                  "Other score changed")
            for name,values in arms.items():
                folder = core.folder(path,prefix,name,s)
                cfg = json.loads((folder/"config.json").read_text())
                saved = json.loads((folder/"metrics.json").read_text())
                check(cfg["cohort"]==s and cfg["arm"]==name and cfg["frozen"]==core.RUN,"Source mismatch")
                check(saved["task1_mae"]==summary["scores"][name],"Score mismatch")
                pred = core.lock.indexed(folder/"predictions.jsonl")
                assembled = core.assemble(fixed,values)
                check(assembled.keys()==pred.keys() and all(pred[i][core.LEV]==r[core.LEV] and
                      all(r[f]==previous[i][f] for f in core.FIXED) for i,r in assembled.items()),"Prediction mismatch")
                folders.append(folder)
                rows += len(assembled)
            paths.extend([path/s/"levels.json",path/s/"summary.json"])
        paths.extend(OUT/s/n for n in ("comparison.json","combined.jsonl","expanded.jsonl"))
    check(len(set(folders))==len(folders),"Duplicate official result")
    with ThreadPoolExecutor(6) as pool:
        stats = Counter(k for k,n in pool.map(rescore.evaluate,folders))
    paths.extend([core.MANIFEST,OUT/"selection.json",OUT/"rank-estimate.json",ROOT/"src/evaluate.py"])
    freeze(OUT/"verification.json",dict(runs=stats, official=len(folders), rows=rows, files=core.prior.pathmap(paths)))
    print(len(folders),"official results",rows,"rows checked")


if __name__=="__main__":
    data = prepare()
    core.evaluate(OUT,PREFIX,data)
    export(data)
    verify_all()
