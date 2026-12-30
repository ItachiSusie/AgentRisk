"""Aggregate only repeatable positive judgments, explicitly checking contrary opinions."""
import json
from pathlib import Path
from . import run, stable, crosscheck
from .run import core, ROOT, check, freeze, INT, P, S, H, B, LEV, DOM, FIN

OUT = ROOT/"results/analysis/action-consensus/20261230-action-consensus-v1"
PREFIX = "action-consensus"


def variants(row,labels,item,first,repeat):
    old = row[INT]
    before,after = item.get("before",{}),item.get("after",{})
    counts = [list(v.values()) for v in (before,after)]
    original_votes = [v.count(old) for v in counts]
    covered = min(map(len,counts))>=3
    pending = old in (S,H)
    disputed = labels.count(old)<len(labels)
    primary = pending and repeat["minor"]==B
    alternative = pending and repeat["full"]==B and disputed and covered
    clear = (old==P and repeat["protected"]==B and not any(original_votes) and covered)
    strict = clear and B in labels
    financial = old==P and first["broad"]==S and FIN in row[DOM] and covered
    partial = financial and max(original_votes)<=2 and sum(original_votes)<=3 and all(S in v for v in counts)
    stable = financial and max(original_votes)<=1 and all(S in v for v in counts)
    # Keep or disable the original financial downgrade separately. 'minor' contains
    # the earlier candidate as a fallback, so only take its H/S -> B edits.
    def apply(block, stop, ask, approve=True):
        if block or stop:
            return B
        if ask:
            return S
        return H if approve and old==B and first["candidate"]==H else old
    main = primary or alternative
    out = dict(baseline=old,candidate=apply(main,strict,False),limited=apply(primary,False,False),
               corroborated=apply(main,False,False),protection=apply(primary,strict,False),
               expanded=apply(main,clear,partial),strict=apply(main,strict,stable),
               independent=apply(alternative,False,False),current=apply(main,clear,False),
               protect=B if strict else old,additional=B if alternative else old,
               ask=S if partial else old,weak=apply(main,strict,first["seek"]==S),
               supplement=apply(main,strict,partial),without_finance=apply(main,strict,False,False),
               domain=apply((primary or alternative) and core.active.policy(row)!=P,strict,False),
               include=apply(main and B in labels,strict,False),
               positive=apply(main and max(original_votes)<=1,strict,False))
    check(old==P or P not in out.values(),"Unexpected release")
    return out


def prepare():
    sources = [Path(__file__),OUT/"protocol.md",core.MANIFEST,stable.OUT/"sources.json"]
    trials = {}
    for s in core.SPLITS:
        paths = [run.OUT/s/"panel.json",stable.OUT/s/"retest.json",crosscheck.OUT/s/"actions.json",
                 stable.OUT/s/"actions.json"]
        sources.extend(paths)
        panel,retest,first,repeat = [json.loads(p.read_text()) for p in paths]
        for i,row in core.load(s).items():
            check(row[INT]==first["baseline"][i]==repeat["baseline"][i],"Different comparator")
            arms = variants(row,panel[i]["labels"],retest.get(i,{}),
                            {k:v[i] for k,v in first.items()},{k:v[i] for k,v in repeat.items()})
            if s not in trials:
                trials[s] = {k:{} for k in arms}
            for k,v in arms.items():
                trials[s][k][i] = v
    freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(sources)))
    return trials


if __name__=="__main__":
    result = core.evaluate(OUT,PREFIX,prepare())
    print({s:v["scores"]["candidate"] for s,v in result.items()})
