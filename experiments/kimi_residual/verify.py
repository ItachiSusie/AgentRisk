"""Offline rescore, lock, and export the exploratory two-route candidate."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.kimi_residual import review,checks,analog,extra,combine,isolate,repeat
from experiments.kimi_boundary import run as kb
from experiments.kimi_residual.review import check,freeze,lock,DOM,DRV,score
from experiments.frozen_actions import export
from experiments.evidence_pairs import rescore

RUN="20261230-kimi-followup-v1"
OUT=ROOT/"results/analysis/frozen-actions"/RUN
MODULES=(review,extra,kb,checks,analog,combine,isolate)


def verify_scores():
    expected=Counter()
    for mod in MODULES:
        for s in lock.SPLITS:
            locked=lock.frozen(s)
            records=json.loads((mod.OUT/s/"predictions.json").read_text())
            prior=score.prior(s)
            check(all(all(records["previous"][i][f]==prior[i][f] for f in (DOM,DRV))
                      for i in prior),"Baseline drift")
            expected[mod.RUN]+=2*len(records)
            for name,rows in records.items():
                check(rows.keys()==locked.keys(),"Incomplete arm")
                for i,row in rows.items():
                    check(all(row[k]==x for k,x in locked[i].items()),"Changed frozen task")
                    if name!="any":
                        check(all(prior[i][f]==score.NONE[f] or row[f]!=score.NONE[f]
                                  for f in (DOM,DRV)),"Unexpected clearance")
    folders=sorted(p.parent for p in (ROOT/"results/combined").glob("task2*/kimi-*/*/metrics.json")
                   if p.parent.name in expected)
    with ThreadPoolExecutor(6) as pool:
        counts=Counter(key for key,_ in pool.map(rescore.evaluate,folders))
    check(counts==expected,"Missing result directories")
    return counts


def pack(s):
    paths=[ROOT/"results/combined"/task/("kimi-isolate-both-"+s)/isolate.RUN
           for task in ("task2a","task2b")]
    output=export.pack(s,*paths,RUN)
    rows=lock.indexed(output)
    original=json.loads((isolate.OUT/s/"predictions.json").read_text())["both"]
    check(rows.keys()==original.keys() and all(row==dict(example_id=i,**original[i])
                                              for i,row in rows.items()),"Export changed")
    return dict(n=len(rows),sha256=lock.digest(output),fixed=lock.manifest()["splits"][s]["metrics"])


def main():
    lock.verify()
    counts=verify_scores()
    rep=json.loads((repeat.OUT/"retention.json").read_text())
    all_ids={i for s in rep for i in rep[s]}
    kept={i for i in all_ids if all(rep[s][i]["retained"] for s in rep if i in rep[s])}
    usage={}
    for mod in (review,extra,kb,checks,analog,repeat):
        usage[mod.RUN]=json.loads((mod.OUT/"usage.json").read_text())
    aggregate={key:sum(u[key] for u in usage.values()) for key in
               ("responses","prompt_tokens","completion_tokens")}
    covered=set()
    for mod in (review,extra,kb,checks,analog):
        for p in (mod.OUT/"votes").glob("*.json"):
            covered.update(json.loads(p.read_text())["votes"])
    freeze(OUT/"verification.json",dict(run_id=RUN,source=isolate.RUN,branch="both",
           folders=counts,total=sum(counts.values()),locks=lock.RUN,export={s:pack(s) for s in lock.SPLITS},
           totals=aggregate,usage=usage,unique_reviewed=len(covered),
           repeated=len(all_ids),retained=len(kept),not_retained=sorted(all_ids-kept)))
    print(sum(counts.values()),"scores reproduced",len(kept),"of",len(all_ids),"changes repeated",
          aggregate, len(covered),"reviewed")


if __name__=="__main__":
    main()
