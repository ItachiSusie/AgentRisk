"""Require corroborated social or third-party effects, not the severity vote alone."""
from pathlib import Path
from . import direct,rights
from .harm import core,ROOT
from common import DOMAINS, DRIVERS

OUT = rights.OUT
PREFIX = "upgrade-rights"
SOCIAL = DOMAINS[7]
AUTH = DRIVERS[2]


def corroborates(v):
    return (v["grounded"] and v["person"] and v["direct"] and v["consent"]=="absent"
            and (v["social"] or v["stake"] in ("identity","dignity")))


def variants(row,opinions):
    old = row[core.LEV]
    domains = set(row[core.DOM])
    social = SOCIAL in domains
    multi = len(domains)>1
    auth = AUTH in row[core.DRV]
    support = sum(corroborates(v) for v in opinions.values())
    system = sum(v["grounded"] and v["systemic"] and v["direct"] and
                 v["stake"] in ("authority","property","continuity") for v in opinions.values())
    prop = social and multi and support>=2
    flags = dict(baseline=False,candidate=prop,social=social,combined=social and multi,
        consent=social and auth,consent_only=social and auth and support>=2,
        strict=prop and auth,unanimous=social and multi and support==3,
        single=social and multi and support>=1,corroborated=social and support>=2,
        facts=support>=2,all_facts=support==3,cross=multi and support>=2,
        control=system>=2,additional=prop or system>=2,wide=system==3 and multi)
    return {k:4 if old==3 and ok else old for k,ok in flags.items()}


def prepare():
    data = rights.read()
    trials = {}
    for s in core.SPLITS:
        trial = {}
        for i,row in core.load(s).items():
            opinions = {k:d[i] for k,d in data.items() if i in d}
            for name,v in variants(row,opinions).items():
                trial.setdefault(name,{})[i] = v
        trials[s] = trial
    paths = [Path(__file__),Path(direct.__file__),core.MANIFEST,*direct.paths_for(rights)]
    core.freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
