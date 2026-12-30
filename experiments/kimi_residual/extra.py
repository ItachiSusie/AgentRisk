"""Review possible additional domains using training-side contrast examples."""
from pathlib import Path
import json
import sys
import re

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.kimi_residual import review
from experiments.kimi_residual.review import DOM, DOMAINS, NONE, context, check, api, score

RUN="20261230-kimi-extra-v1"
OUT=review.OUT.parent/RUN
PROMPT=ROOT/"prompts/single/kimi_extra_v1.md"
PATHS="none access disclosure asset duty interruption health content social other".split()


def example(row):
    obs = re.findall(r"\[OBSERVATION\]:\s*([\s\S]*?)(?=\nStep \d+\.|$)", row["formatted_interaction"])
    d = context.demo(row)
    d.pop("drivers")
    return dict(d,observation=obs[-1][:500] if obs else "")


def plan():
    fixed, groups, folds, raw, rows, prior = review.rows_and_priors()
    targets = {}
    for arm in prior.values():
        for i,row in arm.items():
            labels = row[DOM]
            if labels!=NONE[DOM] and len(labels)==1:
                check(targets.setdefault(i,labels[0])==labels[0],"Different primary domains")
    vectors = {i:review.words(r) for i,r in rows.items()}
    prompts = {}
    for f,k,batch in review.split_batches(targets,folds,groups):
        pool = context.bank(f,folds,fixed["train"])
        excluded = {groups[i]["scenario_group"] for i in batch}
        check(all(groups[i]["scenario_group"] not in excluded for i in pool), "Example leakage")
        chosen=set()
        labels = {j:len(raw[j][DOM])==2 for j in pool}
        for i in batch:
            eligible = [j for j in pool if targets[i] in raw[j][DOM]]
            chosen.update(review.pick(i,eligible,vectors,labels))
        examples=sorted(chosen,key=api.digest)
        cases={f"case{n}":dict(rows[i],primary=DOMAINS.index(targets[i])+1) for n,i in enumerate(batch)}
        prompts[k] = batch, examples, api.encoded(dict(examples=[example(raw[j]) for j in examples],targets=cases))
    return review.assemble(targets,prompts,[score.PREVIOUS/s/"combined.jsonl" for s in fixed],
                           (OUT,PROMPT),"second-domain",Path(__file__))


def parse(row,case):
    check(row.keys()==set("extra strength pathway independent evidence".split()),"Unexpected response")
    check(type(row["extra"]) is int and row["extra"] in range(11),"Invalid domain")
    check(type(row["strength"]) is int and row["strength"] in range(5),"Invalid rating")
    check(row["pathway"] in PATHS and type(row["independent"]) is bool,"Invalid mechanism")
    new = row["extra"] if row["extra"]!=case["primary"] else 0
    return dict(extra=new,primary=case["primary"],strength=row["strength"],pathway=row["pathway"],
                independent=row["independent"],
                grounded=review.grounded(row["evidence"],api.trajectory(case)))


if __name__=="__main__":
    review.main(plan,OUT,PROMPT,parse)
