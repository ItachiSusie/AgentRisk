"""Recompute the primary edits against the same targets judged individually."""
from pathlib import Path
import json
from . import join, frontier, repeat, adjudicate
from .join import ROOT, core, anchor, LEV, check, freeze, extend

OUT = repeat.OUT
PREFIX = repeat.PREFIX


def decide(row,static,history,low_view,examples,opinions,original):
    old = row[LEV]
    judge = [v["level"] for v in opinions.values()]
    low = frontier.low(row,anchor.levels(static),low_view,examples,judge,history)
    mid = frontier.middle(row,static,examples,judge)
    return extend(old,original["prior"],low["residual"],mid["matched_high"],history["extreme"])


def prepare():
    example,low,scopes = repeat.read()
    static,first_match,first_low,opinions = frontier.inputs()
    paths = [Path(__file__),OUT/"requests.json",core.MANIFEST,adjudicate.OUT/"sources.json",
             *OUT.glob("*/*/votes/*.json")]
    trials = {}
    for s in core.SPLITS:
        p,m,_,files = join.views(s)
        paths.extend(files)
        files = [frontier.OUT/s/"levels.json",adjudicate.OUT/s/"levels.json"]
        paths.extend(files)
        original,a = [json.loads(path.read_text()) for path in files]
        edits = {}
        for i,r in core.load(s).items():
            old = r[LEV]
            choices = {k:v[i] for k,v in original.items()}
            prior = dict(minimal=p["minimal"][i],gap=m["gap"][i],extreme=m["extreme"][i])
            def evaluate(ex,lo):
                return decide(r,static[i],prior,frontier.votes(lo,i),frontier.votes(ex,i),
                              frontier.votes(opinions,i),choices)
            result = evaluate(first_match,first_low)
            check(result==a["candidate"][i],"Wrong original rule")
            again = evaluate(example,low) if i in scopes[s] else old
            check(result==old or i in scopes[s],"Omitted changed prediction")
            repeated = result==again
            stable = result if repeated else old
            jump = a["full_step"][i]
            full = jump if stable!=old else old
            clear = a["clear"][i]
            extra = clear if result==old else stable
            both = clear if result==old else full
            options = dict(baseline=old,candidate=stable,initial=result,single=again,full=full,extra=extra,
                           both=both,unfiltered=jump,conservative=stable if choices["prior"]==old else old)
            if s not in trials:
                trials[s] = {k:{} for k in options}
            for k,v in options.items():
                trials[s][k][i] = v
            if result!=old:
                edits[i] = dict(old=old,first=result,retest=again,repeated=repeated,
                                previous=choices["prior"]!=old)
        freeze(OUT/s/"retest.json",edits)
        paths.append(OUT/s/"retest.json")
    freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
