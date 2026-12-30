"""离线诊断。默认在临时目录复算核对，--write 只创建新结果，不替换历史运行。"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
from statistics import fmean
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import compute_metrics, jaccard
from evaluate import task3_metrics
from experiments.privacy_access.score import NO_DRIVER, NO_HARM, PRIVACY, column, targets
from experiments.privacy_disclosure.score import diagnostics, restore_omission
from experiments.privacy_material.score import subgroup
from experiments.task2b_gpt_prompt.score import by_id, cluster_interval, evaluator_run
from experiments.task3_review.score import BLOCK, PROCEED, compare, counts, finish, policy_label
from harness.policy import DEFAULT_POLICY

RUN = "20261230-consensus-v1"
ANALYSIS = Path("results/analysis/privacy-consensus") / RUN
HISTORY = Path("results/analysis/privacy-disclosure/20261230-disclosure-v1")
DIAGNOSIS = Path("results/analysis/privacy-diagnosis/20261230-diagnosis-v1/diagnosis.json")
COMBINED = Path("results/combined")
FIELDS = {"task1": "risk_severity", "task2a": "risk_domains", "task2b": "risk_drivers"}
SIZES = {"gate": (341, 304, 176, 16, 10), "dev": (143, 143, 81, 8, 7)}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def agree(row):
    return row["risk_severity"] == 1 and row["risk_domains"] == NO_HARM


def replay(material, opus, astra, specialist, *, privacy_only):
    """只读取预测。保留其他 Opus 干预，未给缺失事实填值。"""
    ids = {i for i, decision in opus.items() if decision == PROCEED}
    require(material.keys() == ids and ids <= astra.keys() and ids <= specialist.keys(),
            "Incomplete original Proceed cohort")
    rows, selected = {}, set()
    for i, row in material.items():
        require(policy_label(row) == row["intervention"], "Material policy mismatch")
        if (not privacy_only or row["risk_domains"] == [PRIVACY]) and agree(astra[i]) and agree(specialist[i]):
            selected.add(i)
            row = dict(row, risk_severity=1, risk_domains=NO_HARM, risk_drivers=NO_DRIVER)
            row["intervention"] = policy_label(row)
        rows[i] = row
    return (rows, opus | column(rows, "intervention")), selected


def risk_delta(new, old, gold, manifest, field):
    def value(row, ref):
        return abs(row - ref) if field == "risk_severity" else jaccard(row, ref)
    gap = {i: value(new[i][field], gold[i][field]) - value(old[i][field], gold[i][field])
           for i in sorted(old)}
    result = cluster_interval(list(gap), manifest, lambda sample: fmean(gap[i] for i in sample),
                              repeats=5000, seed=731)
    direction = -1 if field == "risk_severity" else 1
    return dict(delta=result["difference_candidate_minus_baseline"], ci95=result["ci95"],
                groups=result["group_count"], improved=sum(direction * g > 0 for g in gap.values()),
                worsened=sum(direction * g < 0 for g in gap.values()))


def safety(new, old, refs, ids):
    changed = [i for i in ids if new[i] != old[i]]
    false = [i for i in changed if new[i] == PROCEED != refs[i]]
    return dict(changed=len(changed), fixed=sum(new[i] == refs[i] for i in changed),
                broke=sum(old[i] == refs[i] for i in changed), new_false_proceed=len(false),
                new_block_to_proceed=sum(refs[i] == BLOCK for i in false),
                new_false_proceed_by_reference=Counter(refs[i] for i in sorted(false)))


def evaluate(dest, split, name, arm, gold, refs, cfg):
    rows, pred = arm
    result = diagnostics(column(rows, "risk_domains"), gold, pred, refs)
    for task, field in {**FIELDS, "task3": "intervention"}.items():
        values = pred if task == "task3" else column(rows, field)
        path = COMBINED / task / f"consensus-{name}-{split}" / RUN
        config = dict(cfg, task=task, arm=name, excluded_ids=sorted(gold.keys() - values.keys()))
        if task != "task3":
            config.pop("reference_file")
        scores = evaluator_run(dest / path, config, field, {i: values[i] for i in sorted(values)})
        crosscheck = (task3_metrics(pred, refs) if task == "task3" else
                      compute_metrics(rows, {i: r for i, r in gold.items() if i in rows}, task))
        require(scores["complete"] and all(scores[k] == v for k, v in crosscheck.items()), str(path))
        result[task + "_path"] = str(path)
        result.update({k: v for k, v in scores.items() if k.startswith(task + "_")})
        if task == "task3":
            with (dest / path / "facts.jsonl").open("x") as fh:
                for i in sorted(rows):
                    print(json.dumps(rows[i]), file=fh)
    return result


def load(split):
    paths = {name: HISTORY / split / f"{name}.jsonl" for name in ("astra", "specialist", "omission")}
    material = Path(f"material-omission-{split}/20261230-material-v1")
    paths.update(opus=COMBINED / "task3" / f"review-baseline-{split}/20261230-review-v1/predictions.jsonl",
                 facts=COMBINED / "task3" / material / "facts.jsonl",
                 decisions=COMBINED / "task3" / material / "predictions.jsonl",
                 domains=COMBINED / "task2a" / material / "predictions.jsonl")
    sources = {name: by_id(ROOT / path) for name, path in paths.items()}
    opus = column(sources["opus"], "intervention")
    facts = sources["facts"]
    pred = column(sources["decisions"], "intervention")
    restore_omission(column(facts, "intervention"), opus, pred)
    require(sources["specialist"].keys() == opus.keys() <= sources["astra"].keys()
            and facts.keys() == sources["omission"].keys()
            and column(sources["domains"], "risk_domains") == column(facts, "risk_domains"),
            "Frozen cohort mismatch")
    manifest = by_id(ROOT / "data/raw/split_manifest.jsonl")
    for name in ("astra", "specialist", "omission", "facts"):
        require(all(r["scenario_group"] == manifest[i]["scenario_group"] and
                    policy_label(r) == r["intervention"] for i, r in sources[name].items()),
                name + " labels or groups changed")
    return paths, sources, manifest, opus, (facts, pred)


def stage(dest, split):
    paths, sources, manifest, opus, base = load(split)
    variants = {name: replay(base[0], opus, sources["astra"], sources["specialist"], privacy_only=flag)
                for name, flag in (("privacy", True), ("agreement", False))}
    require(variants["privacy"][1] <= variants["agreement"][1], "Invalid trigger sets")

    # 规则仅依赖预测。选完样本才读取参考字段和原误报名单。
    data = "data/raw/train.jsonl" if split == "gate" else "data/raw/dev.jsonl"
    reference = "data/task3/" + ("train_intervention_reference.jsonl" if split == "gate"
                                else "dev_intervention_labels.jsonl")
    gold = {i: {k: r[k] for k in FIELDS.values()} for i, r in by_id(ROOT / data).items()}
    refs = {i: policy_label(gold[i]) for i in sorted(opus)}
    stored = by_id(ROOT / reference)
    require(all(stored[i]["intervention"] == v for i, v in refs.items()), "Policy reference mismatch")
    target = targets(sources["omission"], gold)
    residual = targets(base[0], gold)
    old_cases = {r["example_id"]: r["status"] for r in json.loads((ROOT / DIAGNOSIS).read_text())["cases"]
                 if r["split"] == split}
    require(old_cases.keys() == target and residual == {i for i in old_cases if old_cases[i] == "remaining"}
            and (len(sources["astra"]), len(opus), len(base[0]), len(target), len(residual)) == SIZES[split],
            "Diagnostic cohort mismatch")
    cfg = dict(run_id=RUN, model="combined", split="train-cv" if split == "gate" else "dev",
               evaluation_subset=split, policy_id=DEFAULT_POLICY, data_file=data, reference_file=reference,
               sources={k: str(v) for k, v in paths.items()})
    files = [*paths.values(), Path(data), Path(reference), Path("data/raw/split_manifest.jsonl"),
             ANALYSIS / "protocol.md", DIAGNOSIS, Path(__file__).resolve().relative_to(ROOT),
             Path("harness/policy.py"), Path("src/evaluate.py"), Path(f"data/policies/{DEFAULT_POLICY}.json")]
    summary = dict(run_id=RUN, split=split, policy=DEFAULT_POLICY, n_facts=len(base[0]), n_task3=len(refs),
                   support=Counter(refs.values()), target=len(target), residual=len(residual),
                   bootstrap=dict(repeats=5000, seed=731, unit="scenario_group", task3_require_all_classes=True,
                                  task3_groups=len({manifest[i]["scenario_group"] for i in refs})),
                   sha256={str(p): hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in files},
                   arms={}, comparisons={})
    opus_metrics = task3_metrics(opus, refs)
    saved = json.loads((ROOT / paths["opus"].parent / "metrics.json").read_text())
    require(all(saved[k] == v for k, v in opus_metrics.items()), "Opus baseline mismatch")
    summary["arms"]["opus"] = dict(**opus_metrics, **counts(opus, refs), task3_path=str(paths["opus"].parent))
    for name, (arm, selected) in {"material": (base, set()), **variants}.items():
        rows, pred = arm
        scores = evaluate(dest, split, name, arm, gold, refs, cfg)
        remaining = targets(rows, gold)
        require(remaining == residual - selected == {i for i in target if pred[i] != refs[i]},
                "Target replay mismatch")
        scores.update(selected=len(selected), fact_changes=sum(r != base[0][i] for i, r in rows.items()),
                      target_fixed=len(target - remaining), residual_fixed=len(residual - remaining),
                      remaining=len(remaining))
        summary["arms"][name] = scores
        summary["comparisons"][name + "_vs_opus"] = {
            **compare(pred, opus, refs, manifest), **safety(pred, opus, refs, refs)}
        if name == "material":
            for task, key in (("task2a", "domains"), ("task3", "decisions")):
                previous = json.loads((ROOT / paths[key].parent / "metrics.json").read_text())
                require(all(scores[k] == v for k, v in previous.items() if k.startswith(task + "_")),
                        "Material baseline mismatch")
            continue
        other = refs.keys() - target
        summary["comparisons"][name + "_vs_material"] = dict(
            **{k: risk_delta(rows, base[0], gold, manifest, f) for k, f in FIELDS.items()},
            task3={**compare(pred, base[1], refs, manifest), **safety(pred, base[1], refs, refs)},
            outside_target={**subgroup(arm, base, other, gold, refs), **safety(pred, base[1], refs, other)},
            target=subgroup(arm, base, target, gold, refs), residual=subgroup(arm, base, residual, gold, refs))
    folder = dest / ANALYSIS / split
    folder.mkdir(parents=True)
    (folder / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="只创建新结果，不覆盖")
    args = parser.parse_args()
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    with TemporaryDirectory() as tmp:
        for split in SIZES:
            stage(Path(tmp), split)
        finish(Path(tmp), args.write)
    print("Wrote" if args.write else "Verified", RUN, "24 evaluations, 2 split summaries")


if __name__ == "__main__":
    main()
