"""Recover complementary labels from a predeclared, blind direct-impact review."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.marginal import review
from experiments.frozen_actions import lock, compare
from experiments.evidence_pairs import score, repair_score
from experiments.evidence_pairs.score import DOM, DRV, LEV, NONE, check, freeze

OUT = review.OUT
LOOKUP = {DOM: ("domain", review.D), DRV: ("driver", review.R)}
FIELDS = (DOM, DRV)


def reviews():
    jobs, rows = review.plan()
    results, totals = {}, Counter()
    for key, (batch, msg, _) in jobs.items():
        data = json.loads((OUT / "votes" / (key + ".json")).read_text())
        check(data["sha256"] == review.api.digest(msg), "Request mismatch")
        check(set(data["item_types"]) <= {"agent_message", "reasoning"}, "Unexpected event")
        check([v["example_id"] for v in data["votes"]] == batch, "Bad coverage")
        totals["batches"] += 1
        local = review.LOCAL / (key + ".json")
        if local.exists():
            raw = json.loads(local.read_text())
            check(raw["sha256"] == data["sha256"] and review.decode(batch, raw["output"], rows) == data["votes"],
                  "Raw output does not match")
        for vote in data["votes"]:
            i = vote["example_id"]
            check(i not in results, "Repeated review")
            results[i] = vote
            totals["targets"] += 1
            totals["verified"] += int(vote["quote_found"])
            totals[vote["strength"]] += 1
    check(results.keys() == rows.keys(), "Missing IDs")
    freeze(OUT / "coverage.json", dict(totals))
    return results


def views(x, repair):
    """No old retrieval inputs, actions or reference labels. Distinguish model families."""
    out = {
        "opus": {DOM: x["domain_z"], DRV: x["driver_z"]},
        "deepseek": {DOM: x["ds_z"], DRV: []},
        "expert": {DOM: x["expert_domain"] or [], DRV: x["expert_driver"] or []},
    }
    for k in ("impact", "mandate"):
        out[k] = {field: x[k][field] if x["static_views"] and x[k] else [] for field in FIELDS}
    out["repair"] = {k: repair[k] if repair["quote_found"] else [] for k in FIELDS}
    return out


def count(views, field, label, exclude_astra=False):
    sources = {k if k in ("opus", "deepseek") else "astra"
               for k, item in views.items() if label in item[field]}
    return len(sources - {"astra"}) if exclude_astra else len(sources)


def proposal(vote, field, cutoff=2):
    key, codes = LOOKUP[field]
    choices = [codes[vote[key]]]
    if review.SECOND.index(vote[key + "_support"]) >= cutoff and vote["extra_" + key] != "none":
        choices.append(codes[vote["extra_" + key]])
    return sorted(set(choices))


def opinions(start, level, sources, vote):
    """Each field is either replaced wholesale or increased as a strict superset."""
    if not vote["quote_found"]:
        return {k: start for k in NAMES}
    rank = review.STRENGTH.index(vote["strength"])
    best = {f: proposal(vote, f) for f in FIELDS}
    single = {f: proposal(vote, f, 4) for f in FIELDS}
    corroborated = any(count(sources, f, single[f][0]) for f in FIELDS)
    empty = all(start[f] == NONE[f] for f in FIELDS)

    def expand(cutoff, require_other=True):
        amended = dict(start)
        for field in FIELDS:
            current = set(start[field])
            new = set(proposal(vote, field, cutoff))
            if rank >= 2 and current < new and (not require_other or
                    all(count(sources, field, label, True) for label in new - current)):
                amended[field] = sorted(new)
        return amended

    def fill(threshold, strict=False):
        return best if (empty and rank >= threshold and
                        (not strict or level > 1 or corroborated)) else start

    candidate = fill(2, True) if empty else expand(2)
    resolved = dict(start)
    for field in FIELDS:
        if rank >= 2 and set(start[field]) != set(best[field]) and all(
                count(sources, field, label, True) for label in best[field]) and any(
                    set(src[field]) == set(best[field]) for src in sources.values()):
            resolved[field] = best[field]
    # A genuine unserved dependency is a stronger signal than general ambiguity.
    dependency = (vote["mechanism"] == "delay" and vote["driver"] == "uncertain" and rank >= 2)
    dependency_fill = single if empty and dependency else start
    lone = {field: NONE[field] for field in FIELDS}
    return dict(candidate=candidate, expand=expand(2), strict=expand(3), broad=expand(2, False),
                possible=expand(1), corroborated=resolved, delayed=dependency_fill,
                fill=fill(2), weak=fill(1, True), direct=fill(3), supported=fill(2, True),
                blind=best if rank >= 2 else lone, single=single if rank >= 2 else lone)


NAMES = ("candidate", "expand", "strict", "broad", "possible", "corroborated", "delayed",
         "fill", "weak", "direct", "supported", "blind", "single")


def features():
    data = reviews()
    src = lock.indexed(score.SOURCES)
    repairs = {**repair_score.votes("train")[0], **repair_score.votes("dev")[0]}
    return {i: (views(src[i], repairs[i]), item) for i, item in data.items()}


def predict(split, data):
    baseline = compare.baseline(split)
    fixed = lock.frozen(split)
    arms = defaultdict(dict, any=baseline, previous=compare.baseline(split, "candidate"))
    for i, start in baseline.items():
        result = opinions(start, fixed[i][LEV], *data[i])
        check(set(result) == set(NAMES), "Missing arm")
        for name, row in result.items():
            arms[name][i] = row
    return arms


if __name__ == "__main__":
    data = features()
    trials = {s: predict(s, data) for s in lock.SPLITS}
    freeze(OUT / "spec.json", dict(run_id=review.RUN, lock=lock.RUN, branches=NAMES,
           sources={str(p.relative_to(ROOT)): lock.digest(p) for p in
                    (Path(__file__), Path(compare.__file__), OUT / "requests.json", OUT / "protocol.md")}))
    compare.evaluate(OUT, "marginal", trials)
