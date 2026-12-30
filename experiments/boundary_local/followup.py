"""Independent low-end consensus gates and scenario-held-out forests for the 4-to-3 move."""
from pathlib import Path
import json

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from threadpoolctl import threadpool_limits
from experiments.level_review import collect
from experiments.severity_review import blind
from . import model, run
from .run import core, old, evidence, snapshot, PREFIX

OUT = run.OUT.parent/"20261230-boundary-local-v2"
HEALTH = "Physical / Health"


def views(paths):
    jobs = collect.remote.jobs()
    tables = {}
    for mod in (collect, blind):
        doc = mod.OUT/"requests.json"
        paths.update([doc,Path(mod.__file__),mod.PROMPT])
        meta = json.loads(doc.read_text())
        core.check(meta["jobs"].keys()==jobs.keys(),"Review jobs changed")
        for name in mod.MODELS:
            data = {}
            for k,(ids,msg) in jobs.items():
                path = mod.OUT/name/"votes"/(k+".json")
                paths.add(path)
                obj = json.loads(path.read_text())
                spec = meta["jobs"][k]
                expected = mod.MODELS[name][1] if mod is collect else mod.MODELS[name]
                core.check(obj["model"]==expected and spec.get("ids",spec.get("batch"))==ids and
                           obj["sha256"]==spec["sha256"]==collect.api.digest(msg),"Changed inputs")
                ok = obj["status"]=="ok"
                core.check(set(obj["votes"])==(set(ids) if ok else set()),"Partial review")
                for i,v in obj["votes"].items():
                    mod.validate(v)
                    if v["grounded"] and v.get("certainty",v.get("confidence"))>=2:
                        data[i] = v["level"]
            tables[name] = data
    return tables


def alternatives(old_grade,row,grades,p):
    security = model.SECURITY in row["domains"]
    privacy = model.PRIVACY in row["domains"]
    health = HEALTH in row["domains"]
    impact = bool(row["impact"] and row["impact"][core.LEV]==3)
    astra = row["astra"]==3
    strong = grades.count(3)>=2
    any_prior = impact or astra
    scope = "Scope / Safeguard Failure" in row["drivers"]
    rules = dict(baseline=False,candidate=security and any_prior and strong,
                 independent=strong and any_prior,system=security and any_prior,
                 impact=impact,system_impact=security and impact,scope=security and scope and impact,
                 impact_supported=impact and strong,agreement=security and strong,
                 multiple=grades.count(3)>=3,unopposed=strong and max(grades)<=3,
                 uncertain=security and p<=.45,physical=security and health and any_prior,
                 forest=p<=.25,guarded=p<.50 and strong,paired=p<.50 and any_prior,
                 backed=any_prior and 3 in grades,diverse=security and (impact or astra and strong))
    return {k:3 if old_grade==4 and not privacy and change else old_grade for k,change in rules.items()}


def forest(data,fit,held,y):
    core.check(set(fit)==y.keys() and set(fit).isdisjoint(held),"Incorrect training partition")
    labels = [int(y[i]>=4) for i in fit]
    core.check(set(labels)=={0,1},"Missing training class")
    with threadpool_limits(1):
        clf = RandomForestClassifier(n_estimators=256,min_samples_leaf=4,random_state=731,n_jobs=1)
        clf.fit(np.asarray([data[i] for i in fit]),labels)
        return dict(zip(held,clf.predict_proba(np.asarray([data[i] for i in held]))[:,1]))


def prepare():
    core.verify()
    levels = {s:core.baseline(s) for s in core.SPLITS}
    rows = core.static()
    folds = json.loads(snapshot.FILE.read_text())["folds"]
    plan = list(old.partitions(folds,levels["dev"],core.lock.indexed(old.GROUPS)))
    core.check(folds.keys()==levels["train"].keys() and set(plan[0][2])==levels["gate"].keys(),
               "Changed partitions")
    extra, paths, _ = evidence.opinions()
    paths.update([Path(__file__),Path(model.__file__),Path(run.__file__),Path(old.__file__),
                  Path(evidence.__file__),core.MANIFEST,OUT/"protocol.md",old.TRAIN,old.GROUPS,
                  snapshot.FILE,snapshot.STATIC])
    direct = views(paths)
    data, grades = {}, {}
    for i,row in rows.items():
        grades[i] = [v[i] for v in direct.values() if i in v]
        data[i] = model.features(row,extra[i])+[v.get(i,3.5) for v in direct.values()]
        data[i] += [int(HEALTH in row["domains"]),int("Scope / Safeguard Failure" in row["drivers"])]
        data[i] += [(row[name] or {}).get(core.LEV,3.5) for name in ("impact","mandate")]
    trials = {s:{} for s in core.SPLITS}
    probs = {s:{} for s in core.SPLITS}
    for s,fit,held in plan:
        p = forest(data,fit,held,old.training_labels(fit))
        for i in held:
            core.check(i not in probs[s],"Repeated record")
            probs[s][i] = round(float(p[i]),8)
            choices = alternatives(levels[s][i],rows[i],grades[i],p[i])
            for arm,value in choices.items():
                trials[s].setdefault(arm,{})[i] = value
    for s,record in trials.items():
        core.check(record["baseline"]==levels[s],"Moved baseline")
        dest = OUT/s/"probabilities.json"
        core.freeze(dest,probs[s])
        paths.add(dest)
    core.freeze(OUT/"sources.json",dict(run_id=OUT.name,frozen=core.RUN,files=core.prior.pathmap(paths),
          direct={k:len(v) for k,v in direct.items()},partitions=[dict(split=s,fit=a,held=b) for s,a,b in plan]))
    return trials


if __name__=="__main__":
    report = core.evaluate(OUT,PREFIX,prepare())
    print({s:d["scores"]["candidate"] for s,d in report.items()})
