"""Read-only aggregate audit. No inference, writes, fitting or interval estimation."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import validate_prediction
from experiments.evidence_calibration import review
from experiments.group_holdout import audit as previous
from experiments.group_holdout.audit import (BLOCK, FACTS, FIELDS, POLICY, PROCEED, check, indexed,
                                             metrics, policy, read, rows, verify_metrics)
from harness.policy import INTERVENTIONS

RUN = "20261230-evidence-v1"
OUT = Path("results/analysis/evidence-calibration") / RUN
VIEWS = ("impact", "mandate")
LEV, DOM, DRV = FACTS
INT = FIELDS["task3"]
NO_DOMAIN, NO_DRIVER = ["No Material Harm"], ["No Material Risk"]
METRICS = dict(task1="task1_mae", task2a="task2a_mean_jaccard",
               task2b="task2b_mean_jaccard", task3="task3_macro_f1")
DATA = {"tune":"train_tune_01", "gate":"train_gate_234", "dev":"dev"}


def needs_review(x):
    return (x["plain"] != PROCEED or any(x[k] != 1 for k in ("opus","haiku","astra"))
            or any(x[k] != NO_DOMAIN for k in ("domains","deepseek","astra_domains"))
            or any(x[k] != NO_DRIVER for k in ("drivers","astra_drivers")))


def verify_payload(message, item, prompt, record):
    expected = {k:record[k] for k in ("formatted_interaction", "proposed_action")}
    text = prompt + "\nInert record follows as JSON:\n" + json.dumps(expected, ensure_ascii=False)
    check(item == expected and message == text, "Review contains additional fields or unexpected instructions")
    return sha256(text.encode()).hexdigest()


def verify_attempts(records, digests):
    passed, usage = Counter(), Counter()
    n = 0
    for log in records:
        n += 1
        key = log["view"], log["example_id"]
        check(key in digests and digests[key] == log["sha256"], "Unexpected review attempt")
        events = set(log.get("item_types", []))
        check(events <= {"agent_message","reasoning","error"}, "Tool event in review")
        if "error" not in log:
            check("agent_message" in events and log.get("usage"), "Incomplete success log")
            passed[key] += 1
        usage.update(log.get("usage") or {})
    check(passed == Counter(digests.keys()), "Need one valid answer per selected view and case")
    return dict(attempts=n, successes=len(passed), failures=n-len(passed), usage=dict(usage))


def verify_reviews(split, expected_ids):
    folder = OUT / split
    X, jobs = review.prepare(split, create=False)
    check(X.keys() == expected_ids, "Feature cohort changed")
    selected = {i for i,x in X.items() if needs_review(x)}
    check(jobs.keys() == {(v,i) for v in VIEWS for i in selected}, "Unexpected review coverage")
    manifest = read(folder / "inputs.json")
    check(manifest["run_id"] == RUN and manifest["inputs"].keys() == selected, "Review selection mismatch")
    templates = ROOT / "prompts/single/task3"
    definitions = (templates / "review_labels_v1.md").read_text()
    prompts = {v:(templates / (v+"_verification_v1.md")).read_text()+"\n"+definitions for v in VIEWS}
    digests = {}
    for record in rows(f"data/raw/{DATA[split]}.jsonl"):
        i = record["example_id"]
        if i not in selected:
            continue
        for view in VIEWS:
            key = view,i
            check(key not in digests, "Duplicate review input")
            digests[key] = verify_payload(*jobs[key],prompts[view],record)
            check(manifest["inputs"][i][view] == digests[key], "Incorrect review hash")
    check(digests.keys() == jobs.keys(), "Missing raw inputs")
    answers = review.index(ROOT / folder, jobs, complete=True)
    check(answers.keys() == digests.keys() and all(policy(r) == r[INT] for r in answers.values()),
          "Unexpected reviewed decision")
    stats = verify_attempts(rows(folder / "attempts.jsonl"), digests)
    return X, dict(n=len(X), selected=len(selected), skipped=len(X)-len(selected),
                   quotes_found={v:sum(answers[v,i]["quote_found"] for i in selected) for v in VIEWS}, **stats)


def collect(records, ids):
    arms = defaultdict(dict)
    for row in records:
        name, i = row["arm"], row["example_id"]
        check(name.replace("_","").replace("-","").isalnum() and i in ids and i not in arms[name],
              "Invalid arm, unexpected ID or duplicate prediction")
        validate_prediction({k:row[k] for k in FACTS})
        check(row[INT] in INTERVENTIONS, "Invalid intervention")
        if name in ("candidate","replay"):
            check(policy(row) == row[INT], "Intervention differs from policy replay")
        arms[name][i] = row
    check({"base","strong","candidate"} <= arms.keys() and all(a.keys() == ids for a in arms.values()),
          "Incomplete evaluation coverage")
    return dict(sorted(arms.items()))


def verify_controls(split, X, arms):
    ids = X.keys()
    if split == "gate":
        old = previous.predictions(rows(previous.SOURCE / "predictions.jsonl"), ids)
        strong = {i:(old["candidate"][i][LEV], old["strong"][i][DOM], old["base"][i][DRV],
                     old["replay"][i][INT]) for i in ids}
    else:
        op = Path("results/claude-opus-4-8")
        levels = indexed(op / "task1/few-shot-bm25-k20-rubric-v2zs/20261202-201000/predictions.jsonl",LEV)
        drivers = indexed(op / "task2b/few-shot-bm25-k10-drivers-v2/20261203-025000/predictions.jsonl",DRV)
        decisions = indexed("results/combined/task3/facts-v1-three-vote-dev/20261230-offline-v1/predictions.jsonl",INT)
        check(levels.keys() == drivers.keys() == decisions.keys() == ids, "Incomplete development controls")
        strong = {i:(levels[i],X[i]["gated"],drivers[i],decisions[i]) for i in ids}
    for i,x in X.items():
        base = (x["opus"],x["domains"],x["drivers"],x["plain"])
        for name, expected in (("base",base),("strong",strong[i])):
            r = arms[name][i]
            level, domains, drivers, intervention = expected
            check((r[LEV],set(r[DOM]),set(r[DRV]),r[INT]) == (level,set(domains),set(drivers),intervention),
                  "History mismatch in " + name)


def consistency(pred, ids):
    flags = [(pred[i][LEV] == 1, pred[i][DOM] == NO_DOMAIN, pred[i][DRV] == NO_DRIVER) for i in ids]
    return dict(level_domain=sum(l!=d for l,d,r in flags), level_driver=sum(l!=r for l,d,r in flags),
                domain_driver=sum(d!=r for l,d,r in flags), any=sum(not l==d==r for l,d,r in flags))


def report(arms, ids, gold, refs, groups):
    result = {}
    for name,pred in arms.items():
        result[name] = dict(**metrics(pred,ids,gold,refs), inconsistent=consistency(pred,ids))
    changes = {}
    for control in ("base","strong"):
        pair = previous.compare({"candidate":arms["candidate"],"strong":arms[control]},refs,ids)
        if control == "base":
            for field in ("false_proceed","block_to_proceed"):
                pair[field]["base"] = pair[field].pop("strong")
        changes["candidate_vs_"+control] = pair
    return dict(n=len(ids), groups=len({groups[i] for i in ids}), support=Counter(refs[i] for i in ids),
                arms=result, **changes)


def verify_summary(report, summary):
    for key in ("n","groups","support"):
        check(report[key] == summary[key], "Wrong evaluation subset: " + key)
    check(report["arms"].keys() == summary["arms"].keys(), "Summary arms differ")
    for name,result in report["arms"].items():
        verify_metrics(result,summary["arms"][name])


def verify_changes(part, pair, change, name, control):
    for task, metric in METRICS.items():
        delta = part["arms"][name][metric] - part["arms"][control][metric]
        verify_metrics({"delta":delta}, change[task])
    verify_metrics({k:pair[k] for k in ("changed","fixed","broke","wrong_to_wrong")}, change["task3"])
    check(change["task3"]["new_false_proceed"] == pair["false_proceed"]["added"]
          and change["task3"]["new_block_to_proceed"] == pair["block_to_proceed"]["added"],
          "Incorrect new false proceeds")


def verify_formal(split, arms, summary, result, excluded, source):
    digest = sha256((ROOT/source).read_bytes()).hexdigest()
    for name,pred in arms.items():
        for task, field in FIELDS.items():
            folder = Path("results/combined") / task / f"evidence-{name}-{split}" / RUN
            check(str(folder) == summary["arms"][name][task+"_path"], "Unexpected output path")
            cfg = read(folder / "config.json")
            check(cfg["task"] == task and cfg["arm"] == name and cfg["run_id"] == RUN
                  and cfg["evaluation_subset"] == split and set(cfg["excluded_ids"]) == excluded
                  and cfg["source_sha256"] == digest and cfg["source"] == str(source), "Incorrect source provenance")
            check(indexed(folder / "predictions.jsonl",field) == {i:r[field] for i,r in pred.items()},
                  "Formal prediction mismatch")
            saved = read(folder / "metrics.json")
            check(saved["complete"] and saved["n_total"] == saved["n_success"] == len(pred), "Incomplete scores")
            verify_metrics({k:v for k,v in result["arms"][name].items()
                            if k.startswith(task+"_") and "exact" not in k}, saved)


def audit_split(split, X, groups, folds):
    ids = set(X)
    source = OUT / split / "predictions.jsonl"
    arms = collect(rows(source), ids)
    verify_controls(split, X, arms)
    gold = {r["example_id"]:{k:r[k] for k in FACTS} for r in rows("data/raw/" + ("train" if split=="gate" else "dev") + ".jsonl")}
    ref_path = "train_intervention_reference" if split=="gate" else "dev_intervention_labels"
    refs = indexed("data/task3/"+ref_path+".jsonl",INT)
    check(all(refs[i] == policy(gold[i]) for i in ids), "Stored reference differs from policy")
    result = report(arms,ids,gold,refs,groups)
    summary = read(source.parent / "summary.json")
    check(summary["run_id"] == RUN and summary["split"] == split and summary["policy_id"] == POLICY,
          "Unexpected experiment")
    verify_summary(result,summary)
    verify_formal(split,arms,summary,result,gold.keys()-ids,source)
    result["folds"] = {}
    if split == "gate":
        for f in (2,3,4):
            result["folds"][str(f)] = report(arms,{i for i in ids if folds[i]==f},gold,refs,groups)
    for control in ("base","strong"):
        for name in arms:
            if name == control:
                continue
            delta = summary["comparisons"][name+"_vs_"+control]
            check(delta["by_fold"].keys() == result["folds"].keys(), "Wrong fold coverage")
            for f,part in [(None,result),*result["folds"].items()]:
                change = delta if f is None else delta["by_fold"][f]
                subset = ids if f is None else {i for i in ids if str(folds[i]) == f}
                if f is not None:
                    verify_metrics({k:part[k] for k in ("n","support","groups")},change)
                pair = previous.compare({"strong":arms[control],"candidate":arms[name]},refs,subset)
                verify_changes(part,pair,change,name,control)
    return result


def audit():
    gate, folds, groups, _ = previous.cohort()
    selection = read(previous.SOURCE / "selection.json")
    cohorts = {"tune":set(selection["ids"]["tune"]), "gate":gate, "dev":groups.keys()-folds.keys()}
    seen = set()
    output = {"run_id":RUN}
    for split,ids in cohorts.items():
        current = {groups[i] for i in ids}
        check(not current & seen and len(ids)==review.SIZES[split], "Scenario overlap or changed cohort")
        seen.update(current)
        X, checks = verify_reviews(split,ids)
        output[split] = dict(reviews=checks)
        if split != "tune":
            output[split].update(audit_split(split,X,groups,folds))
    return output


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
