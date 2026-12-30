"""Conservative upgrades from families of cached minority opinions."""
from collections import defaultdict
import json
from math import comb
from pathlib import Path

from experiments.upgrade_lock import core
from experiments.upgrade_lock.core import ROOT, LEV, check, lock, freeze
from experiments.boundary_pairs import run as prior
from experiments.boundary_review import effect, relative
from experiments.level_lock import snapshot

OUT = ROOT/"results/analysis/upgrade-panel/20261230-upgrade-panel-v1"
PREFIX = "upgrade-panel"
PANELS = {**{k:prior.PANELS[k] for k in ("impact","blind","policy","trigger")},
          "effect":effect, "relative":relative}


def family(channel):
    return prior.FAMILIES[channel.split("_")[-1]]


def high(panel,v):
    if not v or not v["grounded"] or v.get("confidence",v.get("certainty",0))<2:
        return False
    if panel=="effect" and not (v["immediate"] and v["magnitude"] in ("serious","extreme")):
        return False
    return v.get("level",v.get("impact",0))>=4


def evidence():
    opinions = defaultdict(dict)
    paths = [Path(__file__),OUT/"protocol.md",core.MANIFEST,Path(prior.__file__),snapshot.FILE,
             snapshot.STATIC,core.score.GROUP_FILE,ROOT/"data/raw/train.jsonl"]
    for panel,module in PANELS.items():
        request = module.OUT/"requests.json"
        meta = json.loads(request.read_text())
        check(meta["run_id"]==module.OUT.name,"Wrong prompt run")
        paths.extend([request,Path(module.__file__)])
        if module is relative:
            prior.references(meta,*core.review.cohorts())
        for name,model in meta["models"].items():
            seen = set()
            for key,job in meta["jobs"].items():
                path = module.OUT/name/"votes"/(key+".json")
                paths.append(path)
                row = json.loads(path.read_text())
                ids = job.get("ids",job.get("batch"))
                check(not seen.intersection(ids) and len(ids)==len(set(ids)),"Duplicate sample")
                seen.update(ids)
                check(row["sha256"]==job["sha256"] and
                      row["model"]==(model[-1] if isinstance(model,list) else model),"Wrong source")
                check(row["status"] in ("ok","refused","invalid","incomplete") and
                      row["votes"].keys()==(set(ids) if row["status"]=="ok" else set()),"Partial vote")
                for i,v in row["votes"].items():
                    module.validate(v)
                    if high(panel,v):
                        opinions[i][panel+"_"+name] = v.get("confidence",v.get("certainty"))
    return opinions,paths


def probability(success,count):
    """Beta(1,1) prior. Posterior probability that the true success rate exceeds half."""
    check(0<=success<=count,"Invalid count")
    return sum(comb(count+1,k) for k in range(success+1))/2**(count+1)


def calibrate(bank,opinions,labels,groups):
    scored = defaultdict(dict)
    for i in bank:
        group = groups[i]["scenario_group"]
        for ch in opinions.get(i,{}):
            # No reference-based signal may affect estimation.
            if ch.startswith("relative_"):
                continue
            scored[ch][group] = scored[ch].get(group,True) and labels[i]>=4
    stats = {}
    for ch,by_group in scored.items():
        n,k = len(by_group),sum(by_group.values())
        stats[ch] = dict(n=n,correct=k,probability=probability(k,n))
    return stats


def design_banks(old,folds,st):
    pool = {i for i,v in old.items() if v==3 and folds[i]<2 and prior.PRIVACY in st[i]["domains"]}
    return {f:sorted(i for i in pool if folds[i]!=f) for f in (-1,0,1)}


def variants(old,previous,st,signals,calibration):
    privacy = prior.PRIVACY in st["domains"]
    rises = {k for k in signals if not k.startswith("relative_")}
    families = {family(k) for k in rises}
    direct = {family(k) for k in rises if k.startswith("effect_")}
    refs = {family(k) for k in signals if k.startswith("relative_")}
    clear = {family(k) for k in rises if signals[k]>=3}
    def trusted(threshold):
        return {family(k) for k in rises if k in calibration and
                calibration[k]["n"]>=2 and calibration[k]["probability"]>=threshold}
    strict = bool(trusted(.8))
    confirmed = len(families)>=2
    primary = strict and confirmed
    astra = st["astra"]>=4
    flags = dict(baseline=False,candidate=primary,
                 strict=strict,loose=bool(trusted(.65)) and confirmed,
                 stronger=bool(trusted(.9)) and confirmed,
                 three=primary and len(families)>=3,
                 fresh=primary and previous==3,
                 trusted_twice=len(trusted(.8))>=2,
                 direct=primary and bool(direct),two_direct=len(direct)>=2,
                 with_comparison=primary and bool(refs),
                 strong_minority=len(clear)>=2,confirmed_direct=confirmed and bool(direct),
                 astra_direct=astra and bool(direct),astra_two=astra and confirmed,
                 astra_opus=astra and "claude" in direct,astra_comparison=astra and len(refs)>=2,
                 astra_strict=astra and primary,astra_cross=astra and bool(direct) and bool(refs))
    return {name:4 if old==3 and privacy and flag else old for name,flag in flags.items()}


def prepare():
    core.verify()
    signals,paths = evidence()
    _,groups,folds = core.review.cohorts()
    st = core.static()
    train = core.baseline("train")
    banks = design_banks(train,folds,st)
    raw = lock.indexed(ROOT/"data/raw/train.jsonl")
    labels = {i:raw[i][LEV] for i in banks[-1]}
    stats = {f:calibrate(bank,signals,labels,groups) for f,bank in banks.items()}
    calibration = OUT/"calibration.json"
    freeze(calibration,dict(banks={str(f):v for f,v in banks.items()},
                            stats={str(f):v for f,v in stats.items()}))
    paths.append(calibration)
    training_groups = {f:{groups[i]["scenario_group"] for i in bank} for f,bank in banks.items()}
    trials = {}
    for s in core.SPLITS:
        old = core.baseline(s)
        previous = core.previous.baseline(s)
        table = defaultdict(dict)
        for i,v in old.items():
            f = folds.get(i,-1)
            f = f if f in (0,1) else -1
            check(groups[i]["scenario_group"] not in training_groups[f],"Scenario leakage")
            for name,level in variants(v,previous[i],st[i],signals.get(i,{}),stats[f]).items():
                table[name][i] = level
        trials[s] = dict(table)
    freeze(OUT/"sources.json",dict(run_id=OUT.name,frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    scores = core.evaluate(OUT,PREFIX,prepare())
    print({s:m["scores"]["candidate"] for s,m in scores.items()})
