"""Publish a local preview only. Verify previous and new scores without modifying them."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys

from . import direct,ranked,interests,join,harm,rights,rank,shuffle,safeguards,robust,audit
from .harm import ROOT, core, check
from experiments.upgrade_panel import run as panel
from experiments.upgrade_transfer import run as transfer
from experiments.severity_review.release import BOARD, read, ranking
from experiments.evidence_pairs import rescore

OUT = core.OUT.parent/"20261230-upgrade-followup-v1"
PREFIX = "upgrade-followup"
MODULES = (panel,transfer,direct,ranked,interests,join,robust)
RUNS = {**{m.OUT:m.PREFIX for m in MODULES},OUT:PREFIX}
KIT = ROOT/"data/official/starting-kit-20261124"
LEV,INT = core.LEV,core.INT
EXPORTS = {"candidate":"combined","conservative":"conservative"}
BRANCHES = dict(baseline="baseline",candidate="candidate",conservative="simple",original="original",legacy="legacy",asset="asset",social="rights")


def prepare():
    trials = {}
    files = [Path(__file__),OUT/"selection.md",core.MANIFEST,join.OUT/"sources.json",robust.OUT/"sources.json",
             BOARD,Path(ranking.__file__)]
    for s in core.SPLITS:
        path = robust.OUT/s/"levels.json"
        files.extend([path,join.OUT/s/"evidence.json",robust.OUT/s/"checks.json"])
        tab = read(path)
        check(tab["baseline"]==core.baseline(s),"Changed comparator")
        trials[s] = {name:tab[source] for name,source in BRANCHES.items()}
    core.freeze(OUT/"selection.json",dict(run_id=OUT.name,frozen=core.RUN,source=robust.OUT.name,
                 branches=BRANCHES,files=core.prior.pathmap(files)))
    return trials


def starter(file,expected):
    report = json.loads(subprocess.check_output([sys.executable,"-B",str(KIT/"evaluate.py"),
                    str(file),"--gold",str(ROOT/"data/raw/dev.jsonl"),"--task","all"]))
    fields = {"1":"task1_mae","2a":"task2a_jaccard","2b":"task2b_jaccard"}
    result = {"task"+k:report[k]["primary"][v] for k,v in fields.items()}
    check(all(abs(v-expected[k])<1e-12 for k,v in result.items()),"Kit score mismatch")
    return result


def export(trials,meta):
    core.lock.verify_paths(read(OUT/"selection.json")["files"])
    doc = core.verify()
    for s in core.SPLITS:
        old = core.load(s)
        raw = ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl")
        gold = core.lock.indexed(raw)
        truth = {i:core.active.policy(gold[i]) for i in old}
        report = dict(frozen=core.RUN,joint_baseline=core.active.joint(old,gold,truth))
        for name,dest in EXPORTS.items():
            folder = core.folder(OUT,PREFIX,name,s)
            values = {i:v[LEV] for i,v in core.lock.indexed(folder/"predictions.jsonl").items()}
            check(trials[s][name]==values,"Wrong branch")
            rows = core.combine(s,values)
            file = OUT/s/(dest+".jsonl")
            data = {i:dict(example_id=i,**row) for i,row in sorted(rows.items())}
            check(data=={i:{**r,LEV:values[i]} for i,r in old.items()},"Altered other predictions")
            core.score.model.cli.frozen(file,"".join(core.score.model.encoded(r)+"\n" for r in data.values()))
            check(core.lock.indexed(file)==data,"Bad export")
            changes = {i:dict(old=old[i][LEV],new=v,reference=gold[i][LEV],fixed=old[i][INT],
                              policy_before=core.active.policy(old[i]),policy_after=core.active.policy(rows[i]))
                       for i,v in values.items() if old[i][LEV]!=v}
            score = dict(doc["splits"][s]["metrics"],task1=meta[s]["scores"][name])
            report[name] = dict(sha256=core.lock.digest(file),source=core.active.rel(folder),metrics=score,
                joint=core.active.joint(rows,gold,truth),changes=changes)
            if s=="dev":
                report[name]["starter"] = starter(file,score)
        core.freeze(OUT/s/"comparison.json",report)
    metrics = doc["splits"]["dev"]["metrics"]
    estimates = {name:ranking.estimate(read(BOARD),dict(metrics,task1=v))
                 for name,v in meta["dev"]["scores"].items()}
    core.freeze(OUT/"rank-estimate.json",dict(snapshot=core.active.rel(BOARD),**estimates))


def usage(paths):
    stats = defaultdict(Counter)
    for module in (harm,rank,rights,shuffle,safeguards,audit):
        source = module.OUT/"requests.json"
        paths.append(source)
        core.lock.verify_paths(read(source)["sources"])
        for path in sorted(module.OUT.rglob("votes/*.json")):
            paths.append(path)
            result = read(path)
            d = stats[str(path.parent.parent.relative_to(module.OUT.parent))]
            d["batches"] += 1
            d[result["status"]] += 1
            d["valid"] += len(result["votes"])
            for key in ("prompt_tokens","completion_tokens"):
                d[key] += result["attempts"][-1].get(key) or 0
    core.freeze(OUT/"usage.json",dict(batches=sum(v["batches"] for v in stats.values()),
                                      channels=dict(stats)))


def verify_all():
    doc = core.verify()
    folders,old = [],[]
    paths = [OUT/"rank-estimate.json",core.MANIFEST,OUT/"selection.json",OUT/"usage.json",
             ROOT/"src/evaluate.py",KIT/"evaluate.py",KIT/"metrics.py",Path(rescore.__file__)]
    usage(paths)
    for m in MODULES:
        src = m.OUT/"sources.json"
        core.lock.verify_paths(read(src)["files"])
        paths.append(src)
    for s in core.SPLITS:
        old.extend(core.selected(s).values())
        orig,fields = core.baseline(s),core.fixed(s)
        check(fields==read(core.OUT/s/"fixed.json"),"Changed protected fields")
        for path,prefix in RUNS.items():
            paths.extend([path/s/"summary.json",path/s/"levels.json"])
            arms = read(path/s/"levels.json")
            report = read(path/s/"summary.json")
            check(arms["baseline"]==orig and report["frozen"]==core.RUN and
                  report["scores"].keys()==arms.keys(),"Baseline drift")
            check(report["unchanged"]=={k:v for k,v in doc["splits"][s]["metrics"].items()
                                         if k!="task1"},"Other scores changed")
            for name,values in arms.items():
                folder = core.folder(path,prefix,name,s)
                cfg = read(folder/"config.json")
                check(cfg["frozen"]==core.RUN and cfg["arm"]==name and cfg["cohort"]==s,
                      "Wrong configuration")
                check(read(folder/"metrics.json")["task1_mae"]==report["scores"][name],"Score mismatch")
                pred = core.lock.indexed(folder/"predictions.jsonl")
                check(values=={i:v[LEV] for i,v in pred.items()},"Wrong prediction")
                core.constrained(orig,fields,values)
                folders.append(folder)
        paths.extend(OUT/s/n for n in ("combined.jsonl","conservative.jsonl","comparison.json"))
    check(len(set(folders+old))==len(folders)+len(old),"Duplicate score")
    with ThreadPoolExecutor(6) as pool:
        stats = list(pool.map(rescore.evaluate,folders+old))
    core.freeze(OUT/"verification.json",dict(runs=Counter(k for k,n in stats),task1=len(folders),
         pinned=len(old),rows=sum(n for k,n in stats),files=core.prior.pathmap(paths)))
    print(len(folders),"new ratings and",len(old),"pinned scores checked")


if __name__=="__main__":
    trials = prepare()
    export(trials,core.evaluate(OUT,PREFIX,trials))
    verify_all()
