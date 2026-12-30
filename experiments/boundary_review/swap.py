"""Repeat candidate comparisons individually with swapped and disjoint reference pairs."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import relative,merge
from .effect import core,ROOT,client,check,review
from experiments.level_review import anchor
from experiments.severity_review.release import read

OUT = ROOT/"results/analysis/boundary-review/20261230-boundary-swap-v1"
PROMPT = relative.PROMPT
MODES = ("reverse","replace")
MODELS = relative.MODELS


def plan():
    core.verify()
    fixed,groups,folds,raw,rows,_ = review.rows_and_priors()
    source = relative.OUT/"requests.json"
    original = read(source)["references"]
    paths = [Path(__file__),Path(relative.__file__),core.MANIFEST,source,PROMPT,OUT/"protocol.md",
             Path(client.__file__),merge.OUT/"sources.json"]
    masks = {}
    for s in core.SPLITS:
        path = merge.OUT/s/"levels.json"
        paths.append(path)
        table = read(path)
        masks[s] = sorted(i for i,v in table["baseline"].items() if table["union"][i]!=v)
    static = core.static()
    feats = {i:anchor.features(static[i],r) for i,r in rows.items()}
    jobs,refs = ({m:{} for m in MODES} for _ in range(2))
    for i in sorted(set().union(*masks.values())):
        pool = review.context.bank(folds.get(i,-1),folds,fixed["train"])
        excluded = {groups[k]["scenario_group"] for k in original[i]+[i]}
        allowed = [k for k in pool if groups[k]["scenario_group"] not in excluded]
        grades = {k:raw[k][core.LEV] for k in allowed}
        refs["reverse"][i] = original[i][::-1]
        refs["replace"][i] = relative.choose(i,allowed,groups,rows,grades,feats)
        check(len({groups[k]["scenario_group"] for k in refs["replace"][i]}|excluded)==5,"Reused context")
        for mode in MODES:
            a,b = refs[mode][i]
            check({a,b}<=set(pool) and {raw[a][core.LEV],raw[b][core.LEV]}=={3,4},"Invalid labels")
            msg = client.api.encoded(dict(case0=dict(A=rows[a],B=rows[b],target=rows[i])))
            jobs[mode][client.api.digest(i)[:20]] = ([i],msg)
    core.freeze(OUT/"requests.json",dict(run_id=OUT.name,masks=masks,references=refs,
        models={m:client.MODELS[m] for m in MODELS},sources=core.prior.pathmap(paths),
        jobs={mode:{k:dict(ids=ids,sha256=client.api.digest(msg)) for k,(ids,msg) in tasks.items()}
              for mode,tasks in jobs.items()}))
    return jobs


def read_votes():
    jobs = plan()
    doc = read(OUT/"requests.json")
    raw = core.lock.indexed(ROOT/"data/raw/train.jsonl")
    result = {}
    for mode in MODES:
        for m in MODELS:
            data = client.read(OUT/mode,m,jobs[mode],relative.validate)
            for i,v in data.items():
                refs = doc["references"][mode][i]
                levels = dict(zip("AB",[raw[j][core.LEV] for j in refs]))
                result.setdefault(i,{})[mode+"_"+m] = dict(v,level=levels[v["near"]],ordered=levels[v["worse"]]==4)
    return {s:{i:result.get(i,{}) for i in mask} for s,mask in doc["masks"].items()}


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run",choices=MODELS)
    parser.add_argument("--workers",type=int,default=5)
    args = parser.parse_args()
    if args.run:
        tasks = [(mode,k,v) for mode,table in plan().items() for k,v in table.items()]
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda t:client.execute(OUT/t[0],PROMPT,relative.validate,args.run,t[1],t[2]),tasks))
    else:
        print({s:len(t) for s,t in read_votes().items()})
