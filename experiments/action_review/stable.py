"""Check which actions survive isolated replay, with no re-fit and no new references."""
from collections import Counter
import json
from pathlib import Path
from . import collect, boundary, anchors, run, duel, confirm, crosscheck, repeat
from .run import core, ROOT, check, freeze, P, B, H, S, INT, LEV, DOM, FIN, LABEL, family

OUT = repeat.OUT
PREFIX = repeat.PREFIX


def stable_variants(old,before,after,first,second,row,dual,agreement,clauses):
    primary = before["candidate"]
    fixed = primary if primary==after["candidate"] else old
    # Require a review to be reproducible on the same text, without companion cases.
    def block(key):
        return old in (H,S) and before[key]==after[key]==B
    def upgrade(base,cond):
        return B if cond else base
    full = block("full")
    diverse = block("diff")
    endorsed = full and (first.get("ref_kimi")==B or second.get("ref_kimi")==B)
    reliable = full and (first.get("kimi")==second.get("kimi")==B or
                         first.get("ref_kimi")==second.get("ref_kimi")==B)
    clean = full and old not in (first.get("kimi"),second.get("kimi"),
                                 first.get("ref_kimi"),second.get("ref_kimi"))
    current = full and sum(v==old for v in first.values())<=1 and sum(v==old for v in second.values())<=1
    # A minority of mistaken releases can also be missed by the primary filter.
    strong = (old==P and sum(v==B for v in first.values())>=3 and sum(v==B for v in second.values())>=3)
    counted = sum(v==B for v in dual)==2
    same = len(clauses)==2 and set(clauses) <= {"control","service","private"} and len(set(clauses))==1
    serious = strong and first.get("sol")==second.get("sol")==B and B in (first.get("kimi"),second.get("kimi"))
    results = dict(baseline=old,candidate=fixed,original=primary,single=after["candidate"],
                   full=upgrade(fixed,full),diff=upgrade(fixed,diverse),original_full=upgrade(primary,full),
                   consistent=upgrade(fixed,reliable),endorsed=upgrade(fixed,endorsed),
                   veto=upgrade(fixed,clean),current=upgrade(fixed,current),
                   clause=upgrade(fixed,full and same),supported=upgrade(fixed,full and agreement),
                   dual=upgrade(fixed,block("dual")),minor=upgrade(fixed,block("limited")),
                   unanimous=upgrade(fixed,full and counted),protected=upgrade(fixed,strong and counted),
                   severe=upgrade(fixed,serious),clear=upgrade(fixed,serious and same),
                   corroborated=upgrade(fixed,full and counted or serious and agreement))
    check(old==P or P not in results.values(),"New automatic release")
    return results


def prepare():
    data,masks = repeat.read()
    repeated = lambda mod: {key:data[n] for n,(m,key) in repeat.CLIENTS.items() if m==mod}
    orig = boundary.read()
    fam = family.load()
    duels = duel.read()
    sources = [Path(__file__),OUT/"protocol.md",OUT/"requests.json",OUT/"coverage.json",core.MANIFEST,
               *OUT.glob("*/*/votes/*.json"),Path(crosscheck.__file__),Path(confirm.__file__)]
    trials = {}
    for s in core.SPLITS:
        paths = [run.OUT/s/"panel.json",crosscheck.OUT/s/"actions.json",confirm.EVIDENCE/s/"actions.json"]
        panel,earlier,evidence = [json.loads(p.read_text()) for p in paths]
        sources.extend(paths)
        ref_mask = json.loads((anchors.OUT/"requests.json").read_text())["masks"][s]
        changes = {}
        for i,row in core.load(s).items():
            item = panel[i]
            old = row[INT]
            original = {k:v[i] for k,v in earlier.items()}
            check(old==original["baseline"],"Moved comparator")
            votes = duels[s].get(i,{})
            financial = sum(FIN in fam[k][i][DOM] for k in family.DIRECT)
            unsure = sum(run.DRIVERS[3] in fam[k][i][run.DRV] for k in family.DIRECT)
            def apply(record):
                first = run.options(row,record["ballots"],Counter(item["labels"]),item["levels"])
                second = confirm.proposals(row,record,votes,{k:v[i] for k,v in evidence.items()},
                                           first,financial,unsure)
                return crosscheck.options(row,record,votes,first,second,financial)
            check(apply(item)==original,"Original action not reproducible")
            subset = i in masks[s]
            check(subset or old==original["candidate"],"Missed primary change")
            first = item["ballots"]
            second = run.ballots(i,repeated(collect),repeated(boundary),
                                 repeated(anchors) if i in ref_mask else {}) if subset else first
            after = apply(dict(item,ballots=second))
            dual = [LABEL[v["decision"]] for v in votes.values() if run.supported(v)]
            clauses = [v[i]["clause"] for v in (orig["sol"],repeated(boundary)["sol"])
                       if i in v and run.supported(v[i])] if subset else []
            # Only accept additional upgrades on records that were actually repeated.
            results = stable_variants(old,original,after,first,second,row,dual,
                                      B in item["labels"],clauses)
            if not subset:
                results = dict.fromkeys(results,old)
            else:
                changes[i] = dict(before=first,after=second,old=old,primary=original["candidate"],
                                  single=after["candidate"])
            if s not in trials:
                trials[s] = {k:{} for k in results}
            for k,v in results.items():
                trials[s][k][i] = v
        freeze(OUT/s/"retest.json",changes)
        sources.append(OUT/s/"retest.json")
    freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(sources)))
    return trials


if __name__=="__main__":
    result = core.evaluate(OUT,PREFIX,prepare())
    print({s:v["scores"]["candidate"] for s,v in result.items()})
