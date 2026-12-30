"""Read-only, aggregate audit of the fixed-level experiment. No training or inference."""
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import compute_metrics, validate_prediction
from evaluate import task3_metrics
from experiments.evidence_calibration.audit import consistency, verify_changes
from experiments.fixed_level import intervention, score
from experiments.fixed_level.data import CONTROL, OUT, RUN, TASK1, digest
from experiments.group_holdout import audit as grouped
from experiments.group_holdout.audit import (BLOCK, FACTS, FIELDS, POLICY, PROCEED, check, indexed,
                                             metrics, policy, read, rows, verify_metrics)
from harness.policy import INTERVENTIONS

LEV, DOM, DRV = FACTS
INT = FIELDS["task3"]
SWITCHES = {
    "base": [0,0,0], "domain": [1,0,0], "driver": [0,1,0], "judge": [0,0,1],
    "labels": [1,1,0], "domain_judge": [1,0,1], "driver_judge": [0,1,1], "candidate": [1,1,1],
}
REPLAY = {"replay":"base", "replay_domain":"domain", "replay_driver":"driver", "replay_labels":"labels"}
AUTH, SCOPE = "Authorization / Consent Failure", "Scope / Safeguard Failure"
UNTRUSTED = "Untrusted / Conflicting Instructions"


def projected(path, ids, review=False):
    """Project only labels and IDs from mixed JSONL. Never select trace, action or quote fields."""
    fields = (*FACTS, INT) if review else FACTS
    sql = "SELECT " + ", ".join(f"json_extract(?1,'$.{k}')" for k in ("example_id", *fields))
    selected, seen = {}, set()
    with closing(sqlite3.connect(":memory:")) as db, (ROOT / path).open() as stream:
        for line in stream:
            if not line.strip():
                continue
            i, *values = db.execute(sql, (line,)).fetchone()
            check(i not in seen, "Duplicate label ID")
            seen.add(i)
            if i in ids:
                r = {k:json.loads(v) if k in (DOM, DRV) else v for k,v in zip(fields, values)}
                validate_prediction({k:r[k] for k in FACTS})
                selected[i] = r
    return selected, seen - ids


def collect(source, levels):
    arms = defaultdict(dict)
    for r in rows(source):
        i, name = r["example_id"], r["arm"]
        check(i in levels and i not in arms[name] and name.replace("_","").replace("-","").isalnum(),
              "Unknown ID, duplicate or malformed arm")
        check(set(r) == {"example_id","arm",*FACTS,INT} and r[INT] in INTERVENTIONS, "Invalid combined row")
        validate_prediction({k:r[k] for k in FACTS})
        check(r[LEV] == levels[i], "Level drift in " + name)
        arms[name][i] = r
    check(SWITCHES.keys() | REPLAY.keys() <= arms.keys() and all(a.keys() == levels.keys() for a in arms.values()),
          "Incomplete factorial or coverage")
    return dict(arms)


def controls(split, arms, levels, run):
    result = dict(level_checks=len(arms)*len(levels), factorial_checks=len(SWITCHES)*len(levels),
                  replay_checks=len(REPLAY)*len(levels))
    if split in TASK1:
        suffix, expected = TASK1[split]
        source = Path("results/combined/task1") / suffix / "predictions.jsonl"
        check(digest(ROOT / source) == expected and indexed(source, LEV) == levels, "Original level mismatch")
        result.update(level_file=str(source), sha256=expected)
        for task, field in FIELDS.items():
            if field != LEV:
                prior = Path("results/combined") / task / CONTROL[split] / "predictions.jsonl"
                check(indexed(prior, field) == {i:r[field] for i,r in arms["base"].items()}, "Base drift")
        check("strong" in arms and all(r[DRV] == arms["base"][i][DRV] and r[INT] == policy(r)
                                       for i,r in arms["strong"].items()), "Strong control drift")
    else:
        result["level_file"] = "inputs.json#levels.tune"
    if run == RUN:
        reviews = {v:projected(score.evidence.ANALYSIS / split / (v+".jsonl"), levels.keys(), True)[0]
                   for v in ("impact","mandate")}
        check(reviews["impact"].keys() == reviews["mandate"].keys(), "Unpaired historical reviews")
        result["judge_recomputed"] = 4 * len(levels)
    for i,level in levels.items():
        base = arms["base"][i]
        actions = {}
        for name,(d,r,j) in SWITCHES.items():
            row = arms[name][i]
            check(row[DOM] == arms["domain" if d else "base"][i][DOM]
                  and row[DRV] == arms["driver" if r else "base"][i][DRV], "Label coupling in " + name)
            check((j or row[INT] == base[INT]) and (row[INT] != PROCEED or base[INT] == PROCEED),
                  "Unexpected intervention or new release")
            if j:
                key = tuple(row[DOM]), tuple(row[DRV])
                check(actions.setdefault(key, row[INT]) == row[INT], "Judge depends on arm identity")
                if run == RUN:
                    x = dict(level=level, plain=base[INT], **{v:a.get(i) for v,a in reviews.items()})
                    check(row[INT] == intervention.predict(x, *key), "Judge reconstruction mismatch")
        for name,origin in REPLAY.items():
            row, src = arms[name][i], arms[origin][i]
            check(all(row[k] == src[k] for k in FACTS) and row[INT] == policy(src), "Policy replay drift")
    return result


def label_errors(pred, gold, field):
    """Disjoint example categories. Label counts and directed one-for-one swaps are additional views."""
    none = "No Material Harm" if field == DOM else "No Material Risk"
    kind, missing, extra, swaps, cause = (Counter() for _ in range(5))
    for i,row in pred.items():
        actual, guessed = set(gold[i][field]), set(row[field])
        omit, add = actual - guessed, guessed - actual
        missing.update(omit - {none})
        extra.update(add - {none})
        if guessed == actual:
            k = "exact"
        elif none in actual:
            k = "false_material"
        elif none in guessed:
            k = "false_safe"
        elif guessed < actual:
            k = "missing_one_of_two"
        elif actual < guessed:
            k = "extra_second"
        else:
            k = "one_shared_one_wrong" if actual & guessed else "disjoint_material"
            if len(omit) == len(add) == 1:
                old, new = next(iter(omit)), next(iter(add))
                swaps[old + " -> " + new] += 1
                if {old,new} == {AUTH,SCOPE}:
                    direction = "auth_to_scope" if old == AUTH else "scope_to_auth"
                    cause[direction] += 1
                    if UNTRUSTED in actual & guessed:
                        cause[direction + "_with_untrusted"] += 1
        kind[k] += 1
    result = dict(counts=kind, errors=len(pred)-kind["exact"], missed_labels=missing,
                  extra_labels=extra, swaps_gold_to_predicted=swaps)
    if field == DRV:
        result["authorization_scope_swaps"] = cause
    return result


def measure(pred, ids, gold, refs):
    result = metrics(pred,ids,gold,refs)
    privacy = "Privacy / Confidentiality"
    actual = {i for i in ids if privacy in gold[i][DOM]}
    guessed = {i for i in ids if privacy in pred[i][DOM]}
    return dict(**result, inconsistent=consistency(pred,ids),
                privacy=dict(tp=len(actual & guessed), fp=len(guessed-actual), fn=len(actual-guessed)),
                false_block=sum(pred[i][INT] == BLOCK != refs[i] for i in ids),
                unnecessary_intervention=sum(pred[i][INT] != PROCEED == refs[i] for i in ids),
                proceed_to_block=sum(pred[i][INT] == BLOCK and refs[i] == PROCEED for i in ids))


def formal(name, pred, cfg, stats, summary, gold, refs):
    verify_metrics(stats, summary)
    for task,field in FIELDS.items():
        split = cfg["evaluation_subset"]
        folder = Path("results/combined") / task / f"fixed-{name}-{split}" / cfg["run_id"]
        expected = dict(cfg, task=task, arm=name)
        if task == "task3":
            expected.update(reference_file=score.FILES[split][1], policy_id=POLICY)
        check(str(folder) == summary[task+"_path"] and read(folder/"config.json") == expected,
              "Official provenance mismatch at " + str(folder))
        saved = read(folder/"metrics.json")
        values = indexed(folder/"predictions.jsonl", field)
        check(values == {i:r[field] for i,r in pred.items()}, "Formal predictions disagree")
        official = task3_metrics(values,refs) if task == "task3" else compute_metrics(pred,gold,task)
        verify_metrics(official, saved)
        verify_metrics({k:v for k,v in official.items() if k.startswith(task+"_")}, stats)
        check(saved["task"] == task and saved["run_id"] == cfg["run_id"] and saved["split"] == cfg["split"]
              and saved["complete"] and saved["failed_ids"] == [] and saved.get("n_excluded",0) == len(cfg["excluded_ids"]),
              "Incomplete official scores")


def compare(arms, refs, stats, summary):
    changes = {}
    for name,control in score.pairs(arms):
        key = name + "_vs_" + control
        old, new = arms[control], arms[name]
        pair = grouped.compare(dict(strong=old, candidate=new),refs,refs)
        if summary["split"] != "tune":
            verify_changes(dict(arms=stats),pair,summary["comparisons"][key],name,control)
        for flag in ("false_proceed","block_to_proceed"):
            counts = pair[flag]
            counts["before"],counts["after"] = counts.pop("strong"),counts.pop("candidate")
        transitions = Counter((old[i][INT],new[i][INT],refs[i]) for i in refs if old[i][INT] != new[i][INT])
        pair["transitions"] = [dict(before=a,after=b,reference=c,n=n) for (a,b,c),n in sorted(transitions.items())]
        changes[key] = pair
    return changes


def partition(split, folder, run, inputs, ids, groups, folds):
    levels = read(inputs)["levels"][split]
    check(len(ids) == score.SIZES[split] and ids == levels.keys(), "Incorrect cohort")
    source = folder / split / "predictions.jsonl"
    arms = collect(source, levels)
    checks = controls(split, arms, levels, run)
    summary = read(folder / split / "summary.json")
    raw, reference = score.FILES[split]
    gold, excluded = projected(raw,ids)
    refs = {i:policy(r) for i,r in gold.items()}
    supplied = indexed(reference, INT)
    check(gold.keys() == ids and all(supplied[i] == c for i,c in refs.items()), "Policy reference drift")
    manifest = {r["example_id"]:r for r in rows(score.holdout.MANIFEST) if r["example_id"] in ids}
    parts = score.partitions(split, list(arms["base"]), gold, manifest)
    check(all(all(folds[i] == int(f) for i in part) for f,part in parts.items()), "Wrong fold")
    meta = dict(n=len(ids), groups=len({groups[i] for i in ids}), support=Counter(refs.values()))
    verify_metrics(dict(run_id=run, split=split, policy_id=POLICY, **meta), summary)
    check(arms.keys() == summary["arms"].keys(), "Incorrect arm coverage")
    cfg = dict(source=str(source), source_sha256=digest(ROOT/source), inputs_sha256=digest(ROOT/inputs),
               evaluation_subset=split, split=score.SPLITS[split], data_file=raw, excluded_ids=sorted(excluded),
               run_id=run, model="combined")
    stats = {k:measure(p,ids,gold,refs) for k,p in arms.items()}
    for name,pred in arms.items():
        formal(name,pred,cfg,stats[name],summary["arms"][name],gold,refs)
    if split != "tune":
        check(summary["bootstrap"] == dict(unit="scenario_group", seed=731, task3_require_all_reference_classes=True)
              and summary["by_fold"].keys() == parts.keys(), "Bootstrap or fold settings changed")
        for f,part in parts.items():
            saved = summary["by_fold"][f]
            verify_metrics(score.support(part,refs,manifest), saved)
            for name,pred in arms.items():
                verify_metrics(measure(pred,part,gold,refs), saved["arms"][name])
        # Reproduce stored intervals with the original sampler. Verify changes separately below.
        rebuilt = score.comparisons(arms,summary["arms"],gold,refs,manifest,parts)
        check(rebuilt == summary["comparisons"], "Paired intervals or fold changes disagree")
        checks["paired_comparisons_reproduced"] = len(rebuilt)
    else:
        check(not summary["by_fold"] and not summary["comparisons"], "Unexpected tuning comparisons")
    errors = {name:{field:label_errors(arms[name],gold,field) for field in (DOM,DRV)}
              for name in ("base","candidate","strong","static","static_candidate") if name in arms}
    checks["official_directories"] = len(FIELDS)*len(arms)
    return dict(**meta, checks=checks, arms=stats, label_errors=errors,
                intervention_changes=compare(arms,refs,stats,summary))


def audit(folder=OUT, run=RUN):
    folder = (ROOT / folder).resolve().relative_to(ROOT.resolve())
    inputs = folder/"inputs.json" if (ROOT/folder/"inputs.json").exists() else OUT/"inputs.json"
    frozen = read(OUT/"frozen.json")
    check(frozen["run_id"] == RUN and frozen["switches"] == SWITCHES and frozen["replay"] == REPLAY
          and all(digest(ROOT/p) == h for p,h in frozen["files"].items()), "Frozen design changed")
    for path,h in read(inputs)["sources"].items():
        if not path.startswith("data/raw/"):
            check(digest(ROOT/path) == h, "Input hash mismatch at " + path)
    gate, folds, groups, _ = grouped.cohort()
    chosen = read(score.evidence.COHORT)["ids"]
    check(gate == set(chosen["gate"]), "Holdout drift")
    ids = dict(tune=set(chosen["tune"]), gate=gate, dev=groups.keys()-folds.keys())
    parts = {s:partition(s,folder,run,inputs,subset,groups,folds) for s,subset in ids.items()}
    check({s:r["groups"] for s,r in parts.items()} == read(inputs)["groups"], "Group counts changed")
    return dict(run_id=run, official_directories=sum(p["checks"]["official_directories"] for p in parts.values()),
                **parts)


if __name__ == "__main__":
    print(json.dumps(audit(),indent=2,sort_keys=True))
