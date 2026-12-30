"""Avoid unnecessary escalation when no intervention rule or independent evidence supports it."""
import json
from pathlib import Path
from . import consensus, stable, crosscheck, run, duel
from .run import core, ROOT, LEV, INT, P, S, H, B, check, freeze

OUT = ROOT/"results/analysis/action-guard/20261230-action-guard-v1"
PREFIX = "action-guard"


def decisions(row,labels,info,prior,rerun,reviewed,choices):
    old = row[INT]
    official = core.active.policy(row)
    base = prior["corroborated"]
    intervention = old in (S,H) and base==B
    views = [info.get(k,{}) for k in ("before","after")]
    independent = [any(v.get(name)==B for name in ("kimi","sol","ref_kimi")) for v in views]
    opinions = [list(v.values()) for v in views]
    ballots = [run.LABEL[v["decision"]] for v in choices.values() if run.supported(v)]
    raw = old==P and rerun["protected"]==B and B in labels
    credible = raw and all(independent) and all(list(v.values()).count(P)<=1 for v in views)
    outside = raw and all(v.get("sol")==B and (v.get("kimi")==B or v.get("ref_kimi")==B) for v in views)
    challenge = raw and all(independent) and all(len(v)>=4 and v.count(B)>len(v)/2 for v in opinions)
    fact = reviewed["seek"]==S and old==P
    def restrict(supported, *, policy=True, protect=False, ask=False):
        if intervention and (not supported or policy and official==P):
            return old
        if protect:
            return B
        if ask:
            return S
        return base
    allowed = any(independent)
    confirmed = all(independent)
    outcomes = dict(baseline=old,prior=base,candidate=restrict(allowed),
                    policy=restrict(True),outside=restrict(allowed,policy=False),
                    both=restrict(confirmed),stable=restrict(confirmed,policy=False),
                    strict=restrict(confirmed and B in labels),consent=restrict(allowed and B in ballots),
                    positive=restrict(allowed and all(v.count(B)>v.count(old) for v in opinions)),
                    expanded=restrict(allowed,ask=fact),wide=restrict(True,policy=False,ask=fact),
                    protected=restrict(allowed,protect=credible),external=restrict(allowed,protect=outside),
                    stronger=restrict(allowed,protect=challenge),no_asset=old if old==B else restrict(allowed))
    check(old==P or P not in outcomes.values(),"Automatic release")
    return outcomes


def prepare():
    pairs = duel.read()
    paths = [Path(__file__),core.MANIFEST,OUT/"protocol.md",consensus.OUT/"sources.json"]
    trials = {}
    for s in core.SPLITS:
        files = [run.OUT/s/"panel.json",stable.OUT/s/"retest.json",consensus.OUT/s/"actions.json",
                 stable.OUT/s/"actions.json",crosscheck.OUT/s/"actions.json"]
        paths.extend(files)
        panel,info,prior,rerun,reviewed = [json.loads(p.read_text()) for p in files]
        for i,row in core.load(s).items():
            check(prior["baseline"][i]==rerun["baseline"][i]==reviewed["baseline"][i]==row[INT],"Baseline")
            choices = decisions(row,panel[i]["labels"],info.get(i,{}),
                                *[{k:v[i] for k,v in d.items()} for d in (prior,rerun,reviewed)],
                                pairs[s].get(i,{}))
            if s not in trials:
                trials[s] = {k:{} for k in choices}
            for k,v in choices.items():
                trials[s][k][i] = v
    freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    results = core.evaluate(OUT,PREFIX,prepare())
    print({s:d["scores"]["candidate"] for s,d in results.items()})
