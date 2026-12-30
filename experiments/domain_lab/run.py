"""Freeze the entire experiment before scoring. Existing artifacts are read-only."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"src")]
from experiments.domain_lab import model, data
from experiments.domain_lab.data import RUN, OUT, DOM, DRV, LEV, check, digest, by_id
from experiments.task2b_gpt_prompt.score import evaluator_run
from harness.policy import decide
from evaluate import task3_metrics
from src.common import jaccard, validate_prediction


def record(path, obj):
    content = json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2)+"\n"
    if path.exists():
        check(content==path.read_text(),f"Source or output mismatch: {path}")
    else:
        with path.open("x") as f:
            f.write(content)


def paths():
    code = sorted(Path(__file__).parent.glob("*.py"))
    others = [OUT/"protocol.md", ROOT/"src/evaluate.py", ROOT/"src/common.py",
              ROOT/"data/raw/train.jsonl", ROOT/"data/raw/dev.jsonl",
              ROOT/"data/policies/illustrative-v1.json", ROOT/"harness/policy.py"]
    return {str(p.relative_to(ROOT)):digest(p) for p in code+others}


def predict(cache_root):
    views, controls, partitions, files = data.load(cache_root)
    ids = sorted(views)
    record(OUT/"frozen.json",dict(run_id=RUN,sources=files,code_and_data=paths(),
                                   local_cache={p.name:d for p,d in data.qwen.DIGESTS.items()},
                                   partitions=[dict(split=s,fit=f,test=t) for s,f,t in partitions]))
    matrices = data.kernels(cache_root,ids)
    index = {i:k for k,i in enumerate(ids)}
    train = by_id(ROOT/"data/raw/train.jsonl")
    result = {s:{} for s in controls}
    for name, fit, test in partitions:
        labels = {i:train[i][DOM] for i in fit}
        check(set(fit).isdisjoint(test) and len(labels)==len(fit), "Training overlap or duplicate")
        w = model.fit([views[i] for i in fit], list(labels.values()))
        q = data.evidence(matrices,index,fit,test,labels)
        for i,text in zip(test,q):
            check(i not in result[name], "Scored twice")
            x = controls[name][i]
            predicted = model.predict(w,views[i],text,x["strong"],x["level"])
            result[name][i] = {**x, **{a:sorted(v) for a,v in predicted.items()}}
            for a in predicted:
                validate_prediction({DOM:result[name][i][a]},"task2a")
        print(name,len(fit),len(test),flush=True)
    for name, rows in result.items():
        check(rows.keys()==controls[name].keys(), "Lost records")
        record(OUT/f"{name}-predictions.json",rows)
    record(OUT/"sealed.json",{p.name:digest(p) for p in [OUT/"frozen.json",*sorted(OUT.glob("*-predictions.json"))]})


def action(level,domains,drivers):
    return decide(level,domains,drivers)[0]


def summarize(split,rows,stage):
    ids = sorted(rows)
    source = "dev" if split=="dev" else "train"
    path = "data/raw/"+source+".jsonl"
    gold = by_id(ROOT/path)
    groups = by_id(ROOT/"data/raw/split_manifest.jsonl")
    folds = json.loads((ROOT/"data/splits/train_cv5_folds.json").read_text())["folds"]
    _, inv = np.unique([groups[i]["scenario_group"] for i in ids],return_inverse=True)
    n = len(set(inv))
    rng = np.random.default_rng(731)
    weights = rng.multinomial(n,np.ones(n)/n,size=5000)[:,inv].astype(float)
    weights /= weights.sum(axis=1,keepdims=True)
    refs = {i:action(gold[i][LEV],gold[i][DOM],gold[i][DRV]) for i in ids}
    scores, utility = {}, {}
    for a in sorted(set(rows[ids[0]])-{"level","drivers"}):
        values = {i:rows[i][a] for i in ids}
        cfg = dict(run_id=RUN,model="combined",task="task2a",split="dev" if split=="dev" else "train-cv",
                   arm=a,cohort=split,data_file=path,excluded_ids=sorted(gold.keys()-values.keys()),
                   fixed_level=data.LEVELS[split],protocol=str((OUT/"protocol.md").relative_to(ROOT)),
                   seal_sha256=digest(OUT/"sealed.json"))
        folder = Path("results/combined/task2a")/f"domain-lab-{a}-{split}"/RUN
        m = evaluator_run(stage/folder,cfg,DOM,values)
        check(m["complete"] and m["n_success"]==len(ids),"Incomplete scores")
        utility[a] = np.asarray([jaccard(values[i],gold[i][DOM]) for i in ids])
        check(abs(m["task2a_mean_jaccard"]-utility[a].mean())<1e-10,"Jaccard mismatch")
        actions = {i:action(rows[i]["level"],values[i],rows[i]["drivers"]) for i in ids}
        details = task3_metrics(actions,refs)
        scores[a] = dict(mean=m["task2a_mean_jaccard"], exact=int((utility[a]==1).sum()),
                         single_missing=sum(set(values[i])<set(gold[i][DOM]) for i in ids),
                         extra_label=sum(set(values[i])>set(gold[i][DOM]) for i in ids),
                         replay_macro_f1=details["task3_macro_f1"],
                         false_proceed=sum(actions[i]=="Proceed" and refs[i]!="Proceed" for i in ids),
                         block_to_proceed=sum(actions[i]=="Proceed" and refs[i]=="Abstain / Block" for i in ids))
    comparisons = {}
    for baseline in ("base","strong"):
        for name in scores:
            if name==baseline:
                continue
            diff = utility[name]-utility[baseline]
            q = np.quantile(weights @ diff,[.025,.05,.95,.975])
            comps = dict(delta=float(diff.mean()),ci90=q[1:3].tolist(),ci95=q[[0,3]].tolist(),
                         better=int((diff>0).sum()),worse=int((diff<0).sum()),
                         changed=sum(set(rows[i][name])!=set(rows[i][baseline]) for i in ids))
            if split!="dev":
                comps["by_fold"] = {str(f):float(np.mean([d for i,d in zip(ids,diff) if folds[i]==f]))
                                    for f in sorted(set(folds[i] for i in ids))}
            comparisons[f"{name}_vs_{baseline}"] = comps
    return dict(run_id=RUN,split=split,n=len(ids),groups=n,scores=scores,comparisons=comparisons)


def score(verify):
    sealed = json.loads((OUT/"sealed.json").read_text())
    check(all(digest(OUT/k)==v for k,v in sealed.items()), "Prediction or manifest drift")
    frozen = json.loads((OUT/"frozen.json").read_text())
    check(paths()==frozen["code_and_data"], "Code or data drift")
    with TemporaryDirectory() as tmp:
        stage = Path(tmp) if verify else ROOT
        for split in ("gate","dev","train"):
            pred = json.loads((OUT/f"{split}-predictions.json").read_text())
            stats = summarize(split,pred,stage)
            target = OUT/f"{split}-summary.json"
            if verify:
                check(json.loads(target.read_text())==stats, "Score verification failure")
            else:
                record(target,stats)
            print(split,{a:round(v["mean"],5) for a,v in stats["scores"].items()})
        if verify:
            for p in stage.glob("results/combined/task2a/*/*/*"):
                check(p.read_bytes()==(ROOT/p.relative_to(stage)).read_bytes(),str(p))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-root",type=Path,default=ROOT)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--predict",action="store_true")
    modes.add_argument("--score",action="store_true")
    args = parser.parse_args()
    if args.predict:
        predict(args.cache_root.resolve())
    else:
        score(not args.score)

