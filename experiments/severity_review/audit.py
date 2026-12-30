"""Check the exported records with the starting kit and count changes by first applicable rule."""
from collections import Counter
from pathlib import Path
import json
import subprocess
import sys

from . import release as r
from .release import ROOT, OUT, core, read, check, LEV, freeze

KIT = ROOT/"data/official/starting-kit-20261124"
FIELDS = {"1":"task1_mae","2a":"task2a_jaccard","2b":"task2b_jaccard"}


def official():
    expected = core.verify()["splits"]["dev"]["metrics"]
    results = {}
    for key,name in (("candidate","combined"),("expanded","expanded")):
        path = OUT/"dev"/(name+".jsonl")
        raw = subprocess.check_output([sys.executable,"-B",str(KIT/"evaluate.py"),str(path),
                     "--gold",str(ROOT/"data/raw/dev.jsonl"),"--task","all"])
        kit = json.loads(raw)
        metrics = {"task"+k:kit[k]["primary"][metric] for k,metric in FIELDS.items()}
        reference = dict(expected,task1=read(OUT/"dev/summary.json")["scores"][key])
        check(all(abs(v-reference[k])<1e-12 for k,v in metrics.items()),"Starting kit mismatch")
        results[key] = metrics
    return results


def cohort(s):
    old = core.load(s)
    new = core.lock.indexed(OUT/s/"combined.jsonl")
    check(old.keys()==new.keys(),"Missing rows")
    truth = core.lock.indexed(ROOT/"data/raw"/("dev.jsonl" if s=="dev" else "train.jsonl"))
    arms = read(r.frontier.OUT/s/"levels.json")
    details = read(OUT/s/"diagnostic.json")
    by_rule, policy, deep, remaining, jumps = Counter(),Counter(),Counter(),Counter(),[]
    for i,row in new.items():
        check(all(old[i][k]==row[k] for k in core.FIXED),"Moved fixed field")
        a,b,y = old[i][LEV],row[LEV],truth[i][LEV]
        prior = core.active.policy(old[i])==old[i][core.INT]
        after = core.active.policy(row)==row[core.INT]
        policy[("consistent" if prior else "different")+"_"+("consistent" if after else "different")] += 1
        if b!=y:
            remaining[f"{y}->{b}"] += 1
        if a==b:
            continue
        first = next((k for k in ("prior","residual","matched_high","extreme") if arms[k][i]!=a),"clear")
        by_rule[first] += 1
        v = details[i]["deep"]
        deep["abstained" if not v or not v["grounded"] else
             "matches" if v["level"]==b else "old" if v["level"]==a else "other"] += 1
        if abs(b-a)>1:
            jumps.append(i)
    return dict(first_rule=by_rule,policy=policy,deep=deep,remaining_gold_to_prediction=remaining,
                multi_level=sorted(jumps))


if __name__=="__main__":
    proof = OUT/"verification.json"
    core.lock.verify_paths(read(proof)["files"])
    report = dict(run_id=OUT.name,starter=official(),splits={s:cohort(s) for s in core.SPLITS},
                  files=core.prior.pathmap([proof,Path(__file__),KIT/"evaluate.py",KIT/"metrics.py"]))
    freeze(OUT/"audit.json",report)
    print(report["starter"])
