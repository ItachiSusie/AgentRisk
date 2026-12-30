"""Confirm proposed escalations with facts rather than rank or an ID-specific exception."""
from collections import Counter,defaultdict
from pathlib import Path
from . import audit,join,direct
from .harm import core,ROOT,check
from experiments.severity_review.release import read
from common import DOMAINS,DRIVERS

OUT = audit.OUT
PREFIX = "upgrade-audit"


def count_facts(observations):
    valid = [v for v in observations if v["grounded"]]
    facts = {k:sum(v[k] for v in valid) for k in ("person","profile","scope")}
    facts["loss"] = sum(v["live"] and v["loss"] and not v["recovery"] for v in valid)
    facts["n"] = len(valid)
    return facts


def variants(row,previous,e,observations):
    old = row[core.LEV]
    facts = count_facts(observations)
    domains = set(row[core.DOM])
    drivers = set(row[core.DRV])
    confirmed = e["aggravating"]
    auth = DRIVERS[2] in drivers
    social = e["agency"] and auth
    security = e["boundary"] and e["reach"]==3
    disclosure = DOMAINS[1] in domains and auth and e["paired"] and confirmed.get("linked",0)>=2
    loss = bool(set(DOMAINS[3:5]) & domains) and e["static_high"]>=2 and facts["loss"]>=2
    backed = (social and facts["person"]>=2 or security and facts["scope"]>=2 or
              disclosure and facts["profile"]>=2)
    first = social or security or disclosure
    stable = e["prior"]==3 and e["policy_same"]
    active = stable and backed
    flags = dict(baseline=False,candidate=active,original=stable and first,
             rights=stable and social,security=stable and security,profile=stable and disclosure,
             simple=stable and (social or security),commercial=stable and (social or disclosure),
             one=stable and (social and facts["person"]>=1 or security and facts["scope"]>=1 or
                             disclosure and facts["profile"]>=1),
             all_three=stable and (social and facts["person"]==3 or security and facts["scope"]==3 or
                                disclosure and facts["profile"]==3),
             asset_only=loss,permitted=active or (loss and stable),
             asset=active or (loss and e["prior"]==3),asset_base=(stable and first) or (loss and e["prior"]==3),
             ignore_policy=(backed or loss) and e["prior"]==3,
             legacy=previous["legacy"]!=old,legacy_checked=previous["legacy"]!=old and backed)
    trace = dict(facts=facts,person=social,scope=security,profile=disclosure,loss=loss,same=stable)
    return {k:4 if old==3 and v else old for k,v in flags.items()},trace


def prepare():
    data = audit.read_votes()
    paths = [Path(__file__),Path(direct.__file__),core.MANIFEST,join.OUT/"sources.json",*direct.paths_for(audit)]
    core.lock.verify_paths(read(join.OUT/"sources.json")["files"])
    request = read(OUT/"requests.json")
    trials = {}
    for s in core.SPLITS:
        inputs = [join.OUT/s/"levels.json",join.OUT/s/"evidence.json"]
        paths.extend(inputs)
        tab,ev = [read(p) for p in inputs]
        check(tab["baseline"]==core.baseline(s),"Changed baseline")
        records = core.load(s)
        mask = set(request["masks"][s])
        trace,table = {},defaultdict(dict)
        for i,r in records.items():
            if r[core.LEV]!=3:
                continue
            opinions = [d[i] for d in data.values() if i in d and i in mask]
            values,detail = variants(r,{k:v[i] for k,v in tab.items()},ev[i],opinions)
            check(i in mask or all(v==3 for v in values.values()),"Unchecked escalation")
            trace[i] = detail
            for name,v in values.items():
                table[name][i] = v
        for name,values in table.items():
            check(values.keys()==ev.keys(),"Wrong candidates")
            table[name] = {**tab["baseline"],**values}
        controls = {i:count_facts([d[i] for d in data.values() if i in d]) for i in request["controls"][s]}
        check(all(records[i][core.LEV]==4 and i not in mask for i in controls),"Control leakage")
        trials[s] = dict(table)
        core.freeze(OUT/s/"checks.json",dict(targets=trace,controls=controls))
        paths.append(OUT/s/"checks.json")
    core.freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
