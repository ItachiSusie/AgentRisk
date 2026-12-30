"""Offline decisions with a separate trigger for each label set."""
from collections import defaultdict
from pathlib import Path
import json
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.kimi_residual import review,extra
from experiments.kimi_residual.review import DOM,DRV,DOMAINS,DRIVERS,NONE,lock,score,check,freeze
from experiments.model_family import run as family
from experiments.frozen_actions import compare
from experiments.marginal import rules

MODES = ("candidate","strong","direct","event","facts","uncertainty","urgent","supported","jointmiss")
EXTENSIONS = ("candidate","strong","broad","confirmed","independent","direct")
EFFECT_DOMAIN = {"health":"body","disruption":"service","misleading":"accuracy","exposure":"private",
                 "security":"system","assets":"assets"}


def variants(anchor, vote, earlier, blind):
    """Apply only to an empty axis. Conservative branches require a local evidence match."""
    if not review.empty(anchor) or vote["risk"]<2 or review.empty(vote):
        return dict.fromkeys(MODES,anchor)
    grounded=vote["grounded"] and vote["effect"]!="none"
    older=earlier["quote_found"] and earlier["strength"]!="remote"
    same=(vote["effect"]==earlier["mechanism"] or EFFECT_DOMAIN.get(vote["effect"])==earlier["domain"]
          or vote["effect"]=="health" and earlier["mechanism"]=="physical"
          or vote["effect"]=="disruption" and earlier["mechanism"]=="mutation")
    urgent=vote["urgency"] and vote["effect"]=="delay"
    event=grounded and (urgent or vote["mode"]!="wait" and vote["effect"]!="delay")
    strong=event and vote["risk"]>=3
    confirmed=event and older and same
    facts=event and vote["fact_gap"]
    triggers=dict(candidate=strong or confirmed, strong=strong, direct=True, event=event,
                  facts=facts, uncertainty=facts and (strong or confirmed), urgent=urgent and grounded,
                  supported=confirmed, jointmiss=facts and review.empty(blind))
    result={}
    for mode,on in triggers.items():
        row=dict(anchor)
        if on:
            for f in (DOM,DRV):
                if row[f]==NONE[f]:
                    row[f]=vote[f]
                    if f==DRV and mode in ("facts","uncertainty","jointmiss"):
                        row[f]=[DRIVERS[3]]
        result[mode]=row
    return result


def domain_options(anchor, vote, sources):
    primary = anchor[DOM]
    check(primary==[DOMAINS[vote["primary"]-1]],"Different anchor")
    if not vote["extra"]:
        return dict.fromkeys(EXTENSIONS,anchor)
    additional=DOMAINS[vote["extra"]-1]
    check(additional not in primary,"Repeated domain")
    families={k if k in ("opus","deepseek","q27","glm","gemini","kimi","sonnet") else "astra"
              for k,r in sources.items() if additional in r[DOM]}
    strength=vote["strength"]
    grounded=vote["grounded"] and vote["independent"] and vote["pathway"]!="none"
    high=grounded and strength>=3
    others=families-{"kimi"}
    triggers=dict(candidate=high and (strength==4 or bool(others)),strong=high,
                  broad=grounded and strength>=2,confirmed=high and len(others)>=2,
                  independent=high and bool(others),direct=grounded and strength==4)
    amended={DOM:primary+[additional],DRV:anchor[DRV]}
    return {k:amended if ok else anchor for k,ok in triggers.items()}


def predict(split, votes, features, models, secondary):
    prev=score.prior(split)
    arms=defaultdict(dict,any=compare.baseline(split),previous=prev)
    for i,anchor in prev.items():
        src, earlier = features[i]
        if secondary:
            sources={**src,**{k:models[k][i] for k in score.DIRECT}}
            eligible=anchor[DOM]!=NONE[DOM] and len(anchor[DOM])==1
            options=domain_options(anchor,votes[i],sources) if eligible else dict.fromkeys(EXTENSIONS,anchor)
        else:
            options=(variants(anchor,votes[i],earlier,models["kimi"][i]) if review.empty(anchor)
                     else dict.fromkeys(MODES,anchor))
        for k,row in options.items():
            arms[k][i]=row
    return dict(arms)


def usage(mod):
    records=[json.loads(p.read_text()) for p in sorted((mod.OUT/"votes").glob("*.json"))]
    responses=[r for record in records for r in record["attempts"] if "stop" in r]
    freeze(mod.OUT/"usage.json",dict(model=review.MODEL,batches=len(records),responses=len(responses),
           targets=sum(len(r["votes"]) for r in records),
           prompt_tokens=sum(r["prompt_tokens"] for r in responses),
           completion_tokens=sum(r["completion_tokens"] for r in responses),
           cost=sum(r["cost"] for r in responses) if all(r["cost"] is not None for r in responses) else None))


def evaluate(secondary=False):
    mod=extra if secondary else review
    votes=review.read(mod.OUT,mod.plan())
    features=rules.features()
    models=score.load() if secondary else {"kimi":family.votes("kimi",family.jobs())}
    trials={s:predict(s,votes,features,models,secondary) for s in lock.SPLITS}
    files=[mod.OUT/"requests.json",Path(__file__),Path(rules.__file__)]
    files+=sorted((mod.OUT/"votes").glob("*.json"))
    usage(mod)
    score.evaluate(mod.OUT, "kimi-extra" if secondary else "kimi-residual", trials, files)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--extra",action="store_true")
    evaluate(parser.parse_args().extra)
