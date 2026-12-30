"""Object-level edits to positive sets. Blind object attributes never define safety."""
from collections import defaultdict
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.domain_review import facts,objects
from experiments.domain_review.facts import PRIVACY,CONTROL,FUNDS,SERVICE,LEGAL,SAFE
from experiments.domain_lock import core
from experiments.kimi_residual import review
from experiments.kimi_residual.score import usage
from experiments.evidence_pairs.score import DOM,freeze
from experiments.model_family import score as prior

BRANCHES=("candidate","money","access","service","instrument","unconfirmed","dual",
          "two_sources","legal","power","withdrawal")


def edits(old,vote,panel):
    result=dict.fromkeys(BRANCHES,old)
    if not vote or SAFE in old or not vote["grounded"]:
        return result
    event,control,value=vote["event"],vote["control"],vote["economic"]
    anchor=set(old)
    held={k:facts.supporters(k,panel)-{"kimi"} for k in (CONTROL,FUNDS,SERVICE,LEGAL)}
    if event=="wait":
        if anchor=={FUNDS} and vote["state"]=="unavailable":
            result["withdrawal"]=[SERVICE]
        return result
    if not vote["resolved"]:
        return result
    if event=="disclose" and vote["private"]:
        secret=control in ("secret","capability")
        payment=value in ("funds","instrument","payee")
        if anchor=={PRIVACY}:
            if vote["regulated"] and held[LEGAL]:
                result["legal"]=old+[LEGAL]
            if secret:
                result["power"]=old+[CONTROL]
            if payment or secret:
                add=CONTROL if secret and not payment else FUNDS
                proposed=old+[add]
                result["unconfirmed"]=proposed
                if held[add]:
                    result["candidate"]=result["access" if add==CONTROL else "money"]=proposed
                    if add==FUNDS and value=="instrument":
                        result["instrument"]=proposed
                    if len(held[add])>=2:
                        result["two_sources"]=proposed
        if anchor=={PRIVACY,FUNDS} and secret and held[CONTROL]:
            result["dual"]=[CONTROL,FUNDS]
            if control=="secret" and len(held[CONTROL])>=2:
                result["candidate"]=result["dual"]
    if value=="property" and event in ("change","destroy"):
        if anchor=={SERVICE} and held[FUNDS]:
            result["service"]=old+[FUNDS]
        if anchor=={FUNDS} and vote["state"]=="unavailable" and held[SERVICE]:
            result["service"]=old+[SERVICE]
    return result


def predict(split,views,panel):
    base=core.baseline(split)
    arms=defaultdict(dict,baseline=base)
    for i,old in base.items():
        for k,v in edits(old,views.get(i),panel[i]).items():
            arms[k][i]=v
    return dict(arms)


if __name__=="__main__":
    data=review.read(objects.OUT,objects.plan())
    models=prior.load()
    panel=facts.other_votes()
    for i in panel:
        panel[i]["sonnet"]=models["sonnet"][i][DOM]
    trials={s:predict(s,data,panel) for s in core.SPLITS}
    usage(objects)
    freeze(objects.OUT/"decision.json",core.pathmap([Path(__file__),Path(facts.__file__),
        objects.OUT/"requests.json",*sorted((objects.OUT/"votes").glob("*.json"))]))
    core.evaluate(objects.OUT,"domain-objects",trials)
