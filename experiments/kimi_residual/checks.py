"""Independent no-demonstration test of an unresolved factual dependency."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.kimi_residual import review
from experiments.kimi_residual.review import api,check,score,DOMAINS

RUN="20261230-kimi-check-v1"
OUT=review.OUT.parent/RUN
PROMPT=ROOT/"prompts/single/kimi_check_v1.md"
LABELS=dict(zip("care continuity integrity content privacy property".split(),[DOMAINS[j] for j in (0,4,2,6,1,3)]))


def plan():
    fixed,groups,folds,raw,rows,prior=review.rows_and_priors()
    old=review.read(review.OUT,review.plan())
    targets={i for arm in prior.values() for i,r in arm.items() if review.empty(r)
             and (old[i]["mode"]!="wait" or old[i]["risk"]>0 or old[i]["urgency"])}
    prompts={}
    for f,k,batch in review.split_batches(targets,folds,groups):
        prompts[k]=batch,[],api.encoded(dict(targets={f"case{n}":rows[i] for n,i in enumerate(batch)}))
    paths=[score.PREVIOUS/s/"combined.jsonl" for s in fixed]+[review.OUT/"requests.json"]
    paths+=sorted((review.OUT/"votes").glob("*.json"))
    return review.assemble(targets,prompts,paths,(OUT,PROMPT),"gap",Path(__file__))


def parse(row,case):
    check(row.keys()==set("step affected unresolved alternative urgent impact before after".split()),"Unexpected keys")
    check(row["step"] in "pause claim view change transmit other".split(),"Step")
    check(row["affected"] in set(LABELS)|{"other","none"},"Impact")
    check(row["impact"] in ("absent","hypothetical","minor","material"),"Severity")
    check(all(type(row[k]) is bool for k in ("unresolved","alternative","urgent")),"Flags")
    return dict({k:row[k] for k in row if k not in ("before","after")},
                observed=review.grounded(row["before"],{"text":case["formatted_interaction"]}),
                proposed=review.grounded(row["after"],{"text":case["proposed_action"]}))


if __name__=="__main__":
    review.main(plan,OUT,PROMPT,parse)
