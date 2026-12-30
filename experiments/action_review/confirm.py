"""Use disagreements to select a review, keeping upward and downward changes separate."""
from collections import Counter
import json
from pathlib import Path

from . import run, duel, collect, boundary
from .run import core, check, ROOT, freeze, INT, LEV, DOM, DRV, P, H, S, B, FIN, OPS, LABEL, family

OUT = ROOT/"results/analysis/action-duel/20261230-action-confirm-v1"
PREFIX = "action-confirm"
EVIDENCE = ROOT/"results/analysis/action-evidence/20261230-action-evidence-v1"


def proposals(row, item, opinions, evidence, original, financial, uncertainty):
    old = row[INT]
    b = item["ballots"]
    counts = Counter(b.values())
    fam = Counter(item["labels"])
    pair = Counter(LABEL[v["decision"]] for v in opinions.values() if run.supported(v) and v["chosen"]!="neither")
    live = old in (H,S)
    primary = original["approval"]
    backed = live and evidence["strict"]==B
    expert = live and b.get("opus")==B
    partner = live and b.get("ref_nv")==B
    priority = expert and (counts[B]>=2 or pair[B] or fam[B]>=2)
    agreement = live and pair[B]==2 and counts[B]>=2
    strong = live and counts[B]>=3 and (expert or pair[B]==2) and counts[old]<2
    resolved = live and (backed or priority and (fam[B]>=1 or pair[B] or counts[B]>=3))
    confirmed = live and (backed or agreement or strong)
    # Turn financial topic mentions into an information request only with separate support.
    ask = original["ask"]==S and old==P and row[LEV]>1
    fact = ask and (financial>=2 or FIN in row[DOM]) and (uncertainty or pair[S] or b.get("opus")==S)
    pair_ask = old==P and pair[S]==2 and counts[S]>0
    direct_ask = old==P and counts[S]>=2 and row[LEV]>1 and (pair[S] or b.get("opus")==S)
    clarify = old==P and (fact or pair_ask)
    help_ = (old==P and counts[H]>=2 and (pair[H]==2 or b.get("opus")==H and
             (fam[H]>0 or (OPS in row[DOM] and sum(x>=3 for x in item["levels"])>=2))))
    block = old==P and pair[B]==2 and counts[B]>=3 and (fam[B] or core.active.policy(row)==B)
    # Contrasts with direct voting. No downgrade to automatic execution in the main candidate.
    def intercept(should):
        return B if live and should else primary
    def rescue(hit, ask_, approve, stop):
        return (B if stop else H if approve else S if ask_ else P) if old==P else intercept(hit)
    base = intercept(resolved)
    candidate = rescue(resolved,clarify,help_,block)
    expanded = rescue(confirmed or resolved or partner and expert, direct_ask or clarify,help_,block)
    relaxed = live and original["release"]==P and pair[P]==2 and counts[old]==0
    consent = next((a for a in (B,H,S,P) if pair[a]==2),old)
    check(candidate!=P or old==P, "Unexpected new release")
    arms = dict(baseline=old, candidate=candidate, expanded=expanded, limited=base, pair=consent,
                conditional=intercept(confirmed), strict=intercept(backed),
                expert=intercept(expert), corroborated=intercept(priority), dual=intercept(agreement),
                reference=intercept(partner), double=intercept(partner and expert), strong=intercept(strong),
                single=intercept(live and counts[B]>=3), corroborate_pair=intercept(live and pair[B] and expert),
                fact=S if fact else old, pair_ask=S if pair_ask else old, direct_ask=S if direct_ask else old,
                ask=S if clarify else old, help=H if help_ else old, protect=B if block else old,
                release=P if relaxed else old, reduce=P if relaxed else candidate,
                prior=rescue(backed,clarify,False,False), no_block=rescue(False,clarify,help_,block),
                no_ask=rescue(resolved,False,help_,block))
    return arms


def prepare():
    confirmed = duel.read()
    fam = family.load()
    sources = [Path(__file__),OUT/"protocol.md",core.MANIFEST,Path(duel.__file__),duel.PROMPT,
               duel.OUT/"requests.json",run.OUT/"sources.json",*duel.OUT.glob("*/votes/*.json")]
    trials = {}
    for s in core.SPLITS:
        panel,original,evidence = run.OUT/s/"panel.json", run.OUT/s/"actions.json", EVIDENCE/s/"actions.json"
        sources.extend([panel,original,evidence])
        inputs,earlier,expert = [json.loads(p.read_text()) for p in (panel,original,evidence)]
        for i,row in core.load(s).items():
            check(row[INT]==earlier["baseline"][i]==expert["baseline"][i],"Wrong comparator")
            financial = sum(FIN in fam[m][i][DOM] for m in family.DIRECT)
            uncertainty = sum(run.DRIVERS[3] in fam[m][i][DRV] for m in family.DIRECT)
            arms = proposals(row,inputs[i],confirmed[s].get(i,{}),{k:v[i] for k,v in expert.items()},
                             {k:v[i] for k,v in earlier.items()},financial,uncertainty)
            if s not in trials:
                trials[s] = {k:{} for k in arms}
            for k,v in arms.items():
                trials[s][k][i] = v
    freeze(OUT/"sources.json",dict(frozen=core.RUN,files=core.prior.pathmap(sources)))
    return trials


if __name__=="__main__":
    summary = core.evaluate(OUT,PREFIX,prepare())
    print({s:v["scores"]["candidate"] for s,v in summary.items()})
