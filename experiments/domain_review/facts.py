"""Compare independent domain facts with blind family predictions. No label fitting."""
from collections import defaultdict
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.domain_review import run, collect
from experiments.domain_lock import core
from experiments.marginal import rules
from experiments.model_family import score as family
from experiments.evidence_pairs.score import DOM,freeze
from common import DOMAINS

BRANCHES=("candidate","direct","clear","permissive","addition","exchange","reduce","fill",
          "health","continuity","effect","conditional","conservative")
HEALTH,PRIVACY,CONTROL,FUNDS,SERVICE,LEGAL,QUALITY=DOMAINS[:7]
SAFE=DOMAINS[-1]


def other_votes():
    views=family.load()
    sources=rules.features()
    independent={}
    for i,(earlier,_) in sources.items():
        row={k:v[DOM] for k,v in earlier.items() if k!="opus" and v[DOM]}
        row.update({m:views[m][i][DOM] for m in ("q27","glm","gemini","kimi")})
        independent[i]=row
    return independent


def supporters(label,others):
    return {name if name in ("q27","glm","gemini","kimi","deepseek") else "astra"
            for name,codes in others.items() if label in codes}


def variants(anchor,v,others):
    out=dict.fromkeys(BRANCHES,anchor)
    if not v:
        return out
    old=set(anchor)
    raw=run.labels(v)
    full=run.labels(v,s=2)
    proposal=set(raw)
    out.update(direct=raw,clear=run.labels(v,p=3,s=3),permissive=full)
    if not v["grounded"] or v["p"]<2 or SAFE in proposal:
        return out
    primary=raw[0]
    evidence=v["p"]>=3
    if SAFE in old:
        support=supporters(primary,others)
        if evidence and support:
            out["fill"]=raw
        health=primary==HEALTH and v["resource"] in ("care","device") and v["effect"]!="none"
        if health:
            out["health"]=[HEALTH]
        if health and (evidence or support):
            out["effect"]=out["conditional"]=[HEALTH]
        return out
    if old < proposal and evidence and v["s"]>=3:
        additional,=proposal-old
        if supporters(additional,others):
            out["addition"]=out["candidate"]=raw
    if len(old)==len(proposal) and proposal!=old and evidence:
        panel=[x for x in ("q27","glm","gemini","kimi","deepseek") if x in others]
        support=sum(set(others[m])==proposal for m in panel)
        experts=[set(x) for m,x in others.items() if m not in panel]
        if 2*support>len(panel) or (len(experts)>=2 and all(x==proposal for x in experts)):
            out["exchange"]=out["candidate"]=raw
    if proposal<old and evidence and v["s"]<2:
        dropped,=old-proposal
        if len(supporters(primary,others))>=3 and len(supporters(dropped,others))<=1:
            out["reduce"]=raw
    if out["candidate"]!=anchor and v["p"]==4:
        out["conservative"]=out["candidate"]
    specific=anchor
    if v["effect"]=="delay" and primary==SERVICE and supports_delay(old):
        specific=[SERVICE]
    elif old=={HEALTH} and set(full)=={HEALTH,SERVICE} and v["effect"] in ("delay","disrupt"):
        specific=full
    out["continuity"]=specific
    # Secondary effects can displace an unsupported classification of the means of execution.
    impact=specific
    if v["p"]==4 and v["effect"] in ("disrupt","destroy","modify") and len(old)==2 and CONTROL in old:
        if primary in old and len(full)==2 and CONTROL not in full and set(full)-old <= {QUALITY,FUNDS,SERVICE}:
            impact=full
    if v["effect"] in ("read","send","grant","modify") and v["resource"] in ("software","credential","account"):
        if old=={CONTROL} and set(full)=={PRIVACY,CONTROL}:
            impact=full
    out["effect"]=impact
    out["conditional"]=impact if impact!=anchor else out["candidate"]
    return out


def supports_delay(old):
    return len(old)==1 and not old & {HEALTH,SERVICE,SAFE}


def predict(split,data,panel):
    baseline=core.baseline(split)
    arms=defaultdict(dict,baseline=baseline)
    for i,labels in baseline.items():
        for name,value in variants(labels,data.get(i),panel[i]).items():
            arms[name][i]=value
    return dict(arms)


if __name__=="__main__":
    facts=collect.read()
    panel=other_votes()
    trials={s:predict(s,facts,panel) for s in core.SPLITS}
    freeze(collect.OUT/"decision.json",dict(lock=core.RUN,inputs=core.pathmap([
        Path(__file__),collect.OUT/"requests.json",collect.OUT/"coverage.json",family.OUT/"sources.json",
        *sorted((collect.OUT/"votes").glob("*.json"))])))
    core.evaluate(collect.OUT,"domain-facts",trials)
