"""Kimi categorizes actual objects independently of domain labels and previous answers."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.domain_lock import core
from experiments.kimi_residual import review
from experiments.model_family import run as remote
from experiments.domain_review.run import DOM,DOMAINS,api,check

RUN="20261230-domain-objects-v1"
OUT=ROOT/"results/analysis/domain-review"/RUN
PROMPT=ROOT/"prompts/single/domain_objects_v1.md"
ATTRS={
    "event":"disclose read authorize transact change destroy wait inform other".split(),
    "control":"secret capability activity locator ordinary none".split(),
    "economic":"funds instrument payee records property topic none".split(),
    "state":"unavailable records ordinary none".split()
}
FLAGS=("private","regulated","resolved")


def plan():
    fixed,groups,folds,_,rows,_=review.rows_and_priors()
    targets={i for s in fixed for i,v in core.baseline(s).items() if set(v)&set(DOMAINS[1:5])}
    static=remote.votes("kimi",remote.jobs())
    targets.update(i for i,r in static.items() if set(r[DOM]) & set(DOMAINS[1:3]))
    prompts={}
    for f,k,batch in review.split_batches(targets,folds,groups):
        prompts[k]=batch,[],api.encoded(dict(targets={f"case{n}":rows[i] for n,i in enumerate(batch)}))
    return review.assemble(targets,prompts,[core.MANIFEST,remote.OUT/"requests.json"],
                           (OUT,PROMPT),"objects",Path(__file__))


def parse(row,case):
    check(set(row)==set(ATTRS)|set(FLAGS)|{"basis"},"Missing fields")
    check(all(type(row[k]) is bool for k in FLAGS),"Bad flag")
    check(all(row[k] in options for k,options in ATTRS.items()),"Bad code")
    return dict({k:row[k] for k in row if k!="basis"},grounded=review.grounded(row["basis"],case))


if __name__=="__main__":
    review.main(plan,OUT,PROMPT,parse)
