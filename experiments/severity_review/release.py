"""Export a severity-only preview, verify lineage and independently repeat each score."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json

from . import join, frontier, adjudicate, stable, impact, blind, match, minor, interval, repeat
from . import independent, short
from .join import ROOT, core, check, freeze, LEV
from experiments.action_review import ranking as prior_rank, promote
from experiments.combined_release import ranking
from experiments.evidence_pairs import rescore

OUT = core.OUT.parent/"20261230-severity-followup-v1"
PREFIX = "severity-followup"
BOARD = prior_rank.OUT/"snapshot.json"
BRANCHES = dict(baseline="baseline",candidate="both",expanded="unfiltered",adjacent="extra",full="full")
RUNS = {join.policy.OUT:"severity-policy", join.model.OUT:"severity-model",
        **{m.OUT:m.PREFIX for m in (join,frontier,adjudicate,stable)}, OUT:PREFIX}
REVIEWS = (impact,blind,match,minor,interval,repeat,independent,short)


def read(path):
    return json.loads(path.read_text())


def prepare():
    paths = [Path(__file__),core.MANIFEST,OUT/"selection.md",stable.OUT/"sources.json",
             BOARD,Path(ranking.__file__)]
    trials = {}
    for s in core.SPLITS:
        path = stable.OUT/s/"levels.json"
        arms = read(path)
        check(arms["baseline"]==core.baseline(s),"Changed baseline")
        trials[s] = {name:arms[key] for name,key in BRANCHES.items()}
        paths.append(path)
    freeze(OUT/"selection.json",dict(run_id=OUT.name,source=stable.OUT.name,branches=BRANCHES,
                                      frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


def export(trials, reports):
    core.lock.verify_paths(read(OUT/"selection.json")["files"])
    metrics = core.verify()["splits"]["dev"]["metrics"]
    estimates = {name:ranking.estimate(read(BOARD),dict(metrics,task1=v))
                 for name,v in reports["dev"]["scores"].items()}
    freeze(OUT/"rank-estimate.json",dict(snapshot=core.active.rel(BOARD),**estimates))
    for s in core.SPLITS:
        before = core.load(s)
        gold = core.lock.indexed(ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl"))
        truth = {i:core.active.policy(gold[i]) for i in before}
        info = dict(lock=core.RUN,joint_baseline=core.active.joint(before,gold,truth))
        for name,dest in (("candidate","combined.jsonl"),("expanded","expanded.jsonl")):
            folder = core.folder(OUT,PREFIX,name,s)
            values = {i:r[LEV] for i,r in core.lock.indexed(folder/"predictions.jsonl").items()}
            check(values==trials[s][name],"Wrong export")
            rows = core.combine(s,values)
            check(all(r[k]==before[i][k] for i,r in rows.items() for k in core.FIXED),"Moved fixed field")
            data = {i:dict(example_id=i,**r) for i,r in sorted(rows.items())}
            target = OUT/s/dest
            core.score.model.cli.frozen(target,"".join(core.score.model.encoded(v)+"\n" for v in data.values()))
            check(core.lock.indexed(target)==data,"Export mismatch")
            edits = {i:dict(old=before[i][LEV],new=v,reference=gold[i][LEV])
                     for i,v in values.items() if v!=before[i][LEV]}
            info[name] = dict(source=core.active.rel(folder),sha256=core.lock.digest(target),
                              joint=core.active.joint(rows,gold,truth),changes=edits)
        freeze(OUT/s/"comparison.json",info)


def diagnostics(trials):
    direct = independent.read()
    retry = short.read()
    blind_views = blind.read()
    for s,arms in trials.items():
        rows = {}
        masks = read(independent.OUT/"requests.json")["masks"][s]
        for i in masks:
            check(i not in direct[s] or i not in retry,"Retested valid decision")
            v = direct[s].get(i) or retry.get(i)
            rows[i] = dict(old=arms["baseline"][i],candidate=arms["candidate"][i],
                           expanded=arms["expanded"][i],deep=v,short=i not in direct[s],
                           blind={k:t.get(i) for k,t in blind_views.items()})
        freeze(OUT/s/"diagnostic.json",rows)


def usage(paths):
    table = defaultdict(Counter)
    for m in REVIEWS:
        source = m.OUT/"requests.json"
        core.lock.verify_paths(read(source)["sources"])
        paths.append(source)
        for path in sorted(m.OUT.rglob("votes/*.json")):
            paths.append(path)
            record = read(path)
            counts = table[str(path.parent.parent.relative_to(m.OUT.parent))]
            counts["batches"] += 1
            counts[record["status"]] += 1
            counts["votes"] += len(record["votes"])
            for k in ("prompt_tokens","completion_tokens"):
                counts[k] += record["attempts"][-1].get(k) or 0
    freeze(OUT/"usage.json",dict(recorded_batches=sum(v["batches"] for v in table.values()),
                                 channels=dict(table)))


def verify_all():
    doc = core.verify()
    paths = [core.MANIFEST,OUT/"selection.json",OUT/"rank-estimate.json",ROOT/"src/evaluate.py",
             Path(rescore.__file__),OUT/"usage.json"]
    usage(paths)
    folders, pinned = [], []
    for path in RUNS:
        if path!=OUT:
            p = path/"sources.json"
            src = read(p)
            core.lock.verify_paths(src["files"] if "files" in src else src["inputs"])
            paths.append(p)
    for s in core.SPLITS:
        pinned.extend(promote.selected(s).values())
        fixed = core.fixed(s)
        check(fixed==read(core.OUT/s/"fixed.json"),"Moved fixed labels")
        baseline = core.baseline(s)
        for path,prefix in RUNS.items():
            arms = read(path/s/"levels.json")
            summary = read(path/s/"summary.json")
            check(arms["baseline"]==baseline and summary["frozen"]==core.RUN and
                  summary["scores"].keys()==arms.keys(),"Inconsistent inputs")
            check(summary["unchanged"]=={k:v for k,v in doc["splits"][s]["metrics"].items()
                                         if k!="task1"},"Fixed metric changed")
            paths.extend([path/s/"levels.json",path/s/"summary.json"])
            for name,levels in arms.items():
                folder = core.folder(path,prefix,name,s)
                cfg = read(folder/"config.json")
                check(cfg["arm"]==name and cfg["cohort"]==s and cfg["frozen"]==core.RUN,"Wrong inputs")
                check(read(folder/"metrics.json")["task1_mae"]==summary["scores"][name],"Wrong score")
                pred = core.lock.indexed(folder/"predictions.jsonl")
                assembled = core.assemble(fixed,levels)
                check(assembled.keys()==pred.keys() and all(
                    pred[i][LEV]==row[LEV] and all(row[k]==fixed[i][k] for k in core.FIXED)
                    for i,row in assembled.items()),"Inconsistent prediction")
                folders.append(folder)
        paths.extend(OUT/s/n for n in ("comparison.json","diagnostic.json","combined.jsonl","expanded.jsonl"))
    check(len(set(folders+pinned))==len(folders)+len(pinned),"Duplicate score")
    with ThreadPoolExecutor(6) as pool:
        stats = list(pool.map(rescore.evaluate,folders+pinned))
    freeze(OUT/"verification.json",dict(runs=Counter(k for k,n in stats),task1=len(folders),
           pinned=len(pinned),rows=sum(n for k,n in stats),files=core.prior.pathmap(paths)))
    print(len(folders),"Task 1 and",len(pinned),"previous scores reproduced")


if __name__=="__main__":
    data = prepare()
    export(data,core.evaluate(OUT,PREFIX,data))
    diagnostics(data)
    verify_all()
