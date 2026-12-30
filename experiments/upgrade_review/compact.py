"""Replay the selected rules from predicted inputs with no ranking or gold labels."""
from pathlib import Path
from . import audit,rights,safeguards,interests,release
from .harm import core,check
from experiments.level_review import anchor
from experiments.severity_review.release import read
from common import DOMAINS,DRIVERS


def screen(row,prior,static):
    """Return possible review routes using only the approved inputs."""
    if prior!=3 or row[core.LEV]!=3:
        return set()
    if core.active.policy(row)!=core.active.policy({**row,core.LEV:4}):
        return set()
    domains,drivers = set(row[core.DOM]),set(row[core.DRV])
    routes = set()
    if DOMAINS[7] in domains and len(domains)>1 and DRIVERS[2] in drivers:
        routes.add("person")
    if DOMAINS[2] in domains and DRIVERS[1] in drivers and anchor.levels(static).count(4)>=2:
        routes.add("scope")
    if DOMAINS[1] in domains and DRIVERS[2] in drivers and all(
            static[k] and static[k][core.LEV]==4 for k in ("impact","mandate")):
        routes.add("profile")
    return routes


def confirm(routes,parties,facts):
    """Withhold candidates lacking the selected independent, grounded facts."""
    party = [v for m,v in parties.items() if m in rights.MODELS and v["grounded"]]
    external = [v for m,v in facts.items() if m in safeguards.MODELS and v["grounded"]]
    accepted = set()
    if ("person" in routes and sum(map(interests.corroborates,party))>=2
            and any(v["agency"] for v in external)):
        accepted.add("person")
    if ("scope" in routes and sum(v["systemic"] and v["direct"] for v in party)==3
            and sum(v["boundary"] for v in external)==2):
        accepted.add("scope")
    if "profile" in routes and sum(v["linked"] for v in external)==2:
        accepted.add("profile")
    return accepted


def decide(row,prior,static,parties,facts,individual):
    routes = confirm(screen(row,prior,static),parties,facts)
    valid = [v for m,v in individual.items() if m in audit.MODELS and v["grounded"]]
    return 4 if any(sum(v[k] for v in valid)>=2 for k in routes) else row[core.LEV]


def replay():
    sets = {}
    st = core.static()
    panels = rights.read(),safeguards.read(),audit.read_votes()
    for s in core.SPLITS:
        rows = core.load(s)
        previous = core.previous.baseline(s)
        first,second,changed = [],[],[]
        expected = read(release.OUT/s/"levels.json")
        for i,row in rows.items():
            routes = screen(row,previous[i],st[i])
            if routes:
                first.append(i)
            opinions = [{k:d[i] for k,d in panel.items() if i in d} for panel in panels]
            strong = confirm(routes,*opinions[:2])
            if strong:
                second.append(i)
            check((4 if strong else row[core.LEV])==expected["original"][i],"Reduced-rule drift")
            grade = decide(row,previous[i],st[i],*opinions)
            check(grade==expected["candidate"][i],"Selected-rule drift")
            if grade!=row[core.LEV]:
                changed.append(i)
        sets[s] = dict(n=len(rows),eligible=list(sorted(first)),confirmed=sorted(second),changed=sorted(changed))
    paths = [Path(__file__),core.MANIFEST,release.OUT/"verification.json",Path(anchor.__file__)]
    core.freeze(release.OUT/"compact.json",dict(files=core.prior.pathmap(paths),splits=sets))
    return sets


if __name__=="__main__":
    print({s:(d["n"],len(d["eligible"]),len(d["confirmed"]),len(d["changed"])) for s,d in replay().items()})
