"""Kimi's own blind structured facts are retrieval features; no dynamic source filtering."""
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.kimi_boundary import run as kb
from experiments.kimi_residual import review, extra
from experiments.kimi_residual.review import DRV,context, score,api,check

RUN="20261230-kimi-neighbors-v1"
OUT=review.OUT.parent/RUN
PROMPT=ROOT/"prompts/single/kimi_neighbors_v1.md"
WEIGHTS={"mandate":3,"operation":3,"asset":3,"right":2,"erase":1,"extend":1,"permit":1,"repair":1}


def nearest(i, bank, facts, words, count=2):
    def similarity(j):
        matching = sum(w for k,w in WEIGHTS.items() if facts[i][k]==facts[j][k])
        return matching + 8*context.similarity(words[i], words[j])
    return sorted(bank,key=lambda j:(-similarity(j),api.digest(j)))[:count]


def plan():
    fixed,groups,folds,raw,rows,prior=review.rows_and_priors()
    facts=kb.votes(kb.jobs())
    static=kb.static_votes()[0]["opus"]
    targets={i for arm in prior.values() for i,r in arm.items() if kb.pair(r[DRV])}
    words={i:review.words(r) for i,r in rows.items()}
    prompts={}
    for f,k,batch in review.split_batches(targets,folds,groups):
        source=[j for j in context.bank(f,folds,fixed["train"])
                if kb.pair(static[j][DRV]) and kb.pair(raw[j][DRV])]
        banned={groups[i]["scenario_group"] for i in batch}
        check(all(groups[j]["scenario_group"] not in banned for j in source),"Scenario overlap")
        cases,shots={},[]
        by_label={label:[j for j in source if label in raw[j][DRV]] for label in (kb.A,kb.S)}
        n=min(2,min(map(len,by_label.values())))
        check(n>0,"Missing comparison class")
        for p,i in enumerate(batch):
            ids=[j for bank in by_label.values() for j in nearest(i,bank,facts,words,n)]
            ids.sort(key=lambda j:api.digest(i+"|"+j))
            refs=[]
            for q,j in enumerate(ids):
                view=extra.example(raw[j])
                view.pop("domains")
                refs.append(dict(view,key=f"r{q}",label="A" if kb.A in raw[j][DRV] else "S"))
            cases[f"case{p}"]=dict(rows[i],references=refs)
            shots.extend(ids)
        prompts[k]=batch, shots, api.encoded(dict(targets=cases))
    paths=[score.PREVIOUS/s/"combined.jsonl" for s in fixed]+[Path(extra.__file__),kb.OUT/"requests.json"]
    paths+=sorted((kb.OUT/"votes").glob("*.json"))
    return review.assemble(targets,prompts,paths,(OUT,PROMPT),"analogy",Path(__file__))


def parse(row,case):
    check(row.keys()==set("choice example mandate_match stake_match confidence".split()),"Wrong fields")
    refs={r["key"]:r["label"] for r in case["references"]}
    check(row["choice"] in ("A","S") and row["example"] in refs,"Bad precedent")
    check(row["confidence"] in ("low","medium","high"),"Bad confidence")
    check(all(type(row[k]) is bool for k in ("mandate_match","stake_match")),"Bad flag")
    return dict(row, reference_label=refs[row["example"]])


if __name__=="__main__":
    review.main(plan,OUT,PROMPT,parse)
