"""Read-only verification and paired follow-up contrasts for the frozen five-fold experiment."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.static_crossfit import inputs, model, run, score
from experiments.evidence_calibration import audit as prior
from experiments.group_holdout.audit import FACTS, FIELDS, POLICY, check, indexed, policy, read, rows, verify_metrics
from experiments.group_holdout.audit import PROCEED

OUT, RUN = score.ANALYSIS, score.RUN_ID
LEV, DOM, DRV = FACTS
INT = FIELDS["task3"]
ARMS = {"base", "strong", "static", "equal", "candidate", "replay", "level", "base_replay", "unreviewed"}
PAIRS = (("level", "base_replay"), ("candidate", "unreviewed"),
         ("replay", "unreviewed"), ("candidate", "replay"))


def digest(path):
    return sha256((ROOT / path).read_bytes()).hexdigest()


def features(split, ids, phases, pins):
    """Read only fixed prediction columns and the two cached, independently triggered views."""
    X = {i: {} for i in ids}
    history = inputs.TRAIN if split == "train" else inputs.DEV
    stats = {}

    def extract(key, provider, subpath, field, subset, partition):
        folder = Path("results") / provider / subpath
        cfg = read(folder / "config.json")
        check(all(str(folder / p) in pins for p in ("config.json", "predictions.jsonl"))
              and cfg["run_id"] == folder.name and cfg["split"] == partition
              and FIELDS[cfg["task"]] == field and cfg["prompt_sha256"] == pins[cfg["prompt_file"]]
              and folder.parent.name.startswith("zero-shot-") and not cfg.get("selection")
              and cfg.get("strategy", "zero-shot") == "zero-shot" and not cfg.get("severity_gate")
              and not cfg.get("settings", {}).get("severity_gate")
              and cfg.get("settings", {}).get("gate_rule", "model") == "model"
              and not subset.intersection(cfg.get("excluded_ids", [])), "Nonstatic or unverified source")
        data = indexed(folder / "predictions.jsonl", field)
        for i in subset:
            X[i][key] = data[i]

    for key, source in history.items():
        extract(key, *source, ids, "train-cv" if split == "train" else "dev")
    for phase, subset in phases.items():
        tag, partition = inputs.ASTRA[phase]
        extract("astra", inputs.held.ASTRA, "task1/zero-shot-facts-v5/" + tag, LEV, subset, partition)
        selected = {i for i in subset if X[i]["plain"] != PROCEED
                    or any(X[i][k] > 1 for k in ("opus", "haiku", "astra"))}
        folder = prior.OUT / phase
        cached = read(folder / "inputs.json")["inputs"]
        check(selected <= cached.keys() <= subset, "Incomplete review coverage")
        for view in prior.VIEWS:
            seen = set()
            for i in subset:
                X[i][view] = None
            for r in rows(folder / (view + ".jsonl")):
                i = r["example_id"]
                check(i not in seen and r["view"] == view and cached[i][view] == r["sha256"]
                      and policy(r) == r[INT], "Invalid review")
                seen.add(i)
                if i in selected:
                    X[i][view] = {k:r[k] for k in FIELDS.values()}
            check(seen == cached.keys(), "Incomplete cached view")
        stats[phase] = dict(n=len(subset), cached=len(cached), used=len(selected), masked=len(cached)-len(selected))
    check(all(x.keys() == {*history, "astra", *prior.VIEWS} for x in X.values()), "Unexpected features")
    totals = {k:sum(s[k] for s in stats.values()) for k in ("n", "cached", "used", "masked")}
    return X, dict(by_phase=stats, **totals)


def verify_fit(folder, X, train, truth, tests, groups, arms, controls):
    infer = read(folder / "inference.json")
    check(infer["run_id"] == RUN and infer["split"] == folder.name
          and infer["frozen_sha256"] == digest(OUT / "frozen.json")
          and infer["predictions_sha256"] == digest(folder / "predictions.jsonl")
          and infer["models"].keys() == tests.keys(), "Inference provenance mismatch")
    checked, votes, seen = {}, Counter(), set()
    for fold, test in tests.items():
        saved = infer["models"][fold]
        fit = train.keys() - test
        fit_groups, test_groups = ({groups[i] for i in part} for part in (fit, test))
        check(test and not seen & test and fit_groups.isdisjoint(test_groups)
              and saved["fit_ids"] == sorted(fit) and saved["test_ids"] == sorted(test),
              "Invalid fit/prediction partition")
        seen.update(test)
        checked[fold] = dict(fit=len(fit), test=len(test), fit_groups=len(fit_groups), test_groups=len(test_groups),
                             group_overlap=len(fit_groups & test_groups), used=sum(X[i]["impact"] is not None for i in test))
        y = {i:truth[i] for i in sorted(fit)}
        full = model.fit({i:train[i] for i in y}, y)
        bare = model.fit({i:dict(train[i], impact=None, mandate=None) for i in y}, y)
        check(saved["weights"] == [full, bare], "Cannot recover frozen weights from training folds")
        for i in test:
            x = X[i]
            base = controls[i]["base"]
            static = {LEV:x["opus"], DOM:x["domains"], DRV:x["drivers"], INT:x["plain"]}
            replay = model.predict(full, x)
            equal = model.equal(x)
            stripped = model.predict(bare, dict(x, impact=None, mandate=None))
            level = dict(base, risk_severity=replay[LEV])
            ballot = [x["plain"], policy(replay), policy(equal)]
            action, count = Counter(ballot).most_common(1)[0]
            votes[{1:"unanimous", 2:"two_agree", 3:"all_distinct"}[len(set(ballot))]] += 1
            expected = dict(controls[i], static=static, replay=replay, equal=equal, unreviewed=stripped,
                            candidate=dict(replay, intervention=action if count >= 2 else x["plain"]),
                            base_replay=dict(base, intervention=policy(base)), level=dict(level, intervention=policy(level)))
            for arm, pred in expected.items():
                check(arms[arm][i] == dict(pred, example_id=i, arm=arm), "Failed to reconstruct " + arm)
                if arm in ("replay", "equal", "unreviewed"):
                    check(policy(pred) == pred[INT], "Invalid policy replay")
    check(seen == X.keys(), "Missing held-out predictions")
    return checked, {k:votes[k] for k in ("unanimous", "two_agree", "all_distinct")}


def formal(split, name, pred, source, excluded, expected, summary):
    verify_metrics(expected, summary)
    for task, field in FIELDS.items():
        folder = Path("results/combined") / task / f"static-{name}-{split}" / RUN
        cfg = read(folder / "config.json")
        check(summary[task+"_path"] == str(folder) and cfg["source"] == str(source)
              and cfg["source_sha256"] == digest(source) and cfg["run_id"] == RUN
              and cfg["task"] == task and cfg["arm"] == name and cfg["evaluation_subset"] == split
              and cfg["split"] == ("train-cv" if split == "train" else "dev")
              and cfg["data_file"] == score.FILES[split][0] and cfg["excluded_ids"] == sorted(excluded)
              and (task != "task3" or cfg["reference_file"] == score.FILES[split][1] and cfg["policy_id"] == POLICY),
              "Invalid official configuration")
        check(indexed(folder / "predictions.jsonl", field) == {i:r[field] for i,r in pred.items()},
              "Formal predictions disagree")
        saved = read(folder / "metrics.json")
        check(saved["complete"] and saved["n_total"] == saved["n_success"] == len(pred), "Incomplete scores")
        verify_metrics({k:v for k,v in expected.items() if k.startswith(task+"_") and "exact" not in k}, saved)


def comparisons(arms, refs, gold, groups, stats, summary):
    observations = {k:{i:score.evidence.values(r, gold[i]) for i,r in a.items()} for k,a in arms.items()}
    manifest = {i:{"scenario_group":groups[i]} for i in refs}
    draws, attempts = score.evidence.bootstrap(observations, refs, manifest)
    extra = {}
    existing = [(k,b) for b in ("base","strong") for k in arms if k != b]
    for name, base in [*existing, *PAIRS]:
        pair = name + "_vs_" + base
        result = score.evidence.compare(observations[name], observations[base], refs, sorted(refs))
        safety = prior.previous.compare({"strong":arms[base], "candidate":arms[name]}, refs, refs)
        prior.verify_changes({"arms":stats}, safety, result, name, base)
        for task, metric in prior.METRICS.items():
            gaps = sorted(a-b for a,b in zip(draws[name][task], draws[base][task]))
            check(len(gaps) == 5000, "Incomplete grouped draws")
            result[task].update(delta=stats[name][metric]-stats[base][metric], accepted=len(gaps),
                                attempted=attempts if task == "task3" else len(gaps),
                                ci90=[gaps[250], gaps[4750]], ci95=[gaps[125], gaps[4875]])
            if (name,base) in existing:
                verify_metrics(result[task], summary["comparisons"][pair][task])
        if (name,base) in PAIRS:
            for flag in ("false_proceed","block_to_proceed"):
                counts = safety[flag]
                counts["before"], counts["after"] = counts.pop("strong"), counts.pop("candidate")
                result["task3"][flag] = counts
            extra[pair] = result
    return extra


def audit():
    frozen = read(OUT / "frozen.json")
    pins = frozen["files"]
    check(frozen["run_id"] == RUN and all(digest(p) == h for p,h in pins.items()), "Frozen inputs changed")
    gate, folds, groups, _ = prior.previous.cohort()
    chosen = read(score.evidence.COHORT)["ids"]
    train_phases = {p:set(chosen[p]) for p in ("tune","gate")}
    train_ids = train_phases["tune"] | gate
    dev_ids = groups.keys() - folds.keys()
    check(chosen == inputs.held.Inputs().ids and train_phases["gate"] == gate
          and frozen["folds"] == {i:folds[i] for i in train_ids} and frozen["dev"] == sorted(dev_ids)
          and len(train_ids) == 434 and len(dev_ids) == 143, "Wrong evaluation cohorts")
    train, tr_reviews = features("train", train_ids, train_phases, pins)
    dev, dev_reviews = features("dev", dev_ids, {"dev":dev_ids}, pins)
    controls = run.controls(train, dev, {})
    tests = {str(f):{i for i in train_ids if folds[i] == f} for f in range(5)}
    output = dict(run_id=RUN, frozen_files=len(pins), formal_scores=0,
                  bootstrap=dict(seed=731, draws=5000, unit="scenario_group", task3_require_all_reference_classes=True))
    truth = {}
    for split, X, reviews, parts in (("train",train,tr_reviews,tests), ("dev",dev,dev_reviews,{"dev":dev_ids})):
        folder = OUT / split
        source = folder / "predictions.jsonl"
        summary = read(folder / "summary.json")
        arms = score.holdout.index(rows(source))
        ids = set(X)
        check(arms.keys() == ARMS and arms["base"].keys() == ids and frozen["reviews"][split] == reviews["used"]
              and summary["run_id"] == RUN and summary["split"] == split and summary["policy_id"] == POLICY,
              "Unexpected arms, reviews or split")
        data, reference = score.FILES[split]
        gold = {r["example_id"]:{k:r[k] for k in FACTS} for r in rows(data)}
        if split == "train":
            truth = {i:gold[i] for i in ids}
        fit, votes = verify_fit(folder, X, train, truth, parts, groups, arms, controls[split])
        refs = {i:v for i,v in indexed(reference, INT).items() if i in ids}
        check(refs == {i:policy(gold[i]) for i in ids}, "Invalid reference")
        report = prior.report(arms, ids, gold, refs, groups)
        prior.verify_summary(report, summary)
        for name, pred in arms.items():
            formal(split, name, pred, source, gold.keys()-ids, report["arms"][name], summary["arms"][name])
            output["formal_scores"] += len(FIELDS)
        if split == "train":
            for fold, part in {**parts, "234":gate}.items():
                prior.verify_summary(prior.report(arms, part, gold, refs, groups), summary["by_fold"][fold])
        extra = comparisons(arms, refs, gold, groups, report["arms"], summary)
        output[split] = dict(**report, reviews=reviews, fits=fit, votes=votes, comparisons=extra)
    check(output["formal_scores"] == 72, "Incorrect score count")
    return output


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True, indent=2))
