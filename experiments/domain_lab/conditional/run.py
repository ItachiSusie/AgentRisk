"""Additional domain experiment. Regenerate each estimate using --predict and local review cache."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import numpy as np
ROOT = Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.domain_lab import data
from experiments.domain_lab.conditional import pair
from experiments.domain_lab.run import record
from experiments.domain_lab.data import digest, check, by_id, DOM, LEV, DRV
from experiments.task2b_gpt_prompt.score import evaluator_run
from harness.policy import decide
from src.common import jaccard, validate_prediction
from evaluate import task3_metrics

RUN="20261230-domain-conditional-v1"
OUT=data.OUT.parent/RUN
PREFIX="domain-lab-conditional-"


def code():
    paths=[*sorted((ROOT/"experiments/domain_lab").rglob("*.py")),OUT/"protocol.md",
           ROOT/"data/raw/train.jsonl",ROOT/"data/raw/dev.jsonl",ROOT/"src/common.py",ROOT/"src/evaluate.py",
           ROOT/"harness/policy.py",ROOT/"data/policies/illustrative-v1.json"]
    return {str(p.relative_to(ROOT)):digest(p) for p in paths}


def retrieved(cache, views, partitions, files):
    def get(rel):
        path = ROOT/rel
        if not path.exists():
            path = cache/rel
        files[str(rel)] = digest(path)
        return path

    folds = json.loads(get("data/splits/train_cv5_folds.json").read_text())["folds"]
    ds_raw = {}
    for split,mapping in (("train",data.inputs.held.GATE),("dev",data.inputs.sources.DEV)):
        m,sub,k = mapping["deepseek"]
        source = Path("results")/m/sub
        cfg = json.loads(get(source/"config.json").read_text())
        check(k==DOM and "sevgate" not in source.parent.name and not cfg.get("severity_gate")
              and cfg.get("settings", {}).get("gate_rule") in (None,"model"), "Expected raw DeepSeek")
        ds_raw.update(by_id(get(source/"predictions.jsonl")))
    astra = {}
    for split, ids in (("tune",partitions[0][1]),("gate",partitions[0][2]),("dev",partitions[1][2])):
        if split=="tune":
            src = Path("results/analysis/severity-override/20261207-astra-ultra/tune/domains")
        else:
            src = Path("results/analysis/task2a-gpt-prompt/20261204-astra-ultra-direct-effect")/split
        raw = by_id(get(src/("predictions.jsonl" if split=="tune" else "baseline.jsonl")))
        shots = by_id(get(src/"input-index.jsonl"))
        for i in ids:
            pool = shots[i]["shot_ids"]
            check(len(pool)==len(set(pool))==10 and all(k in folds and folds[k]!=folds.get(i) for k in pool),
                  "Astra used examples from the same fold")
            labels = raw[i][DOM]
            check((pair.SAFE not in labels)==raw[i]["material_harm"], "Overridden Astra")
            astra[i] = labels
    return {i:(ds_raw[i][DOM],astra[i]) for i in views}


def predict(cache):
    views, controls, partitions, files = data.load(cache)
    extra = retrieved(cache, views, partitions, files)
    record(OUT/"frozen.json", dict(run_id=RUN, code=code(), sources=files,
                                   partitions=[dict(split=s,fit=f,test=t) for s,f,t in partitions]))
    train = by_id(ROOT/"data/raw/train.jsonl")
    result = {s:{} for s in controls}
    for s,f,t in partitions:
        check(set(f).isdisjoint(t), "Overlapping train and test")
        fitted = {i:views[i] for i in f}
        labels = {i:train[i][DOM] for i in f}
        full = pair.fit(fitted,labels)
        partial = pair.fit({i:pair.omit_deepseek(v) for i,v in fitted.items()},labels)
        for i in t:
            check(i not in result[s], "Scored twice")
            baseline = controls[s][i]
            dynamic = [baseline["base"],*extra[i]]
            pred = pair.predict(full,partial,views[i],dynamic,baseline["level"])
            for val in pred.values():
                validate_prediction({DOM:val},"task2a")
            result[s][i] = {**baseline, **{name:sorted(guess) for name,guess in pred.items()}}
        print(s,len(f),len(t),flush=True)
    for s, rows in result.items():
        check(rows.keys()==controls[s].keys(), "Lost records")
        record(OUT/f"{s}-predictions.json",rows)
    record(OUT/"sealed.json",{p.name:digest(p) for p in [OUT/"frozen.json",*sorted(OUT.glob("*-predictions.json"))]})


def evaluate(stage, s, rows):
    ids = sorted(rows)
    manifest = by_id(ROOT/"data/raw/split_manifest.jsonl")
    groups, inv = np.unique([manifest[i]["scenario_group"] for i in ids],return_inverse=True)
    n = len(groups)
    weights = np.random.default_rng(731).multinomial(n,np.ones(n)/n,size=5000)[:,inv].astype(float)
    weights /= weights.sum(axis=1,keepdims=True)
    path="data/raw/"+("dev" if s=="dev" else "train")+".jsonl"
    gold = by_id(ROOT/path)
    folds = json.loads((ROOT/"data/splits/train_cv5_folds.json").read_text())["folds"]
    ref = {i:decide(gold[i][LEV],gold[i][DOM],gold[i][DRV])[0] for i in ids}
    scores, per, cmp = {}, {}, {}
    for a in sorted(set(rows[ids[0]])-{"level","drivers"}):
        labels = {i:rows[i][a] for i in ids}
        config = dict(model="combined",run_id=RUN, arm=a, cohort=s, task="task2a",
                      split="dev" if s=="dev" else "train-cv", data_file=path,
                      excluded_ids=sorted(gold.keys()-labels.keys()),fixed_level=data.LEVELS[s],
                      protocol=str((OUT/"protocol.md").relative_to(ROOT)),seal_sha256=digest(OUT/"sealed.json"))
        folder=stage/"results/combined/task2a"/f"{PREFIX}{a}-{s}"/RUN
        metrics=evaluator_run(folder,config,DOM,labels)
        per[a] = np.array([jaccard(labels[i],gold[i][DOM]) for i in ids])
        mean = metrics["task2a_mean_jaccard"]
        check(metrics["complete"] and abs(mean-per[a].mean())<1e-10,"Scoring failure")
        acts = {i:decide(rows[i]["level"],labels[i],rows[i]["drivers"])[0] for i in ids}
        scores[a] = dict(mean=mean,exact=int((per[a]==1.).sum()),
                         single_missing=sum(set(labels[i])<set(gold[i][DOM]) for i in ids),
                         extra_label=sum(set(labels[i])>set(gold[i][DOM]) for i in ids),
                         replay_macro_f1=task3_metrics(acts,ref)["task3_macro_f1"],
                         false_proceed=sum(acts[i]=="Proceed" and ref[i]!="Proceed" for i in ids),
                         block_to_proceed=sum(acts[i]=="Proceed" and ref[i]=="Abstain / Block" for i in ids))
    for base in ("base","strong"):
        for a in scores:
            if a==base:
                continue
            diff=per[a]-per[base]
            q=np.quantile(weights@diff,[.025,.05,.95,.975])
            comp=dict(delta=float(diff.mean()),ci90=q[1:3].tolist(),ci95=q[[0,3]].tolist(),
                      better=int((diff>0).sum()),worse=int((diff<0).sum()))
            if s!="dev":
                comp["by_fold"]={str(f):float(np.mean([d for i,d in zip(ids,diff) if folds[i]==f]))
                                 for f in sorted(set(folds[i] for i in ids))}
            cmp[f"{a}_vs_{base}"]=comp
    return dict(run_id=RUN,split=s,n=len(ids),groups=n,scores=scores,comparisons=cmp)


def score(check_only):
    frozen = json.loads((OUT/"frozen.json").read_text())
    sealed = json.loads((OUT/"sealed.json").read_text())
    check(code()==frozen["code"] and all(digest(OUT/n)==v for n,v in sealed.items()),"Frozen state changed")
    with TemporaryDirectory() as tmp:
        stage = Path(tmp) if check_only else ROOT
        for s in ("gate","dev","train"):
            rows=json.loads((OUT/f"{s}-predictions.json").read_text())
            stats=evaluate(stage,s,rows)
            target=OUT/f"{s}-summary.json"
            if check_only:
                check(stats==json.loads(target.read_text()),"Changed metrics")
            else:
                record(target,stats)
            print(s,{a:round(v["mean"],5) for a,v in stats["scores"].items()})
        if check_only:
            for p in stage.glob("results/combined/task2a/*/*/*"):
                check(p.read_bytes()==(ROOT/p.relative_to(stage)).read_bytes(),str(p))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--cache-root",type=Path,default=ROOT)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--score",action="store_true")
    mode.add_argument("--predict",action="store_true")
    args=parser.parse_args()
    if args.predict:
        predict(args.cache_root.resolve())
    else:
        score(not args.score)

