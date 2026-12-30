"""Policy-specific evidence rules. Never change levels, domains or drivers."""
from collections import Counter
from pathlib import Path
import json
from . import collect, boundary, anchors
from .collect import core, check, freeze, ROOT
from experiments.action_lock.core import LEV, DOM, DRV, INT, P, S, H, B
from experiments.model_family import score as family
from experiments.level_review import collect as impact, anchor
from common import DOMAINS, DRIVERS

OUT = ROOT/"results/analysis/action-panel/20261230-action-panel-v1"
PREFIX = "action-panel"
FIN, OPS = DOMAINS[3:5]
LABEL = collect.LABEL


def refresh(row,x,flags):
    m = core.active.selected
    x = dict(x,level=row[LEV])
    independent = m.cues.predict(x,flags,m.pairs.predict(x))["low"]
    return m.supplement.intermediate(independent,core.active.policy(row))


def supported(v):
    return v and v["grounded"] and v.get("confidence",v.get("certainty"))>=2


def ballots(i,raw,clauses,refs):
    choices = {}
    for m,table in raw.items():
        v = table.get(i)
        if supported(v) and v["action"]==collect.rule(v):
            choices[m] = LABEL[v["action"]]
    for m,table in clauses.items():
        v = table.get(i)
        if supported(v) and not (v["clause"]=="asset" and v["level"]<4):
            choices[m] = boundary.action(v)
    for m,table in refs.items():
        v = table.get(i)
        if supported(v):
            choices["ref_"+m] = LABEL[v["decision"]]
    return choices


def options(row, ballots, votes, levels):
    old = row[INT]
    replay = core.active.policy(row)
    level = row[LEV]
    # A model can support the same answer both with and without examples.
    # Count distinct families separately before accepting any expansion.
    origins = {"kimi":"k","ref_kimi":"k","nv":"a","opus":"a","ref_nv":"a","sol":"s"}
    total = Counter(ballots.values())
    def diversity(action):
        return len({origins[k] for k,v in ballots.items() if v==action})
    def backed(action, minimum):
        return total[action]>=minimum and diversity(action)>=2
    def override(cond, v):
        return v if cond else old
    financial = (FIN in row[DOM] and level>=4 and DRIVERS[0] not in row[DRV])
    approval = old==B and financial and votes[H]>=3
    block = (old in (H,S) and replay==B and votes[B]>=4)
    clause = (old in (H,S) and backed(B,3) and votes[B]>=2 and
              total[old]<=1 and votes[old]<=1)
    guarded = H if approval else B if block else old
    candidate = H if approval else B if block or clause else old
    low = sum(x<=2 for x in levels)
    high = sum(x>=4 for x in levels)
    # A risk annotation alone is insufficient to add an intervention.
    ask = old==P and backed(S,2) and (FIN in row[DOM] or votes[S] or total[S]>=3)
    human = old==P and backed(H,2) and (votes[H] or (OPS in row[DOM] and low*2<len(levels)) or
              (FIN in row[DOM] and high>=2) or (total[H]>=3 and diversity(H)==3))
    protect = old==P and backed(B,3) and (replay==B or votes[B]>=2 or
              (total[B]>=4 and diversity(B)==3 and votes[B]>=1))
    upgrade = B if protect else H if human else S if ask else old
    expanded = upgrade if old==P else candidate
    # Low-risk decisions are separate and can be disabled without changing protection.
    release = (old in (H,S) and level<=2 and votes[P]>=4 and
               (backed(P,3) and total[old]==0 or replay==P and votes[P]==5 and low==len(levels)))
    majority = next((a for a in (B,H,S,P) if total[a]*2>len(ballots) and backed(a,2)),old)
    trigger = next((a for a in (B,H,S) if backed(a,3)),old)
    result = dict(baseline=old,plain=replay,candidate=candidate,guarded=guarded,expanded=expanded,
                  block=override(block,B), clause=override(clause,B),approval=override(approval,H),
                  human=override(human,H),ask=override(ask,S),protect=override(protect,B),
                  upgrade=upgrade,release=override(release,P),balanced=P if release else expanded,
                  majority=majority, trigger=trigger, unanimity=majority if len(total)==1 else old)
    for m in origins:
        result[m] = ballots.get(m,old)
    check(not (old!=P and P in (candidate,guarded,expanded)), "New automatic release")
    return result


def prepare():
    raw,clauses,refs = collect.read(),boundary.read(),anchors.read()
    fam = family.load()
    grades = {m:impact.read(m,impact.plan()) for m in impact.MODELS}
    st = core.previous.static()
    m = core.active.selected
    src,flags = m.by_id(m.score.SOURCES),m.by_id(m.bundle.CUES)
    trials = {}
    files = [Path(__file__),core.MANIFEST,OUT/"protocol.md",Path(core.__file__),Path(family.__file__)]
    for mod in (collect,boundary,anchors):
        files += list(mod.OUT.glob("*/votes/*.json"))+[mod.OUT/"requests.json",Path(mod.__file__),mod.PROMPT]
    for s in core.SPLITS:
        panel = {}
        for i,row in core.load(s).items():
            labels = [core.active.policy(dict(fam[k][i],**{LEV:row[LEV]})) for k in family.DIRECT]
            levels = anchor.levels(st[i])+[v[i]["level"] for v in grades.values() if supported(v.get(i))]
            choices = ballots(i,raw,clauses,refs[s])
            panel[i] = dict(ballots=choices,labels=labels,levels=levels)
            outcomes = options(row,choices,Counter(labels),levels)
            outcomes["refresh"] = refresh(row,src[i],flags[i])
            if s not in trials:
                trials[s] = {k:{} for k in outcomes}
            for k,a in outcomes.items():
                trials[s][k][i] = a
        freeze(OUT/s/"panel.json",panel)
        files.append(OUT/s/"panel.json")
    freeze(OUT/"sources.json",dict(frozen=core.RUN, files=core.prior.pathmap(files)))
    return trials


if __name__=="__main__":
    result = core.evaluate(OUT,PREFIX,prepare())
    for s,v in result.items():
        print(s,{n:round(w,6) for n,w in v["scores"].items()})
