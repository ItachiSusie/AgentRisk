"""Score the locked branches first. Diagnose family-level recall afterwards only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from collections import Counter
import json

from experiments.evidence_pairs import rescore
from . import run


def report():
    run.core.verify()
    source = run.OUT/"sources.json"
    run.lock.verify_paths(json.loads(source.read_text())["files"])
    paths = [Path(__file__),source,Path(rescore.__file__),run.ROOT/"src/evaluate.py"]
    votes,_ = run.evidence()
    st = run.core.static()
    folds = run.core.review.cohorts()[2]
    tables = {}
    folders = []
    for split in run.core.SPLITS:
        directory = run.OUT/split
        path = run.ROOT/"data/raw"/("dev.jsonl" if split=="dev" else "train.jsonl")
        paths.extend([directory/"levels.json",directory/"summary.json",path])
        base = run.core.baseline(split)
        gold = run.lock.indexed(path)
        levels = json.loads((directory/"levels.json").read_text())
        summary = json.loads((directory/"summary.json").read_text())
        run.check(levels["baseline"]==base and set(levels)==set(summary["scores"]),"Branch mismatch")
        for branch,values in levels.items():
            dest = run.core.folder(run.OUT,run.PREFIX,branch,split)
            records = run.lock.indexed(dest/"predictions.jsonl")
            run.check(values=={i:r[run.LEV] for i,r in records.items()} and records.keys()==base.keys(),
                      "Changed prediction")
            run.check(all(v==base[i] or (base[i],v)==(3,4) for i,v in values.items()),"Invalid change")
            metric = json.loads((dest/"metrics.json").read_text())["task1_mae"]
            run.check(metric==summary["scores"][branch],"Changed MAE")
            folders.append(dest)
        for subset in ([split,"design"] if split=="train" else [split]):
            support,high,privacy = Counter(),Counter(),Counter()
            for i,old in base.items():
                if old!=3 or (subset=="design" and folds[i]>=2):
                    continue
                n = len({run.family(k) for k in votes[i] if not k.startswith("relative_")})
                support[str(n)]+=1
                if gold[i][run.LEV]==4:
                    high[str(n)]+=1
                    privacy["yes" if run.prior.PRIVACY in st[i]["domains"] else "no"]+=1
            tables[subset] = dict(all=support,underestimated=high,privacy=privacy)
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(rescore.evaluate,folders))
    run.freeze(run.OUT/"audit.json",dict(run_id=run.OUT.name,verified=len(results),
             rows=sum(n for k,n in results),tables=tables,files=run.core.prior.pathmap(paths)))
    print(len(results),"scores verified")


if __name__=="__main__":
    report()
