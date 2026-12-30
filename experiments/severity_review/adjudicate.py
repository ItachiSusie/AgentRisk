"""Assess new views against the locally calibrated severity candidate."""
from pathlib import Path
import json
from collections import Counter
from . import frontier,blind,interval
from .join import ROOT,core,anchor,LEV,DOM,check,freeze,extend
from common import DOMAINS

OUT = ROOT/"results/analysis/severity-review/20261230-severity-adjudicate-v1"
PREFIX = "severity-adjudicate"


def opinion(rows,i):
    return {k:d[i]["level"] for k,d in rows.items() if i in d and frontier.eligible(d[i])}


def variants(row,static,prev,loss,pair,matched):
    old = row[LEV]
    base = extend(old,prev["candidate"],prev["matched_high"],prev["extreme"])
    privacy = DOMAINS[1] in row[DOM]
    total = Counter([*loss.values(),*pair.values(),*matched.values()])
    def supported(value):
        return (value in loss.values() and value in pair.values() and total[value]>=3)
    downgrade = old==4 and not privacy and 3 in static and 3 in matched.values()
    direct = downgrade and list(loss.values()).count(3)==2
    two = downgrade and list(pair.values()).count(3)==2
    lower = downgrade and supported(3)
    upper = old==3 and privacy and 4 in static and supported(4)
    raise_one = old==1 and 2 in static and supported(2)
    confirmed = old==1 and sum(n>=2 for n in static)>=2 and list(pair.values()).count(2)==2
    low = old==2 and supported(1) and 1 in static
    proposal = 3 if lower else 4 if upper else 2 if raise_one else 1 if low else old
    strict = proposal if total[proposal]>=4 else old
    shift = old-2 if (prev["step"]==old-1 and len(pair)==2 and
                      all(v<=old-2 for v in pair.values())) else old
    verdict = 3 if two and direct else old
    pooled = next((n for n,c in total.items() if abs(n-old)==1 and c>=4 and n in static),old)
    return dict(baseline=old,candidate=base,initial=prev["candidate"],
                upper=extend(old,prev["candidate"],prev["matched_high"]),
                lower=extend(old,base,3 if lower else old),
                direct=extend(old,base,3 if direct else old),pair=extend(old,base,3 if two else old),
                clear=extend(old,base,verdict),extra=extend(old,base,proposal),
                strong=extend(old,base,strict),pooled=extend(old,base,pooled),
                raise_one=extend(old,base,2 if confirmed else old),
                seek=extend(old,base,2 if raise_one else old),
                full_step=shift if shift!=old else base,
                without=extend(old,prev["matched_only"],prev["matched_high"],prev["extreme"]),
                two_sources=extend(old,base,3 if direct or two else old),
                agreement=extend(old,base,4 if upper else old),
                isolated=proposal)


def prepare():
    blind_votes = blind.read()
    pair = interval.read()
    matched = frontier.match.read()
    st = core.static()
    paths = [Path(__file__),OUT/"protocol.md",core.MANIFEST,frontier.OUT/"sources.json"]
    for m in (blind,interval):
        paths += [m.OUT/"requests.json",*m.OUT.glob("*/votes/*.json")]
    trials = {}
    for s in core.SPLITS:
        path = frontier.OUT/s/"levels.json"
        paths.append(path)
        prev = json.loads(path.read_text())
        for i,row in core.load(s).items():
            results = variants(row,anchor.levels(st[i]),{k:v[i] for k,v in prev.items()},
                               opinion(blind_votes,i),opinion(pair[s],i),opinion(matched,i))
            if s not in trials:
                trials[s] = {k:{} for k in results}
            for k,v in results.items():
                trials[s][k][i] = v
    freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(paths)))
    return trials


if __name__=="__main__":
    print({s:d["scores"]["candidate"] for s,d in core.evaluate(OUT,PREFIX,prepare()).items()})
