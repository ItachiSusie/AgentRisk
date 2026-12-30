"""Offline 3/4 reassessment. Only the design audit uses labels before official scoring."""
from collections import Counter, defaultdict
from pathlib import Path
import json

from experiments.boundary_lock import core
from experiments.boundary_lock.core import ROOT, LEV, freeze, check, lock
from experiments.level_lock import snapshot
from experiments.level_review import anchor, collect
from experiments.action_review import collect as action, boundary
from experiments.severity_review import blind, match, interval
from common import DOMAINS

OUT = ROOT/"results/analysis/boundary-pairs/20261230-boundary-pairs-v1"
PREFIX = "boundary-pairs"
PANELS = {"match":match, "blind":blind, "pair":interval, "anchor":anchor,
          "impact":collect, "policy":action, "trigger":boundary}
FAMILIES = {"kimi":"kimi","opus":"claude","nv":"claude","nv56":"claude",
            "large":"glm","neon":"gemini","sol":"gpt"}
PRIVACY, SECURITY = DOMAINS[1:3]


def eligible(v):
    quality = v.get("certainty",v.get("confidence",v.get("strength")))
    if v["grounded"] and v.get("inside",True) and quality>=2:
        return v.get("level",v.get("side"))
    return None


def references(manifest, fixed, groups, folds):
    for i,refs in manifest.get("references",{}).items():
        f = folds.get(i,-1)
        bank = set(core.review.context.bank(f,folds,fixed["train"]))
        check(i not in refs and set(refs)<=bank,"Out-of-split references")
        check(all(groups[j]["scenario_group"]!=groups[i]["scenario_group"] for j in refs),
              "Shared group with target")


def read():
    panels = {}
    paths = [Path(__file__),core.MANIFEST,OUT/"protocol.md",snapshot.FILE,snapshot.STATIC]
    cohorts = core.review.cohorts()
    coverage = {}
    for kind,module in PANELS.items():
        request = module.OUT/"requests.json"
        paths.extend((request,Path(module.__file__)))
        doc = json.loads(request.read_text())
        check(doc["run_id"]==module.OUT.name,"Wrong version")
        references(doc,*cohorts)
        if module is interval:
            masks = {s:set(ids) for s,ids in doc["masks"].items()}
        for name,model in doc["models"].items():
            jobs = doc["jobs"][name] if module is interval else doc["jobs"]
            channel = kind+"_"+name
            data,seen = {},set()
            for key,job in jobs.items():
                path = module.OUT/name/"votes"/(key+".json")
                record = json.loads(path.read_text())
                paths.append(path)
                ids = job.get("batch",job.get("ids"))
                check(record["model"]==(model[-1] if isinstance(model,list) else model) and
                      record["sha256"]==job["sha256"],"Wrong vote origin")
                check(record["status"] in ("ok","invalid","refused","incomplete") and
                      record["votes"].keys()==(set(ids) if record["status"]=="ok" else set()),"Bad batch")
                check(not seen.intersection(ids) and len(ids)==len(set(ids)),"Repeated target")
                seen.update(ids)
                for i,v in record["votes"].items():
                    module.validate(v)
                    grade = eligible(v)
                    if grade is not None:
                        data[i] = grade
            panels[channel] = data
            coverage[channel] = dict(targets=len(seen),eligible=len(data))
    return panels,masks,paths,coverage


def family_votes(votes):
    by_model = defaultdict(set)
    for name,v in votes.items():
        if v in (3,4):
            by_model[FAMILIES[name.split("_")[-1]]].add(v)
    return Counter(next(iter(vals)) for vals in by_model.values() if len(vals)==1)


def evidence(panels,masks,s,i):
    return {k:d[i] for k,d in panels.items() if i in d and
            (not k.startswith("pair_") or i in masks[s])}


def variants(old,st,votes):
    priv = PRIVACY in st["domains"]
    security = SECURITY in st["domains"]
    prior = anchor.levels(st)
    astra = st["astra"]==4
    families = family_votes(votes)
    refs = ("match_kimi","match_opus","anchor_kimi","anchor_nv56")
    direct = ("blind_large","blind_neon","impact_kimi","impact_nv","trigger_sol")
    def supports(keys,grade):
        return any(votes.get(k)==grade for k in keys)
    backed = supports(refs+direct,4)
    up = priv and astra and backed
    paired = votes.get("match_opus")==3 and 3 in prior
    down = not priv and security and paired
    restore = prior==[4]*5 and families[4]>=3

    def shift(raise_grade=False,lower_grade=False):
        if old==3 and raise_grade:
            return 4
        if old==4 and lower_grade:
            return 3
        return old

    return dict(baseline=old,candidate=shift(up or restore,down),
                privacy=shift(up),security=shift(False,down),restore=shift(restore),
                simple=shift(up,down),raw=shift(priv and astra,down),
                strict=shift(up and families[4]>=2,down and families[3]>=2),
                direct=shift(priv and astra and supports(direct,4),down and supports(direct,3)),
                paired=shift(priv and astra and supports(refs,4),down),
                extra=shift(up or restore,not priv and paired),
                wider=shift(astra and backed and families[4]>=2,down),
                votes=shift(families[4]>=3 and families[3]==0,families[3]>=3 and families[4]==0),
                blind=shift(priv and votes.get("blind_large")==votes.get("blind_neon")==4,
                            not priv and votes.get("blind_large")==votes.get("blind_neon")==3),
                both=shift(up and (supports(direct,4) and supports(refs,4)),down),
                relation=shift(priv and astra and supports(refs,4),not priv and security and
                               votes.get("match_opus")==votes.get("match_kimi")==3))


def design_audit(static,panels):
    train = core.baseline("train")
    ids = sorted(i for i in train.keys()-core.baseline("gate").keys() if train[i] in (3,4))
    raw = lock.indexed(ROOT/"data/raw/train.jsonl")
    up = [i for i in ids if train[i]==3 and raw[i][LEV]==4]
    down = [i for i in ids if train[i]==4 and raw[i][LEV]==3]
    high = [i for i in up if PRIVACY in static[i]["domains"]]
    low = [i for i in down if SECURITY in static[i]["domains"] and PRIVACY not in static[i]["domains"]]
    return dict(n=len(ids),under=len(up),privacy=len(high),
                privacy_astra=sum(static[i]["astra"]==4 for i in high),
                over=len(down),security=len(low),
                security_match=sum(panels["match_opus"].get(i)==3 for i in low))


def prepare():
    core.verify()
    panels,masks,paths,coverage = read()
    static = core.static()
    trials = {}
    for s in core.SPLITS:
        trial = defaultdict(dict)
        for i,old in core.baseline(s).items():
            votes = evidence(panels,masks,s,i)
            for name,v in variants(old,static[i],votes).items():
                trial[name][i] = v
        trials[s] = dict(trial)
    freeze(OUT/"design.json",design_audit(static,panels))
    paths.extend([OUT/"design.json",ROOT/"data/raw/train.jsonl"])
    freeze(OUT/"sources.json",dict(run_id=OUT.name,frozen=core.RUN,coverage=coverage,
                                    files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    report = core.evaluate(OUT,PREFIX,prepare())
    for split,meta in report.items():
        print(split,meta["scores"]["candidate"])
