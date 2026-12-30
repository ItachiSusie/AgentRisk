"""Independent impact checks and evidence-based reference matching."""
from collections import defaultdict
from pathlib import Path
import argparse
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.kimi_residual import review, checks, analog
from experiments.kimi_residual.score import usage
from experiments.kimi_boundary import run as kb
from experiments.kimi_residual.review import DRIVERS, NONE, DOM, DRV, score,lock
from experiments.frozen_actions import compare

CHECKS=("candidate","care","agreement","active","broad","strict","factual")
ANALOG=("candidate","direct","high","matched","aligned","scope","strong","both")


def impact(anchor, first, vote):
    if not review.empty(anchor) or not vote:
        return dict.fromkeys(CHECKS,anchor)
    label=checks.LABELS.get(vote["affected"])
    definite=vote["impact"] in ("minor","material")
    wait=vote["step"]=="pause"
    evidence=vote["observed"] and vote["proposed"]
    grounded=definite and label and evidence
    eligible=grounded and vote["unresolved"] and vote["alternative"] and (not wait or vote["urgent"])
    agreement=first["risk"]>=2 and label in first[DOM]
    options=dict(candidate=eligible,care=grounded and label==checks.LABELS["care"] and vote["urgent"],
                 agreement=eligible and agreement,active=eligible and not wait,
                 broad=grounded and (not wait or vote["urgent"]),
                 strict=eligible and vote["impact"]=="material",
                 factual=grounded and vote["unresolved"] and (not wait or vote["urgent"]))
    addition={DOM:[label],DRV:[DRIVERS[3]]}
    return {k:({f:addition[f] if anchor[f]==NONE[f] else anchor[f] for f in (DOM,DRV)}
               if keep else anchor) for k,keep in options.items()}


def analogy(anchor, first, vote):
    if not kb.pair(anchor[DRV]):
        return dict.fromkeys(ANALOG,anchor)
    winner=kb.A if vote["choice"]=="A" else kb.S
    consistent=vote["choice"]==vote["reference_label"]
    similar=vote["stake_match"] and vote["mandate_match"]
    strong=vote["confidence"]=="high" and consistent
    agree=first["winner"]==vote["choice"]
    alt={DOM:anchor[DOM],DRV:[winner if f in (kb.A,kb.S) else f for f in anchor[DRV]]}
    options=dict(candidate=strong and similar and agree,direct=True,high=strong,
                 matched=strong and similar,aligned=consistent and agree,
                 scope=strong and winner==kb.S, strong=strong and agree,
                 both=similar and consistent and vote["confidence"]!="low")
    return {k:alt if keep else anchor for k,keep in options.items()}


def predict(split,first,votes,neighbors):
    previous=score.prior(split)
    arms=defaultdict(dict,any=compare.baseline(split),previous=previous)
    for i,row in previous.items():
        if neighbors and kb.pair(row[DRV]):
            decision=analogy(row,first[i],votes[i])
        elif neighbors:
            decision=dict.fromkeys(ANALOG,row)
        else:
            decision=impact(row,first.get(i),votes.get(i))
        for key,answer in decision.items():
            arms[key][i]=answer
    return dict(arms)


def evaluate(neighbors):
    mod=analog if neighbors else checks
    first=kb.votes(kb.jobs()) if neighbors else review.read(review.OUT,review.plan())
    votes=review.read(mod.OUT,mod.plan())
    trials={s:predict(s,first,votes,neighbors) for s in lock.SPLITS}
    usage(mod)
    files=[Path(__file__),mod.OUT/"requests.json"]+sorted((mod.OUT/"votes").glob("*.json"))
    score.evaluate(mod.OUT,"kimi-neighbors" if neighbors else "kimi-check",trials,files)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--neighbors",action="store_true")
    evaluate(parser.parse_args().neighbors)
