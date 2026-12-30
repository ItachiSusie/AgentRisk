"""Compact inference rule for the two Task 3 candidates. No target annotations or IDs."""
from collections import Counter
from experiments.action_lock.core import DOM, DRV, INT, LEV, P, S, H, B, active
from common import DOMAINS, DRIVERS


def predict(row, labels, batch, single):
    """labels are five policy decisions from independent domain/driver calls at the fixed level."""
    old = row[INT]
    if old==B:
        asset = DOMAINS[3] in row[DOM] and row[LEV]>=4 and DRIVERS[0] not in row[DRV]
        return H if asset and labels.count(H)>=3 else B
    if old not in (H,S) or active.policy(row)==P:
        return old
    # An anchor-backed Opus vote, external support and a repeat are all mandatory.
    views = (batch,single)
    def kimi(v):
        return B in (v.get("kimi"),v.get("ref_kimi"))
    if not all(v.get("ref_nv")==B and (kimi(v) or v.get("sol")==B) for v in views):
        return old
    opus = all(v.get("opus")==B for v in views)
    little_opposition = all(list(v.values()).count(old)<=1 for v in views)
    no_kimi_objection = all(old not in (v.get("kimi"),v.get("ref_kimi")) for v in views)
    independent = labels.count(old)<len(labels) and all(kimi(v) and v.get("sol")==B for v in views)
    if (opus and (little_opposition or no_kimi_objection)) or independent:
        return B
    return old


def expanded(row, labels, batch, single, finance_count, duel):
    """Experimental: require two explicit financial fact decisions. No automatic release."""
    counts = Counter(batch.values())
    if (row[INT]==P and row[LEV]>=2 and finance_count>=3 and duel.count(S)==2
            and counts[S] and counts[P]<=1):
        return S
    return predict(row,labels,batch,single)
