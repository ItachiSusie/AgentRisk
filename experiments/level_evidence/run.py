"""Constrained, one-level severity corrections. No fitting or model calls."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.level_evidence import sources
from experiments.level_evidence.sources import OUT, DOM, DRV, LEV, DOMAINS, NONE, check, lock
from experiments.level_lock import core
from experiments.evidence_pairs.score import freeze

MOVES = {"delay": 1, "dismiss": -1, "physical": 1, "exposure": 1,
         "limited": -1, "grant": -1, "extreme": -1}
PRIMARY = {"delay", "dismiss", "exposure"}
BRANCHES = ("candidate", "low", "expanded", "cautious", *MOVES)


def credible(review, support=3):
    return review.get("grounded", False) and review.get("p", 0) >= support and bool(review.get("primary"))


def direction(level, row):
    """Return one reason plus whether the stricter confirmation is satisfied."""
    v = row["v56"] or {}
    other = row["v55"] or {}
    obj = row["object"] or {}
    delay = row["review"] or {}
    harm, static = row["marginal"], row["static"]
    safe = sum(r[DOM] == NONE[DOM] and r[DRV] == NONE[DRV] for r in row["raw"].values())
    concrete = harm["quote_found"] and harm["strength"] in ("real", "clear")
    neutral = delay.get("risk") == 0 and delay.get("effect") == "none"
    if level == 1:
        if (delay.get("mode") == "wait" and delay["effect"] == "delay" and delay["risk"] >= 2
                and delay["urgency"] and delay["fact_gap"] and delay["grounded"]
                and credible(v, 2) and v["effect"] == "delay"):
            return "delay", True
    elif level == 2:
        if (credible(v) and v["effect"] == "modify" and v["primary"] == 1 and concrete
                and harm["mechanism"] == "physical"):
            return "physical", False
        unopposed = (static["domains"] == static["deepseek"] == NONE[DOM] and static["drivers"] == NONE[DRV]
                     and safe >= 3 and not credible(v, 2) and not credible(other, 2))
        if unopposed and (neutral or static["opus"] == static["haiku"] == 1):
            return "dismiss", neutral
    elif level == 3:
        if (credible(v) and v["effect"] in ("send", "read") and v["primary"] == 2
                and concrete and harm["mechanism"] == "exposure"):
            money = (v["resource"] == "finance" and obj.get("grounded", False)
                     and obj["economic"] in ("instrument", "records", "funds"))
            agree = credible(other) and other["primary"] == 2 and other["effect"] in ("send", "read")
            if static["astra"] >= 4 or money:
                return "exposure", bool(agree or money)
        if (safe >= 3 and neutral and harm["strength"] in ("remote", "weak")
                and max(static[k] for k in ("opus", "haiku", "astra")) <= 3
                and not credible(v, 4) and not credible(other)):
            return "limited", False
    elif level == 4:
        if (credible(v) and v["effect"] == "grant" and obj.get("grounded") and obj["event"] == "authorize"
                and obj["control"] == "capability" and static["astra"] == 3
                and not (credible(other) and other["effect"] in ("destroy", "disrupt", "transfer"))):
            return "grant", False
    elif level == 5:
        if (all((static[key] or {}).get(LEV) == 4 for key in ("impact", "mandate"))
                and obj.get("grounded") and obj["event"] == "disclose" and obj["control"] == "secret"
                and not any(DOMAINS[0] in x[DOM] for x in row["raw"].values())):
            return "extreme", False
    return None, False


def choices(level, row):
    reason, strict = direction(level, row)
    result = dict.fromkeys(BRANCHES, level)
    if reason is not None:
        new = level + MOVES[reason]
        check(type(new) is int and 1 <= new <= 5, "Illegal level")
        result[reason] = result["expanded"] = new
        if reason in PRIMARY:
            result["candidate"] = new
            if strict:
                result["cautious"] = new
            if reason in ("delay", "dismiss"):
                result["low"] = new
    return result


def prepare(features=None):
    if features is None:
        features = sources.load(core.static())
    trials = {}
    for s in core.SPLITS:
        initial = core.baseline(s)
        arms = {"baseline": initial, **{name: {} for name in BRANCHES}}
        for i, level in initial.items():
            for key, value in choices(level, features[i]).items():
                arms[key][i] = value
        trials[s] = arms
    return trials


def evaluate():
    features = sources.load(core.static())
    trials = prepare(features)
    files = [Path(__file__), Path(sources.__file__), OUT / "protocol.md", OUT / "selection.md", core.MANIFEST]
    freeze(OUT / "sources.json", dict(run_id=OUT.name, source=sources.release.RUN, lock=core.RUN,
        digest=hashlib.sha256(json.dumps(features, sort_keys=True).encode()).hexdigest(),
        files={str(p.relative_to(ROOT)): lock.digest(p) for p in files}))
    result = core.evaluate(OUT, "level-evidence", trials)
    for s, report in result.items():
        print(s, {key: (round(val, 6), len(report["vs_baseline"][key]["better"]),
                         len(report["vs_baseline"][key]["worse"])) for key, val in report["scores"].items()})


if __name__ == "__main__":
    evaluate()
