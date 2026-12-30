"""Pin the accepted Kimi drivers alongside Task 1/3. Experiments may supply only domains."""
from pathlib import Path
import argparse
import json
import re
import sys
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.frozen_actions import compare,lock
from experiments.kimi_residual import isolate,repeat,review,checks,analog
from experiments.kimi_boundary import run as kb
from experiments.evidence_pairs import score
from experiments.evidence_pairs.score import DOM,DRV,LEV,INT,freeze,check
from experiments.task2b_gpt_prompt.score import evaluator_run
from common import jaccard,validate_prediction

SPLITS=lock.SPLITS
FIXED=(LEV,DRV,INT)
RUN="20261230-task12b3-lock-v1"
OUT=ROOT/"results/analysis/frozen-actions"/RUN
MANIFEST=OUT/"manifest.json"
SOURCE=OUT.parent/"20261230-kimi-followup-v1"
EARLIER=OUT.parent/"20261230-label-followup-v1"
POLICY=lock.POLICY


def pathmap(paths):
    return {str(p.relative_to(ROOT)):lock.digest(p) for p in paths}


def folder(split):
    return ROOT/"results/combined/task2b"/("fixed-drivers-"+split)/RUN


def labels_path(split,task):
    return ROOT/"results/combined"/task/("kimi-isolate-both-"+split)/isolate.RUN


def score_arm(dest,split,task,arm,predictions):
    source="data/raw/"+("dev.jsonl" if split=="dev" else "train.jsonl")
    raw=lock.indexed(ROOT/source)
    check(predictions.keys() <= raw.keys(),"Foreign target")
    config=dict(task=task,model="combined",run_id=dest.name,cohort=split,
                split="dev" if split=="dev" else "train-cv",data_file=source,arm=arm,
                frozen=RUN,source_run=isolate.RUN,branch="both",policy_id=POLICY,
                excluded_ids=sorted(raw.keys()-predictions.keys()))
    metrics=evaluator_run(dest,config,compare.FIELDS[task],dict(sorted(predictions.items())))
    check(metrics["complete"] and metrics["n_total"]==len(predictions),"Incomplete scoring")
    return metrics[score.METRICS[compare.FIELDS[task]]]


def driver_rule(previous,signals):
    """Recreate 'both' from the pre-Kimi answer and the four original independent judgments."""
    validate_prediction({DRV:previous[DRV]},"task2b")
    use=signals.get
    if review.empty(previous) and use("initial") and use("facts"):
        answer=repeat.retained(previous,"health",signals)[DRV]
    elif kb.pair(previous[DRV]):
        check(bool(use("rights") and use("analogy")),"Missing boundary evidence")
        answer=repeat.retained(previous,"boundary",signals)[DRV]
    else:
        answer=previous[DRV]
    validate_prediction({DRV:answer},"task2b")
    return list(answer)


def evidence():
    return {"initial":review.read(review.OUT,review.plan()),
            "facts":review.read(checks.OUT,checks.plan()),
            "rights":kb.votes(kb.jobs()),"analogy":review.read(analog.OUT,analog.plan())}


def seal():
    upstream=lock.manifest()
    check(POLICY==lock.DEFAULT_POLICY,"Policy changed")
    verified=json.loads((SOURCE/"verification.json").read_text())
    check(verified["source"]==isolate.RUN and verified["branch"]=="both","Unapproved branch")
    signals=evidence()
    files=[lock.MANIFEST,SOURCE/"verification.json",Path(__file__)]
    files += [Path(m.__file__) for m in (repeat,isolate,repeat.combine,repeat.boundary,repeat.refine,review,kb,checks,analog)]
    for mod in (review,kb,checks,analog):
        files += [mod.OUT/"requests.json",*sorted((mod.OUT/"votes").glob("*.json"))]
    doc=dict(run_id=RUN,policy=POLICY,task13=lock.RUN,source=SOURCE.name,
             task2b=isolate.RUN,branch="both",fixed=FIXED,inputs=pathmap(files),splits={})
    for s in SPLITS:
        pins=lock.frozen(s)
        combined=SOURCE/s/"combined.jsonl"
        original=EARLIER/s/"combined.jsonl"
        check(lock.digest(combined)==verified["export"][s]["sha256"],"Original export changed")
        prior=lock.indexed(original)
        full=lock.indexed(combined)
        meta=json.loads((SOURCE/s/"sources.json").read_text())
        check(meta["split"]==s and meta["policy"]==POLICY,"Invalid metadata")
        inputs=[combined,original,SOURCE/s/"sources.json"]
        check(prior.keys()==full.keys()==pins.keys(),"Wrong input sets")
        for task,f in compare.FIELDS.items():
            path=labels_path(s,task)/"predictions.jsonl"
            check(meta[task]==dict(source=str(path.parent.relative_to(ROOT)),sha256=lock.digest(path)),
                  "Different label source")
            rows=lock.indexed(path)
            check(rows.keys()==pins.keys() and all(r[f]==full[i][f] for i,r in rows.items()),"Label mismatch")
            inputs.append(path)
        labels={}
        for i,r in full.items():
            check(all(pins[i][f]==r[f] for f in (LEV,INT)), "Fixed task drift")
            labels[i]=driver_rule(prior[i],{k:v[i] for k,v in signals.items() if i in v})
            check(labels[i]==r[DRV],"Driver replay failed "+i)
        metrics=dict(upstream["splits"][s]["metrics"])
        metrics["task2b"]=score_arm(folder(s),s,"task2b","both",labels)
        check(metrics["task2b"]==json.loads((labels_path(s,"task2b")/"metrics.json").read_text())
              ["task2b_mean_jaccard"],"Different driver metric")
        inputs.extend(folder(s)/p for p in ("config.json","predictions.jsonl","metrics.json"))
        doc["splits"][s]=dict(n=len(pins),metrics=metrics,inputs=pathmap(inputs))
        print(s,len(pins),metrics,flush=True)
    freeze(MANIFEST,doc)


def manifest():
    doc=json.loads(MANIFEST.read_text())
    check(doc["run_id"]==RUN and doc["task2b"]==isolate.RUN and doc["branch"]=="both"
          and doc["policy"]==POLICY==lock.DEFAULT_POLICY and doc["fixed"]==list(FIXED),"Lock changed")
    lock.verify_paths(doc["inputs"])
    return doc


def base_rows(split,doc=None):
    check(split in SPLITS,"Invalid split")
    meta=(manifest() if doc is None else doc)["splits"][split]
    lock.verify_paths(meta["inputs"])
    rows=lock.indexed(SOURCE/split/"combined.jsonl")
    drivers=lock.indexed(folder(split)/"predictions.jsonl")
    pins=lock.frozen(split)
    check(rows.keys()==pins.keys()==drivers.keys() and len(rows)==meta["n"],"Incomplete lock")
    for i,r in rows.items():
        check(r[DRV]==drivers[i][DRV] and all(pins[i][k]==r[k] for k in (LEV,INT)),"Fixed task changed")
    return rows


def baseline(split):
    return {i:r[DOM] for i,r in base_rows(split).items()}


def assemble(base,domains):
    check(base.keys()==domains.keys(),"Mismatched domain IDs")
    merged={}
    for i,r in base.items():
        validate_prediction({DOM:domains[i]},"task2a")
        merged[i]={DOM:domains[i],**{k:r[k] for k in FIXED}}
    return merged


def combine(split,domains):
    return assemble(base_rows(split),domains)


def evaluate(out,prefix,trials):
    check(trials.keys()==set(SPLITS) and re.fullmatch("[a-z0-9-]+",prefix),"Unexpected cohort or prefix")
    doc=manifest()
    check("baseline" in trials["gate"] and "candidate" in trials["gate"],"Missing main arms")
    for s in SPLITS:
        data=base_rows(s,doc)
        arms=trials[s]
        check(arms.keys()==trials["gate"].keys(),"Different arms across cohorts")
        check(arms["baseline"]=={i:r[DOM] for i,r in data.items()},"Wrong domain comparator")
        check(all(re.fullmatch("[A-Za-z0-9_-]+",name) for name in arms),"Invalid label")
        freeze(out/s/"predictions.json",{k:assemble(data,v) for k,v in arms.items()})
    result={}
    groups=lock.indexed(score.GROUP_FILE)
    folds=review.cohorts()[2]
    for s in SPLITS:
        rows=json.loads((out/s/"predictions.json").read_text())
        raw=lock.indexed(ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl"))
        ref=base_rows(s,doc)
        ids=sorted(ref)
        n,w=compare.weights(ids,groups)
        summary=dict(run_id=out.name,frozen=RUN,unchanged=doc["splits"][s]["metrics"],
                     n=len(ids),groups=n,seed=731,draws=len(w),scores={},vs_baseline={})
        def utility(v):
            return np.array([jaccard(raw[i][DOM],v[i][DOM]) for i in ids])
        start=utility(ref)
        for name,arm in rows.items():
            check(arm.keys()==ref.keys() and all(arm[i][k]==ref[i][k] for i in ids for k in FIXED),
                  "Non-domain prediction changed")
            dest=ROOT/"results/combined/task2a"/f"{prefix}-{name}-{s}"/out.name
            val=score_arm(dest,s,"task2a",name,{i:v[DOM] for i,v in arm.items()})
            u=utility(arm)
            check(abs(val-u.mean())<1e-12,"Metric mismatch")
            delta=u-start
            summary["scores"][name]=val
            summary["vs_baseline"][name]=dict(compare.contrast(delta,ids,w),
                ties=[i for i,d in zip(ids,delta) if d==0 and set(arm[i][DOM])!=set(ref[i][DOM])],
                by_fold={str(f):float(np.mean([d for i,d in zip(ids,delta) if folds.get(i,-1)==f]))
                         for f in sorted({folds.get(i,-1) for i in ids})})
        freeze(out/s/"summary.json",summary)
        result[s]=summary
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--seal",action="store_true")
    if parser.parse_args().seal:
        seal()
    doc=manifest()
    print({s:len(base_rows(s,doc)) for s in SPLITS})
