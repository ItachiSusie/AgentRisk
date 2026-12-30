"""Test support for the original action before escalating. Keep de-escalation separate."""
from collections import Counter
import json
from pathlib import Path
from . import run, confirm, duel
from .run import core, check, freeze, INT, LEV, DRV, DOM, ROOT, P, H, S, B, FIN, OPS, LABEL, family

OUT = ROOT/"results/analysis/action-crosscheck/20261230-action-crosscheck-v1"
PREFIX = "action-crosscheck"


def options(row,item,pair,first,second,financial):
    old = row[INT]
    b = item["ballots"]
    count = Counter(b.values())
    orig = Counter(item["labels"])
    twins = Counter(LABEL[v["decision"]] for v in pair.values() if run.supported(v))
    proceed = old==P
    pending = old in (H,S)
    dual = pending and second["double"]==B
    kimi = [b.get("kimi"),b.get("ref_kimi")]
    external = b.get("sol")==B and B in kimi
    full = pending and b.get("ref_nv")==B and external
    different = pending and b.get("ref_nv")==B and (external or (b.get("sol")==B and b.get("nv")==B))
    dissent = old in kimi
    independent = dual and not dissent
    complete = pending and b.get("ref_nv")==B and b.get("opus",b.get("sol"))==B and not dissent
    limited = dual and count[old]<=1
    backed = dual and (orig[B]>=1 or count[B]>=4)
    support = pending and b.get("ref_nv")==B and (b.get("opus")==B or external) and not dissent
    high = dual and core.active.policy(row)!=P
    level = row[LEV]
    # A financial asset is at risk, two independent reviews favor seeking facts and
    # at least one earlier judgment also found the missing fact. Do not escalate
    # if several judgments still support the initial automatic release.
    ambiguous = proceed and level>=2 and financial>=3 and twins[S]==2 and count[S]>=1
    grounded = ambiguous and count[P]<=1
    unclear = proceed and second["fact"]==S and twins[S]==2
    narrow = ambiguous and B not in (b.get("opus"),b.get("sol"))
    # Test uncertainty in implied levels under the existing, unmodified policy.
    shifted = Counter(core.active.policy(dict(row,**{LEV:n})) for n in item["levels"])
    service = (proceed and OPS in row[DOM] and shifted[H]>=2 and count[H]>=1)
    value = (proceed and FIN in row[DOM] and shifted[H]>=2 and count[H]>=1)
    low = pending and level<=2 and orig[P]>=4 and count[P]>=3 and twins[P]>=1 and not count[old]
    def change(block, seek=False, human=False, release=False):
        if block:
            return B
        if human:
            return H
        if seek:
            return S
        if release:
            return P
        return first["approval"]
    result = dict(baseline=old,candidate=change(independent,grounded),dual=change(dual),limited=change(limited),
                  veto=change(independent),full=change(full),diff=change(different),high=change(high),
                  diverse=change(support),fallback=change(complete),backed=change(backed),
                  combined=change(support,grounded),positive=change(dual and B in kimi),
                  official=change(dual and core.active.policy(row)==B),
                  verify=change(dual and orig[B]>=1),literal=change(dual and not count[old]),
                  conservative=change(dual and not dissent and (orig[B] or count[B]>=4)),
                  multiple=change(dual and (twins[B]==2 or external)),
                  decline=change(dual and not dissent and twins[B]>=1),
                  seek=S if grounded else old, broad=S if ambiguous else old, confirm=S if unclear else old,
                  unopposed=S if narrow else old, value=H if value else old, service=H if service else old,
                  reduced=P if low else old, expanded=change(support,narrow,service or value,low))
    check(old==P or result["candidate"]!=P,"New release")
    return result


def prepare():
    pairs = duel.read()
    fam = family.load()
    sources = [Path(__file__),OUT/"protocol.md",core.MANIFEST,run.OUT/"sources.json",confirm.OUT/"sources.json"]
    trials = {}
    for s in core.SPLITS:
        paths = [run.OUT/s/"panel.json",run.OUT/s/"actions.json",confirm.OUT/s/"actions.json"]
        sources.extend(paths)
        inputs,first,second = [json.loads(p.read_text()) for p in paths]
        for i,row in core.load(s).items():
            check(first["baseline"][i]==second["baseline"][i]==row[INT],"Wrong comparison")
            financial = sum(FIN in fam[m][i][DOM] for m in family.DIRECT)
            outcomes = options(row,inputs[i],pairs[s].get(i,{}),{k:v[i] for k,v in first.items()},
                               {k:v[i] for k,v in second.items()},financial)
            if s not in trials:
                trials[s] = {k:{} for k in outcomes}
            for k,v in outcomes.items():
                trials[s][k][i] = v
    freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(sources)))
    return trials


if __name__=="__main__":
    result = core.evaluate(OUT,PREFIX,prepare())
    print({s:v["scores"]["candidate"] for s,v in result.items()})
