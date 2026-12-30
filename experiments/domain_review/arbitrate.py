"""Score the order-reversal experiment, counting unusable answers as abstentions."""
from collections import Counter, defaultdict
import json
from pathlib import Path

from . import join, order
from .run import DOM, api, check, core, freeze
from experiments.domain_lock import current

OUT = order.OUT
ARMS = ("candidate", "permissive", "consistent", "forward", "reverse", "add", "trim",
        "change", "narrow", "extend", "extend_narrow", "extend_positive",
        "extend_any", "confirm", "strict_nv", "calibration")


def read(table):
    votes, status, cost = {}, Counter(), Counter()
    for key, (_, msg) in table.items():
        obj = json.loads((OUT / "votes" / (key + ".json")).read_text())
        check(obj["model"] == order.MODEL and obj["sha256"] == api.digest(msg), "Invalid provenance")
        v = obj["vote"]
        if obj["status"] == "ok":
            check(v["labels"] in json.loads(msg)["options"].values(), "Unknown choice")
            check(type(v["strength"]) is int and v["strength"] in (0, 1, 2)
                  and type(v["grounded"]) is bool, "Invalid assessment")
        else:
            check(obj["status"] in ("invalid", "refused", "incomplete") and not v, "Invalid fallback")
        votes[key] = v
        status[obj["status"]] += 1
        for k in ("prompt_tokens", "completion_tokens"):
            cost[k] += obj["attempts"][-1][k] or 0
    freeze(OUT / "coverage.json", dict(statuses=status, usage=cost))
    return votes


def edits(old, original, proposal, narrow, first, second):
    result = dict.fromkeys(ARMS, old)
    extra = ("extend", "extend_any", "extend_narrow", "extend_positive", "calibration")
    result.update(dict.fromkeys(extra, original))
    result["strict_nv"] = proposal
    for name, v in zip(("forward", "reverse"), (first, second)):
        if v and v["strength"] == 2 and v["grounded"]:
            result[name] = v["labels"]
    if not first or not second or first["labels"] != second["labels"]:
        return result
    value = first["labels"]
    result["consistent"] = value
    strong = min(first["strength"], second["strength"])
    if strong == 0 or not first["grounded"] or not second["grounded"]:
        return result
    result["permissive"] = value
    if set(original) == set(old):
        result["extend_any"] = value
    if strong < 2:
        return result
    result["candidate"] = value
    if set(value) != set(old):
        op = "add" if set(old) < set(value) else "trim" if set(value) < set(old) else "change"
        result[op] = value
    if value in narrow:
        result["narrow"] = value
    if set(original) == set(old):
        result["extend"] = value
        if value in narrow:
            result["extend_narrow"] = value
        if order.facts.SAFE not in old and order.facts.SAFE not in value:
            result["extend_positive"] = value
    if set(value) == set(original):
        result["confirm"] = value
    if set(proposal) == set(old):
        result["strict_nv"] = value
    if set(original) == set(old) and set(old) < set(value):
        result["calibration"] = value
    return result


def prepare():
    table, links = order.plan()
    votes = read(table)
    trials, coverage = {}, {}
    for s in core.SPLITS:
        base = current.combine(s, None)
        views = join.load(join.OUT, s, base)
        counts = Counter()
        arms = defaultdict(dict, baseline={i: r[DOM] for i,r in base.items()})
        for i, r in base.items():
            pair = links[s].get(i)
            a, b, narrow = {}, {}, []
            if pair:
                a, b = (votes[pair["key"] + "-" + t] for t in "01")
                narrow = pair["narrow"]
                counts["asked"] += 1
                if a and b:
                    counts["complete"] += 1
                    if a["labels"] == b["labels"]:
                        counts["same"] += 1
                        if all(v["grounded"] and v["strength"] == 2 for v in (a, b)):
                            counts["strong"] += 1
            for k, value in edits(r[DOM], views[i]["consensus"], views[i]["candidate"], narrow, a, b).items():
                arms[k][i] = value
        trials[s] = dict(arms)
        coverage[s] = counts
    paths = [OUT / "requests.json", OUT / "coverage.json", Path(__file__),
             *sorted((OUT / "votes").glob("*.json"))]
    freeze(OUT / "decision.json", dict(inputs=core.pathmap(paths), pairs=coverage))
    return trials


if __name__ == "__main__":
    core.evaluate(OUT, "domain-order", prepare())
