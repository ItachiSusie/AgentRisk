"""Combine high-specificity claims. Read predicted labels, never answers or case IDs in a rule."""
from collections import defaultdict,Counter
from pathlib import Path
from . import rights,interests,safeguards,shuffle,ranked,direct
from .harm import core,ROOT,check
from experiments.severity_review.release import read
from experiments.level_review import anchor
from common import DOMAINS,DRIVERS

OUT = ROOT/"results/analysis/upgrade-review/20261230-upgrade-join-v1"
PREFIX = "upgrade-join"


def rule(row,prior,static,opinion,external,repeat,main,rank):
    old = row[core.LEV]
    domains = set(row[core.DOM])
    drivers = set(row[core.DRV])
    valid = [v for v in external if v["grounded"]]
    facts = Counter(k for k in ("agency","boundary","destruction","linked") for v in valid if v[k])
    current = [v for v in opinion if v["grounded"]]
    reach = sum(v["systemic"] and v["direct"] for v in current)
    support = anchor.levels(static).count(4)
    both = all(static[k] and static[k][core.LEV]==4 for k in ("impact","mandate"))
    repeated = min((sum(v["high"] and v["first"] for v in vs) for vs in repeat),default=0)
    same = core.active.policy(row)==core.active.policy({**row,core.LEV:4})
    protected = prior==3 and same
    agency = main and facts["agency"]>=1
    social = DOMAINS[7] in domains and len(domains)>=2
    breadth = facts["boundary"]>=2 and DOMAINS[2] in domains
    loss = facts["destruction"]>=2 and bool(domains.intersection((DOMAINS[3],DOMAINS[4])))
    linked = facts["linked"]>=2 and DOMAINS[1] in domains
    action = (breadth and reach>=2 and DRIVERS[1] in drivers and support>=2)
    destruction = loss and support>=2 and DRIVERS[5] in drivers
    profile = linked and rank and DRIVERS[2] in drivers
    system = action or destruction
    independent = rank and both and repeated>=2
    primary = protected and (agency or independent or system or profile)
    flags = dict(baseline=False,candidate=primary,interests=main,agency=agency,
        combined=social,flags=social and facts["agency"]>=1,
        audited=protected and (agency or independent),social_rank=protected and (main or independent),
        familiar=protected and (main or (rank and both)),position=protected and rank and repeated>=2,
        ranked=protected and rank,strict_rank=protected and independent,
        high=protected and (main or (rank and repeated>=2)),
        consent=protected and (main or profile),two=protected and (main or profile or independent),
        support=protected and (main or profile or independent or system),
        evidence=protected and (main or profile or (rank and both) or system),
        scope=protected and (main or system),boundary=protected and action,
        asset=protected and destruction,profile=protected and profile,
        unguarded=agency or independent or system or profile,
        broad=protected and (agency or breadth or loss or linked),
        external=protected and (agency or (breadth and reach>=2) or loss or profile),
        double=protected and (main or ((loss or breadth or linked) and support>=2)),
        legacy=protected and (social or (rank and both) or (reach==3 and support>=2 and
                    DOMAINS[2] in domains and DRIVERS[1] in drivers)),
        prior=protected and (social or (rank and both)))
    trace = dict(aggravating=dict(facts),reach=reach,static_high=support,paired=bool(both),prior=prior,
        policy_same=same,first_rank=rank,repeat_min=repeated,rights=main,agency=agency,
        boundary=action,destruction=destruction,linked=profile,stable_rank=bool(independent))
    return {k:4 if old==3 and v else old for k,v in flags.items()},trace


def prepare():
    sources = [Path(__file__),core.MANIFEST,core.previous.MANIFEST,OUT/"protocol.md",Path(anchor.__file__)]
    for module in (interests,ranked):
        p = module.OUT/"sources.json"
        core.lock.verify_paths(read(p)["files"])
        sources.append(p)
    compare = shuffle.read_votes()
    audit = safeguards.read()
    first = rights.read()
    for module in (shuffle,safeguards):
        sources.extend(direct.paths_for(module))
    static = core.static()
    trials = {}
    for s in core.SPLITS:
        paths = [m.OUT/s/"levels.json" for m in (interests,ranked)]
        sources.extend(paths)
        a,b = [read(p) for p in paths]
        previous = core.previous.baseline(s)
        check(a["baseline"]==b["baseline"]==core.baseline(s),"Comparator mismatch")
        table,journal = defaultdict(dict),{}
        for i,r in core.load(s).items():
            high = b["candidate"][i]!=r[core.LEV]
            initial = a["candidate"][i]!=r[core.LEV]
            repeats = [d.get(i,[]) for d in compare.values()] if high else []
            values,evidence = rule(r,previous[i],static[i],[d[i] for d in first.values() if i in d],
                    [d[i] for d in audit.values() if i in d],repeats,initial,high)
            for k,v in values.items():
                table[k][i] = v
            if r[core.LEV]==3:
                journal[i] = evidence
        trials[s] = dict(table)
        core.freeze(OUT/s/"evidence.json",journal)
        sources.append(OUT/s/"evidence.json")
    core.freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(sources)))
    return trials


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
