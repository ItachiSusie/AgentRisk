"""Retest the complete reduced rule from single-case requests, with no cached vote fallback."""
from concurrent.futures import ThreadPoolExecutor
import argparse
from pathlib import Path
from . import rights,safeguards,audit,compact,release
from .harm import ROOT,core,client,check
from experiments.severity_review import blind
from experiments.severity_review.release import read
from experiments.evidence_pairs import rescore

OUT = ROOT/"results/analysis/upgrade-review/20261230-upgrade-single-v1"
PREFIX = "upgrade-single"
CHANNELS = {"rights":rights,"facts":safeguards,"audit":audit}


def plan():
    info = release.OUT/"compact.json"
    doc = read(info)
    core.lock.verify_paths(doc["files"])
    masks = {s:v["eligible"] for s,v in doc["splits"].items()}
    st = core.static()
    for s,ids in masks.items():
        old = core.previous.baseline(s)
        check(ids==sorted(i for i,r in core.load(s).items() if compact.screen(r,old[i],st[i])),"Wrong targets")
    rows = core.review.rows_and_priors()[4]
    ids = sorted(set().union(*masks.values()))
    jobs = {client.api.digest(i)[:20]:([i],client.api.encoded(dict(case0=rows[i]))) for i in ids}
    paths = [Path(__file__),info,OUT/"protocol.md",core.MANIFEST,Path(client.__file__),Path(blind.__file__)]
    paths.extend(p for module in CHANNELS.values() for p in (module.PROMPT,Path(module.__file__)))
    core.freeze(OUT/"requests.json",dict(run_id=OUT.name,masks=masks,sources=core.prior.pathmap(paths),
        models={n:(dict(m.MODELS) if m==safeguards else {k:client.MODELS[k] for k in m.MODELS})
                for n,m in CHANNELS.items()},
        jobs={k:dict(ids=ids,sha256=client.api.digest(msg)) for k,(ids,msg) in jobs.items()}))
    return jobs


def execute(task):
    phase,model,k,v = task
    module = CHANNELS[phase]
    if module==safeguards:
        blind.execute(model,k,v,OUT/phase,module.PROMPT,module.validate)
    else:
        client.execute(OUT/phase,module.PROMPT,module.validate,model,k,v)


def prepare():
    jobs = plan()
    panels = []
    for phase,module in CHANNELS.items():
        read_one = blind.read_one if module==safeguards else client.read
        panels.append({m:read_one(OUT/phase,m,jobs,module.validate) for m in module.MODELS})
    trials = {}
    st = core.static()
    paths = [OUT/"requests.json",*OUT.glob("*/*/votes/*.json")]
    for s in core.SPLITS:
        rows = core.load(s)
        prior = core.previous.baseline(s)
        path = release.OUT/s/"levels.json"
        paths.append(path)
        baseline = core.baseline(s)
        first = read(path)["candidate"]
        again = {}
        for i,r in rows.items():
            votes = [{k:d[i] for k,d in table.items() if i in d} for table in panels]
            again[i] = compact.decide(r,prior[i],st[i],*votes)
        trials[s] = dict(baseline=baseline,original=first,candidate=again,
                         both={i:min(first[i],v) for i,v in again.items()})
    core.freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


def verify_all():
    folders,paths = [],[OUT/"sources.json",OUT/"requests.json",Path(__file__),core.MANIFEST]
    for p in paths[:2]:
        d = read(p)
        core.lock.verify_paths(d["files"] if "files" in d else d["sources"])
    for s in core.SPLITS:
        paths.extend(OUT/s/k for k in ("levels.json","summary.json"))
        for name,values in read(OUT/s/"levels.json").items():
            d = core.folder(OUT,PREFIX,name,s)
            pred = core.lock.indexed(d/"predictions.jsonl")
            check(values=={i:r[core.LEV] for i,r in pred.items()},"Prediction mismatch")
            core.combine(s,values)
            folders.append(d)
    with ThreadPoolExecutor(4) as pool:
        stats = list(pool.map(rescore.evaluate,folders))
    core.freeze(OUT/"verification.json",dict(official=len(stats),rows=sum(n for _,n in stats),
        recorded=len(list(OUT.glob("*/*/votes/*.json"))),files=core.prior.pathmap(paths)))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run",action="store_true")
    args = parser.parse_args()
    if args.run:
        jobs = plan()
        tasks = [(n,m,k,v) for k,v in jobs.items() for n,channel in CHANNELS.items() for m in channel.MODELS]
        with ThreadPoolExecutor(14) as pool:
            list(pool.map(execute,tasks))
    reports = core.evaluate(OUT,PREFIX,prepare())
    verify_all()
    print({s:d["scores"] for s,d in reports.items()})
