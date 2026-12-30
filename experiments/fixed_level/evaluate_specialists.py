"""Freeze selection, then evaluate all eight combinations and the four policy replays."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"src")]
from experiments.fixed_level import data, predict, choices, specialists, qwen, score
from experiments.fixed_level.specialists import OUT, RUN
from experiments.fixed_level.data import LEV, DOM, DRV, INT, NONE, digest, check, lock, encoded
from experiments.static_crossfit import inputs
from experiments.evidence_calibration import review
from experiments.task3_review.score import finish
from common import load_jsonl
from harness.policy import decide


def seal(write=False):
    predict.seal()
    paths = [Path(__file__).resolve(), OUT/"requests.json", OUT/"protocol.md", OUT/"selection.md",
             OUT/"tune/attempts.jsonl", data.OUT/"frozen.json", data.OUT/"inputs.json",
             *(Path(m.__file__).resolve() for m in (choices,specialists,qwen,score)),
             *qwen.DIGESTS.keys()]
    files = {str(p.relative_to(ROOT)):digest(p) for p in paths}
    lock(OUT/"frozen.json",encoded(dict(run_id=RUN,files=files,penalty=0.5)),write)


def text_predictions(split, cohort):
    ids = json.loads((data.OUT/"inputs.json").read_text())["levels"]["tune"]
    gold = data.references()
    labels = {i:{k:gold[i][k] for k in NONE} for i in ids}
    if split!="tune":
        return qwen.infer(labels,cohort.keys())
    check(cohort.keys()==labels.keys(), "Wrong tuning cohort")
    folds = json.loads((ROOT/score.evidence.FOLDS).read_text())["folds"]
    result = {}
    for f in (0,1):
        fit = {i:y for i,y in labels.items() if folds[i]!=f}
        result.update(qwen.infer(fit, labels.keys()-fit.keys()))
    return result


def matrix(x,q):
    a = (x["domains"],choices.select_domains(x,q))
    b = (x["drivers"],choices.select_drivers(x,q))
    arms = {}
    for name,(u,v,w) in predict.SWITCHES.items():
        action = choices.select_intervention(x,a[u],b[v]) if w else x["plain"]
        arms[name] = predict.answer(x["level"],a[u],b[v],action)
    for name,source in predict.REPLAY.items():
        r = arms[source]
        arms[name] = predict.answer(x["level"],r[DOM],r[DRV])
    predict.validate(x,arms)
    return arms


def no_retrieval(x, static, q):
    # Do not borrow the dynamic review mask or retrieved hypotheses in this arm.
    inputs_only = {**static,"level":x["level"], **{"expert_"+k:x["expert_"+k] for k in data.CHANNELS}}
    def revise(k):
        name = "domain" if k==DOM else "driver"
        old = static[name+"s"]
        new = x["expert_"+name]
        if not new or choices.agree(new,old):
            return old
        sources = [static[v][k] for v in ("impact","mandate") if static[v]]
        if k==DOM:
            sources.append(static["deepseek"])
        support = sum(choices.agree(v,new) for v in sources)
        if support >= 2 or (support and (choices.agree(q[k],new) or
                                            (old==NONE[k] and x["level"]>1))):
            return new
        return old
    a,b = revise(DOM),revise(DRV)
    return predict.answer(x["level"],a,b,choices.select_intervention(inputs_only,a,b))


def variants(x,static,old,text):
    q = qwen.plain(x,text)
    result = matrix(x,q)
    result["experts"] = choices.expert(x)
    result["local"] = old["candidate"]
    result["qwen"] = q
    result["qwen_support"] = qwen.assisted(x,text)
    result["without_qwen"] = matrix(x,{DOM:[],DRV:[]})["candidate"]
    result["static"] = old["static"]
    result["static_candidate"] = no_retrieval(x,static,q)
    if "strong" in old:
        result["strong"] = old["strong"]
    # Keep historical domain predictor as a second, higher-precision anchor.
    alt = {**x,"domains":x["deepseek"],"deepseek":x["domains"]}
    result["alternate_anchor"] = matrix(alt,q)["candidate"]
    check(result["base"] == old["base"] and all(r[LEV]==x["level"] for r in result.values()),"Base drift")
    return result


def predict_split(split,X,static,write):
    text = text_predictions(split,X)
    previous = data.OUT / split / "predictions.jsonl"
    rows = score.holdout.index(load_jsonl(previous))
    payload = []
    for i,x in sorted(X.items()):
        old = {k:{key:r[i][key] for key in (LEV,DOM,DRV,INT)} for k,r in rows.items()}
        current = variants(x,static[i],old,text[i])
        payload.extend(json.dumps(dict(example_id=i, arm=a,**r),sort_keys=True)+"\n"
                       for a,r in sorted(current.items()))
    folder = OUT / split
    lines = "".join(payload)
    counts = Counter(k for x in X.values() for k in data.CHANNELS if x["expert_"+k] is not None)
    manifest = dict(run_id=RUN, split=split, n=len(X), reviews=counts, frozen_sha256=digest(OUT/"frozen.json"),
                    reviews_sha256=digest(folder/"attempts.jsonl"), prior_sha256=digest(previous),
                    predictions_sha256=sha256(lines.encode()).hexdigest())
    lock(folder/"predictions.jsonl",lines,write)
    lock(folder/"inference.json",encoded(manifest),write)
    print(split,len(X),"items",len(payload),"predictions",flush=True)


def run(splits,write=False,publish=False):
    seal()
    X = specialists.load(splits)
    train,dev,_,_ = inputs.load()
    for split in splits:
        predict_split(split,X[split],dev if split=="dev" else train,write)
    if write:
        return
    with TemporaryDirectory() as tmp:
        for split in splits:
            score.stage(Path(tmp),split,OUT,RUN)
        finish(Path(tmp),publish)
    print("Wrote" if publish else "Verified",RUN,splits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split",nargs="+",choices=data.RAW,default=list(data.RAW))
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--freeze",action="store_true")
    modes.add_argument("--predict",action="store_true")
    modes.add_argument("--score",action="store_true")
    args = parser.parse_args()
    if args.freeze:
        seal(True)
    else:
        run(args.split,args.predict,args.score)
