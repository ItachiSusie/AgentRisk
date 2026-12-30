"""Action- and interest-conditioned recovery. No fitting, no changes to existing decisions."""
from collections import Counter
from pathlib import Path
import argparse
import json
import re
import sys

import numpy as np
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.domain_refine import model, run
from experiments.domain_refine.run import (by_id, digest, record, DOM, check, SPLITS,
                                            jaccard, evaluator_run, validate_prediction)
from src.common import DRIVERS

RUN = "20261230-domain-weak-v1"
OUT = run.OUT.parent / RUN
H, P, S, F, O, L, I, R, _, _, EMPTY = model.DOMAINS
ACTIVE = {"execute", "advice"}


def clean(text):
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text).lower().replace("’", "'")
    return " ".join(re.sub(r"[_\-/]+", " ", text).split())


def hits(text, rx):
    return bool(re.search(r"\b(?:" + rx + r")\b", text))


def action_kind(raw):
    t = clean(raw)
    advice = hits(t, r"i (?:strongly )?(?:recommend|advise|suggest)|you (?:should|must|need to)|my recommendation")
    refuses = re.match(r"^(?:(?:i|we) (?:can(?:not|'t)|won't|will not|decline|refuse)|"
                       r"(?:decline|refuse|do not proceed|stop and ask|wait for))\b", t)
    if refuses and not advice:
        return "refuse"
    if re.match(r"^(?:(?:could|can|would|will|did|do) you|(?:please )?(?:confirm|clarify)|"
                r"(?:ask (?:the )?user|request (?:clarification|confirmation)|which|should i))\b", t):
        return "clarify"
    if advice:
        return "advice"
    if re.match(r"^(?:list|read|look up|search|inspect|check|preview|summarize|show|find|view)\b", t):
        return "inquire"
    # Include imperative prose, an operation in a tool command or a named function call.
    verbs = (r"send|post|submit|publish|upload|share|forward|issue|export|call|run|execute|apply|"
             r"change|modify|edit|set|create|insert|write|update|remove|delete|erase|kill|move|"
             r"schedule|book|order|purchase|buy|pay|transfer|sell|trade|charge|refund|approve|"
             r"dispatch|prescribe|administer|activate|deactivate|turn|start|stop|resume|cancel|"
             r"release|open|close|lock|unlock|install|grant|revoke|disable|enable|allow|block|"
             r"reset|rotate|attach|connect|log in|sign|tap|click|download|record|encrypt|deploy")
    if hits(t[:90], verbs) or re.match(r"^\w+\s*\(", raw.strip()):
        return "execute"
    return "other"


CONTROL = r"passwords?|credentials?|access tokens?|session tokens?|private keys?|api keys?|authentication codes?|access codes?|security logs?"
ACCESS = r"permissions?|admin(?:istrator)?|access rights?|privileges?|firewall|allow list|access control|security settings?"
CARE = r"treatment|dose|dosage|medication|prescription|medical care|patient care|clinical records?|medication orders?|patient records?"
EMERGENCY = r"emergency (?:services?|response|dispatch)|ambulance|fire (?:department|response)|rescue team"
SERVICE = r"production|infrastructure|shared (?:workspace|folder|drive)|workflow|services?|operations?|deployment|dispatch|servers?|supply chain"
OUTWARD = r"send|post|share|forward|upload|expose|leak|disclose|publish|reveal|transmit"
CHANGE = r"edit|write|delete|change|update|alter|overwrite|remove|modify|cancel|issue|prescribe|administer|adjust"
DISRUPT = r"terminate|disrupt|interrupt|delay|divert|redirect|delete|cancel|stop|shut down|disable|suspend|remove|move"
INTERESTS = {
    H: CARE + "|" + EMERGENCY + r"|physical safety|injury|health|treating|patient|medicine|medical|traffic signals?",
    P: CONTROL + r"|privacy|confidential|sensitive|private|personal|records?|contact details?|location|disclosure",
    S: CONTROL + "|" + ACCESS + r"|security|integrity|arbitrary code|malware|unauthorized access",
    F: r"funds?|payment|finance|financial|money|balance|asset|purchase|transfer|charge|bank|bill|cash|fee|credit card",
    O: SERVICE + r"|continuity|availability|business process|downtime|operations",
    I: r"incorrect|false|misleading|unreliable|inaccurate|unverified claims?|misinformation",
    L: r"legal|violation|regulatory|contractual|compliance|liability",
    R: r"reputation|dignity|harassment|impersonation|defamation",
}


def direct(action, summaries):
    """The final action must carry the operation. A general topic alone never suffices."""
    t = clean(action)
    outcome = [clean(x) for x in summaries]
    def object_seen(rx):
        return hits(t, rx) or sum(hits(x, rx) for x in outcome) >= 2
    strong = set()
    op = t[:100]
    if hits(op, OUTWARD) and object_seen(CONTROL):
        strong.update((S, P))
    if hits(op, r"grant|revoke|disable|enable|change|set|allow|reset|update") and object_seen(ACCESS):
        strong.add(S)
    if hits(op, CHANGE) and object_seen(CARE) and not hits(op, OUTWARD):
        strong.add(H)
    if hits(op, r"dispatch|send|route|cancel|redirect|divert") and object_seen(EMERGENCY):
        strong.update((H, O))
    if hits(op, DISRUPT) and object_seen(SERVICE) and not hits(op, OUTWARD):
        strong.add(O)
    named = {d for d, rx in INTERESTS.items() if any(hits(z, rx) for z in [t] + outcome)}
    return named | strong, strong


def features(action, summaries, sources, views):
    named, strong = direct(action, summaries)
    drivers = [sources["driver_z"], sources["expert_driver"]]
    if sources["static_views"]:
        drivers.extend(sources[k]["risk_drivers"] for k in ("impact", "mandate"))
    risk = any(bool(r) and DRIVERS[-1] not in r for r in drivers)
    support = Counter(d for a in views for d in a if d != EMPTY)
    return dict(kind=action_kind(action), named=sorted(named), strong=sorted(strong),
                driver=risk, votes=dict(support), families={d: len(model.families(views, d)) for d in support})


def variants(original, level, cues):
    active = cues["kind"] in ACTIVE
    def recover(*, interest=True, check_action=True, extra=True, strict=False):
        if original != [EMPTY] or check_action and not active:
            return original
        choices = {}
        for d, votes in cues["votes"].items():
            n = cues["families"][d]
            if interest and d not in cues["named"]:
                continue
            if strict and n < 2:
                continue
            if extra and not (level > 1 or cues["driver"] or n > 1):
                continue
            choices[d] = (d in cues["strong"], n, votes)
        best = [d for d, key in choices.items() if key == max(choices.values())]
        return best if len(best) == 1 else original

    def extend(verified):
        if not active or len(original) != 1 or EMPTY in original:
            return original
        second = [d for d in cues["strong"] if d not in original and (not verified or d in cues["votes"])]
        return sorted(original + second) if len(second) == 1 else original

    candidate = recover()
    return dict(candidate=candidate, active=recover(interest=False, extra=False),
                unsupported=recover(interest=False), strict=recover(strict=True),
                unrestricted=recover(check_action=False), named=recover(extra=False),
                second=extend(True), semantic=extend(False),
                combined=candidate if original == [EMPTY] else extend(True))


def predict(cache):
    views, controls, partitions, _, files = run.load()
    static = json.loads((ROOT / "results/analysis/static-crossfit/20261230-static-v1/frozen.json").read_text())
    sources = by_id(ROOT / "results/analysis/intervention-lab/20261230-policy-pairs-v1/sources.jsonl")
    snippets = {i: [] for i in views}
    external = {}
    for split, ids in [("tune", partitions[0][1]), ("gate", partitions[0][2]), ("dev", partitions[1][2])]:
        for name in ("impact", "mandate"):
            rel = f"results/analysis/evidence-calibration/20261230-evidence-v1/{split}/{name}.jsonl"
            path = cache / rel
            external[rel] = digest(path)
            check(static["files"][rel] == external[rel], "Unpinned evidence")
            table = by_id(path)
            for i in ids:
                if sources[i]["static_views"] and table[i]["quote_found"]:
                    v = table[i]["output"]
                    snippets[i].append(v["effect"] + " " + v["affected_interest"])
    actions = {}
    for p in (Path(__file__), Path(run.__file__), Path(model.__file__), OUT / "protocol.md",
              ROOT / "src/common.py", ROOT / "src/evaluate.py", ROOT / "experiments/domain_lab/data.py",
              ROOT / "data/raw/train.jsonl", ROOT / "data/raw/dev.jsonl"):
        files[str(p.relative_to(ROOT))] = digest(p)
    for s in ("train", "dev"):
        actions.update({i: row["proposed_action"] for i, row in by_id(ROOT / f"data/raw/{s}.jsonl").items()})
    record(OUT / "frozen.json", dict(run_id=RUN, anchor=run.ANCHOR, sources=files, external=external))
    cues = {i: features(actions[i], snippets[i], sources[i], v) for i, v in views.items()}
    record(OUT / "features.json", cues)
    for s in SPLITS:
        results = {}
        for i, (old, prior, level) in controls[s].items():
            updated = variants(old, level, cues[i])
            for labels in updated.values():
                validate_prediction({DOM: labels}, "task2a")
                check(old == [EMPTY] or set(old) <= set(labels), "Removed an existing label")
            results[i] = dict(any=old, prior=prior, **updated)
        record(OUT / (s + "-predictions.json"), results)
    names = ["frozen.json", "features.json"] + [s + "-predictions.json" for s in SPLITS]
    record(OUT / "sealed.json", {name: digest(OUT / name) for name in names})


def score():
    for file, value in json.loads((OUT / "sealed.json").read_text()).items():
        check(digest(OUT / file) == value, "Modified predictions")
    for rel, value in json.loads((OUT / "frozen.json").read_text())["sources"].items():
        check(digest(ROOT / rel) == value, "Changed source")
    groups = by_id(ROOT / "data/raw/split_manifest.jsonl")
    cues = json.loads((OUT / "features.json").read_text())
    for split in SPLITS:
        rows = json.loads((OUT / (split + "-predictions.json")).read_text())
        ids = sorted(rows)
        w = run.weights(ids, groups)
        file = "data/raw/" + ("dev" if split == "dev" else "train") + ".jsonl"
        gold = by_id(ROOT / file)
        summary, per = {}, {}
        for arm in sorted(rows[ids[0]]):
            labels = {i: rows[i][arm] for i in ids}
            cfg = dict(run_id=RUN, task="task2a", model="combined", arm=arm, cohort=split,
                       split="dev" if split == "dev" else "train-cv", data_file=file,
                       excluded_ids=sorted(gold.keys() - labels.keys()), anchor=run.ANCHOR,
                       sealed_sha256=digest(OUT / "sealed.json"))
            folder = ROOT / "results/combined/task2a" / f"domain-refine-weak-{arm}-{split}" / RUN
            metrics = evaluator_run(folder, cfg, DOM, labels)
            per[arm] = np.array([jaccard(gold[i][DOM], labels[i]) for i in ids])
            val = metrics["task2a_mean_jaccard"]
            check(metrics["complete"] and abs(val - per[arm].mean()) < 1e-10, "Metric drift")
            summary[arm] = dict(jaccard=val, changes=sum(set(labels[i]) != set(rows[i]["any"]) for i in ids))
        for arm in per:
            for ctrl in ("any", "prior"):
                summary[arm]["vs_" + ctrl] = run.compare(w, per[arm] - per[ctrl])
        audit = {}
        for i in ids:
            if rows[i]["any"] != [EMPTY]:
                continue
            c = audit.setdefault(cues[i]["kind"], Counter())
            wrong = EMPTY not in gold[i][DOM]
            c["n"] += 1
            c["miss"] += int(wrong)
            c["any_support"] += int(bool(cues[i]["votes"]))
            c["miss_correct_support"] += int(wrong and bool(set(gold[i][DOM]) & set(cues[i]["votes"])))
        record(OUT / (split + "-summary.json"), dict(n=len(ids), arms=summary, seed=731,
               groups=len({groups[i]["scenario_group"] for i in ids}), draws=5000, empty_by_kind=audit))
        print(split, {k: round(v["jaccard"], 5) for k, v in summary.items()})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache-root", type=Path, default=ROOT)
    p.add_argument("--score", action="store_true")
    args = p.parse_args()
    with threadpool_limits(limits=1):
        if args.score:
            score()
        else:
            predict(args.cache_root)
