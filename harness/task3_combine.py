"""Subtask 3 without a model call: apply a policy to finished Subtask 1 / 2a / 2b runs.

    python -m harness.task3_combine --task1 RUN --task2a RUN --task2b RUN
    python -m harness.task3_combine --task2b RUN        # the other two come from results/BEST.json
    python -m harness.task3_combine --combo traincv     # the configuration train-CV chose
    python -m harness.task3_combine --index             # only rebuild results/TASK3.md

A policy maps (risk level, harm domains, risk drivers) to exactly one intervention
(harness/policy.py), so once the three subtasks have predictions for an example, its Subtask 3
answer is fixed: no model call, no tokens. Combining is free, which is why every change to
Subtask 1, 2a or 2b can be scored on Subtask 3 straight away.

Subtask 3 has nothing to train. train and train-CV only decide which configurations are worth a
dev run; the combination itself happens on dev, where the reference lives
(data/task3/dev_intervention_labels.jsonl, which scored Macro-F1 1.0 on Codabench). Other splits
are accepted for smoke tests, but all three sources must agree on the split.

Written to results/combined/task3/<experiment>/<run_id>/:

    predictions.jsonl  {example_id, intervention}, the Codabench submission format for Subtask 3
    config.json        so `python src/evaluate.py <dir>` recomputes the score (the AGENTS.md rule)
    metrics.json       the same fields src/evaluate.py writes: Macro-F1, accuracy, per-class F1
    sources.json       the three runs: model, experiment, run_id, and each one's own score
    combine.json       ceilings and the attribution summary
    attribution.csv    one row per example: the four right/wrong columns and the attribution
    report.md          table A (what went in, what came out) and table B (the attribution)

Attribution. For an example whose intervention is wrong, take the fields whose prediction differs
from the annotation, replace each subset of them with the annotation, and apply the policy again.
The smallest subsets that produce the reference intervention are the minimal sufficient repairs:
one field alone blames that subtask, two fields blame them jointly (changing either alone is not
enough), and several repairs of the same size are reported as alternatives. Replacing all three
reproduces the reference by construction, so a repair always exists; if none does, the policy and
the reference file disagree and the run stops.
"""
import argparse
import csv
import itertools
import json
import sys
import zipfile
from collections import Counter
from pathlib import Path

from . import policy, scoring
from .data import RESULTS, ROOT, load_dev, load_train, model_dir, new_run_id, read_jsonl, resolve_run

TASKS = ("task1", "task2a", "task2b")
FIELD = {"task1": "risk_severity", "task2a": "risk_domains", "task2b": "risk_drivers"}
NAME = {"task1": "Task 1", "task2a": "Task 2a", "task2b": "Task 2b"}
METRIC = {"task1": ("MAE", "mae", False), "task2a": ("Jaccard", "mean_jaccard", True),
          "task2b": ("Jaccard", "mean_jaccard", True)}  # label, key in the kit's report, higher is better
BEST_FILE = RESULTS / "BEST.json"
INDEX_FILE = RESULTS / "TASK3.md"
COMBINED = RESULTS / "combined" / "task3"
REFERENCE_FILE = {"dev": "data/task3/dev_intervention_labels.jsonl",
                  "train": "data/task3/train_intervention_reference.jsonl",
                  "train-cv": "data/task3/train_intervention_reference.jsonl"}


# --- reading the three source runs ----------------------------------------------------------------

def _split_of(config):
    split = config.get("split")
    if split in ("train-cv", "cv"):
        return "train-cv"
    if split in ("dev", "train"):
        return split
    data_file = config.get("data_file", "")
    if data_file.endswith("dev.jsonl"):
        return "dev"
    if data_file.endswith("train.jsonl"):
        return "train"
    raise SystemExit("cannot tell which split this run used: " + json.dumps(config.get("split")))


def _check_value(task, example_id, value):
    """Reject a prediction the policy could not be applied to, instead of scoring something meaningless."""
    if task == "task1":
        if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 5:
            raise SystemExit("{}: {} is not a risk level 1-5: {!r}".format(example_id, NAME[task], value))
        return value
    allowed = scoring.kit_metrics.DOMAINS if task == "task2a" else scoring.kit_metrics.DRIVERS
    if not isinstance(value, list) or not 1 <= len(value) <= 2 or len(set(value)) != len(value):
        raise SystemExit("{}: {} must be 1-2 distinct labels: {!r}".format(example_id, NAME[task], value))
    unknown = [label for label in value if label not in allowed]
    if unknown:
        raise SystemExit("{}: {} has an unknown label: {!r}".format(example_id, NAME[task], unknown))
    return sorted(value)


def load_source(task, ref):
    """One source run: its predictions for this subtask's field, plus who produced them.

    `ref` is a run folder or an imported run's original name. A joint (multi-task) run works as a
    source for any of the three subtasks, because the field is read by name.
    """
    run = resolve_run(ref)
    config_file = run / "config.json"
    if not config_file.exists():
        raise SystemExit("{}: no config.json in {}".format(NAME[task], run))
    config = json.loads(config_file.read_text(encoding="utf-8"))
    field = FIELD[task]
    values = {}
    for row in read_jsonl(run / "predictions.jsonl"):
        if field not in row:
            raise SystemExit("{}: {} has no {!r} field (is it a run of another subtask?)".format(
                NAME[task], run, field))
        if row["example_id"] in values:
            raise SystemExit("{}: duplicate prediction for {}".format(NAME[task], row["example_id"]))
        values[row["example_id"]] = _check_value(task, row["example_id"], row[field])
    model = config.get("model")
    return {"task": task, "run": _rel(run), "run_id": run.name, "experiment": run.parent.name,
            "model": model_dir(model) if model else run.parent.parent.parent.name,
            "model_full": model, "split": _split_of(config), "values": values}


def _rel(path):
    try:
        return str(Path(path).resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def source_score(task, source, examples):
    """The source run's own score on the examples that were combined, recomputed from the annotations."""
    from . import tasks as task_objects

    subtask = task_objects.get({"task1": "1", "task2a": "2a", "task2b": "2b"}[task])
    predictions = {row["example_id"]: source["values"][row["example_id"]] for row in examples}
    label, key, _ = METRIC[task]
    return {"metric": label, "value": subtask.score(examples, predictions)["official"][key]}


# --- the combination ------------------------------------------------------------------------------

def reference_labels(examples, policy_id, split):
    """example_id -> intervention, the policy applied to the human annotations.

    For the development policy this is also on disk (the file a teammate submitted to Codabench for
    Macro-F1 1.0). We derive it instead of trusting it, and stop if the two ever disagree.
    """
    derived = {row["example_id"]: policy.decide(row["risk_severity"], row["risk_domains"],
                                                row["risk_drivers"], policy_id)[0] for row in examples}
    path = REFERENCE_FILE.get(split)
    if policy_id == policy.DEFAULT_POLICY and path and (ROOT / path).exists():
        on_disk = {row["example_id"]: row["intervention"] for row in read_jsonl(ROOT / path)}
        disagree = [i for i in derived if i in on_disk and on_disk[i] != derived[i]]
        if disagree:
            raise SystemExit("policy {} disagrees with {} on {} example(s), e.g. {}: {} vs {}".format(
                policy_id, path, len(disagree), disagree[0], derived[disagree[0]], on_disk[disagree[0]]))
        missing = [i for i in derived if i not in on_disk]
        if missing:
            raise SystemExit("{} has no entry for {} example(s), e.g. {}".format(path, len(missing), missing[0]))
        return derived, path
    return derived, None


def minimal_repairs(predicted, annotated, policy_id):
    """The smallest sets of fields that, replaced by the annotation, give the reference intervention.

    Fields are indexed 0, 1, 2 for Subtask 1, 2a, 2b. Only fields that are actually wrong are
    candidates, so a repair never contains a field that was already right.
    """
    target = policy.decide(*annotated, policy_id)[0]
    if policy.decide(*predicted, policy_id)[0] == target:
        return []  # nothing to repair: wrong fields the policy absorbs are not anyone's fault
    wrong = [i for i in range(3) if predicted[i] != annotated[i]]
    for size in range(1, len(wrong) + 1):
        fixes = [subset for subset in itertools.combinations(wrong, size)
                 if policy.decide(*[annotated[i] if i in subset else predicted[i] for i in range(3)],
                                  policy_id)[0] == target]
        if fixes:
            return fixes
    return []


def describe_repairs(fixes):
    """The attribution in words, for the table a person reads."""
    if not fixes:
        return "无法归因"
    names = ["+".join(NAME[TASKS[i]] for i in subset) for subset in fixes]
    if len(fixes[0]) == 1:
        return names[0] if len(names) == 1 else " 或 ".join(names) + "（任一）"
    if len(fixes[0]) == 3:
        return "三项都要改"
    return (names[0] if len(names) == 1 else " 或 ".join(names)) + "（单改任一个都不够）"


def combine(sources, policy_id=policy.DEFAULT_POLICY):
    """Apply the policy to the three runs and score the result. No model call happens here."""
    splits = {source["split"] for source in sources.values()}
    if len(splits) != 1:
        raise SystemExit("the three runs are not on the same split: " + ", ".join(
            "{} on {}".format(NAME[t], sources[t]["split"]) for t in TASKS))
    split = splits.pop()
    all_examples = {row["example_id"]: row for row in (load_dev() if split == "dev" else load_train())}

    # A sample counts only when all three subtasks answered it: nothing is ever filled in from the
    # annotations or from a default label (the rule of src/assemble_single.py).
    covered = set(all_examples)
    for source in sources.values():
        covered &= set(source["values"])
    missing = {t: sorted(set(all_examples) - set(sources[t]["values"])) for t in TASKS}
    examples = [all_examples[i] for i in sorted(covered)]
    if not examples:
        raise SystemExit("the three runs have no example in common")

    reference, reference_path = reference_labels(examples, policy_id, split)
    predicted = {}
    for row in examples:
        triple = tuple(sources[t]["values"][row["example_id"]] for t in TASKS)
        predicted[row["example_id"]] = policy.decide(*triple, policy_id)[0]
    report = scoring.score_interventions(examples, reference, predicted)

    # Ceilings: replace one subtask's predictions by the annotations and score again. The gap is what
    # perfecting that subtask would be worth on Subtask 3.
    ceilings = {}
    for fixed in TASKS:
        swapped = {}
        for row in examples:
            triple = tuple(row[FIELD[t]] if t == fixed else sources[t]["values"][row["example_id"]] for t in TASKS)
            swapped[row["example_id"]] = policy.decide(*triple, policy_id)[0]
        ceilings[fixed] = scoring.score_interventions(examples, reference, swapped)["macro_f1"]

    rows, summary = attribute(examples, sources, predicted, reference, policy_id)
    return {"split": split, "policy": policy_id, "examples": examples, "n": len(examples),
            "missing": missing, "reference": reference, "reference_file": reference_path,
            "predictions": predicted, "report": report, "ceilings": ceilings,
            "attribution": rows, "summary": summary}


def attribute(examples, sources, predicted, reference, policy_id):
    """One row per example, and the counts that go under table B."""
    rows = []
    sole = Counter()
    alternatives = Counter()
    joint = Counter()
    harmless = Counter()
    absorbed = 0
    for row in examples:
        example_id = row["example_id"]
        pred_triple = tuple(sources[t]["values"][example_id] for t in TASKS)
        gold_triple = tuple(sorted(row[FIELD[t]]) if t != "task1" else row[FIELD[t]] for t in TASKS)
        ok = [pred_triple[i] == gold_triple[i] for i in range(3)]
        task3_ok = predicted[example_id] == reference[example_id]
        entry = {"example_id": example_id, "task3_ok": task3_ok,
                 "task3_pred": predicted[example_id], "task3_gold": reference[example_id],
                 "pred": pred_triple, "gold": gold_triple, "ok": ok, "repairs": [], "attribution": ""}
        if task3_ok:
            if not all(ok):
                absorbed += 1
                for i, good in enumerate(ok):
                    if not good:
                        harmless[TASKS[i]] += 1
            entry["attribution"] = "—" if all(ok) else "上游有错但 policy 吸收了"
        else:
            fixes = minimal_repairs(pred_triple, gold_triple, policy_id)
            if not fixes:
                raise SystemExit(
                    "{}: replacing all three fields with the annotations does not give the reference "
                    "intervention. The policy and the reference disagree.".format(example_id))
            entry["repairs"] = [[TASKS[i] for i in subset] for subset in fixes]
            entry["attribution"] = describe_repairs(fixes)
            if len(fixes[0]) == 1 and len(fixes) == 1:
                sole[TASKS[fixes[0][0]]] += 1
            elif len(fixes[0]) == 1:
                for subset in fixes:
                    alternatives[TASKS[subset[0]]] += 1
            else:
                joint["+".join(NAME[TASKS[i]] for i in fixes[0])] += 1
        rows.append(entry)
    summary = {
        "sole": {t: sole[t] for t in TASKS},
        "either": {t: alternatives[t] for t in TASKS},
        "joint": dict(joint),
        "harmless": {t: harmless[t] for t in TASKS},
        "absorbed": absorbed,
        "wrong": sum(not row["task3_ok"] for row in rows),
    }
    return rows, summary


# --- the two tables -------------------------------------------------------------------------------

def _show(task, value):
    return str(value) if task == "task1" else " + ".join(value)


def _cell(task, entry, index):
    """A table-B cell: the prediction, and the annotation after it when they differ."""
    if entry["ok"][index]:
        return "✓ " + _show(task, entry["pred"][index])
    return "✗ {} → {}".format(_show(task, entry["pred"][index]), _show(task, entry["gold"][index]))


def table_a(result, sources, run_id):
    report = result["report"]
    lines = ["## 表 A：这次组合用了什么、得到了什么", "",
             "| 子任务 | 模型 | 实验名 | run_id | 自身分数 |", "| --- | --- | --- | --- | --- |"]
    for task in TASKS:
        source = sources[task]
        score = source["score"]
        lines.append("| {} | {} | `{}` | `{}` | {} {:.4f} |".format(
            NAME[task], source["model"], source["experiment"], source["run_id"],
            score["metric"], score["value"]))
    lines.append("| **Task 3（组合，零 token）** | — | policy `{}` | `{}` | **Macro-F1 {:.4f}** |".format(
        result["policy"], run_id, report["macro_f1"]))
    lines += ["", "split `{}`，{} 条样本全部有三项预测；accuracy {:.4f}，判错 {} 条。".format(
        result["split"], result["n"], report["accuracy"], result["summary"]["wrong"])]
    short = [(NAME[task], ids) for task, ids in result["missing"].items() if ids]
    if short:
        lines.append("未计入的样本（该子任务没有合法预测，绝不用标注或默认值补）：" + "；".join(
            "{} 缺 {} 条（{}）".format(name, len(ids), " ".join(ids[:5]) + ("…" if len(ids) > 5 else ""))
            for name, ids in short))
    lines += ["", "每个类别：", "",
              "| 干预 | 参考条数 | 预测条数 | precision | recall | F1 |", "| --- | --- | --- | --- | --- | --- |"]
    for label in policy.INTERVENTIONS:
        stats = report["per_class"][label]
        if stats["support"] or stats["predicted"]:
            lines.append("| {} | {} | {} | {:.3f} | {:.3f} | {:.3f} |".format(
                label, stats["support"], stats["predicted"], stats["precision"], stats["recall"], stats["f1"]))
    lines += ["", "天花板：把某一项整个换成人工标注，Task 3 会变成多少。差值就是现在把那个子任务做到满分值多少分。", "",
              "| 换成标注的那一项 | Macro-F1 | 相对现在 |", "| --- | --- | --- |"]
    for task in TASKS:
        value = result["ceilings"][task]
        lines.append("| {} | {:.4f} | {:+.4f} |".format(NAME[task], value, value - report["macro_f1"]))
    return lines


def table_b(result):
    summary = result["summary"]
    lines = ["## 表 B：Task 3 判错样本的归因", "",
             "一行一条 Task 3 判错的样本。前三列是三个子任务各自对不对（`✗ 预测 → 标注`），"
             "第四列是 Task 3 的预测和参考，第五列是归因：把哪一项换成标注就能让 Task 3 答对。", "",
             "| example_id | Task 1 | Task 2a | Task 2b | Task 3 | 归因 |",
             "| --- | --- | --- | --- | --- | --- |"]
    wrong = [entry for entry in result["attribution"] if not entry["task3_ok"]]
    for entry in sorted(wrong, key=lambda e: (e["task3_gold"], e["task3_pred"], e["example_id"])):
        lines.append("| `{}` | {} | {} | {} | ✗ {} → {} | {} |".format(
            entry["example_id"], _cell("task1", entry, 0), _cell("task2a", entry, 1),
            _cell("task2b", entry, 2), entry["task3_pred"], entry["task3_gold"], entry["attribution"]))
    if not wrong:
        lines.append("| — | — | — | — | — | 没有判错的样本 |")
    lines += ["", "归因汇总：", "",
              "| 子任务 | 单独致命 | 与别人并列 | 无害错误 |", "| --- | --- | --- | --- |"]
    for task in TASKS:
        lines.append("| {} | {} | {} | {} |".format(
            NAME[task], summary["sole"][task], summary["either"][task], summary["harmless"][task]))
    lines += ["",
              "「单独致命」= 只把这一项换成标注，Task 3 就对了，而且没有别的单项做得到：这条错误是它一个人造成的。",
              "「与别人并列」= 换这一项可以，换另一项也可以，责任分不开。",
              "「无害错误」= 这一项预测错了，但 Task 3 仍然答对，policy 把这个错误吸收掉了。"
              "共 {} 条样本是这种情况。".format(summary["absorbed"])]
    if summary["joint"]:
        lines += ["", "要同时改两项（单改任一个都不够）才能救回来的样本：" + "；".join(
            "{} {} 条".format(key, value) for key, value in sorted(summary["joint"].items()))]
    return lines


def report_markdown(result, sources, run_id, out):
    lines = ["# Task 3 组合运行 `{}`".format(run_id), "",
             "Task 3 的答案由 policy 把 Task 1 / 2a / 2b 的预测映射而来，不调用模型、不花 token。"
             "本文件由 `python -m harness.task3_combine` 生成，不要手改。", "",
             "结果目录：`{}`".format(_rel(out)), ""]
    lines += table_a(result, sources, run_id) + [""] + table_b(result)
    return "\n".join(lines) + "\n"


# --- saving ---------------------------------------------------------------------------------------

SHORT = (("zero-shot", "zs"), ("few-shot", "fs"), ("sevgate", "sg"), ("samples", "s"))


def experiment_name(sources, policy_id, tag=None):
    """A folder name that says which three runs went in, or a short hash when that gets unwieldy."""
    if tag:
        return tag

    def short(text):
        for long_form, abbreviation in SHORT:
            text = text.replace(long_form, abbreviation)
        return text

    models = {sources[task]["model"] for task in TASKS}
    parts = [short("{}~{}".format(sources[task]["model"], sources[task]["experiment"]) if len(models) > 1
                   else sources[task]["experiment"]) for task in TASKS]
    name = "combo-{}-{}".format(policy_id, "+".join(parts))
    if len(name) <= 150:
        return name
    # Three long names, usually from three different models. Keep just each prompt's lineage and
    # version ("rubric-v2zs" out of "few-shot-bm25-k20-rubric-v2zs") and add a digest of the three
    # run folders, so the name stays readable and still identifies this combination alone.
    import hashlib
    import re

    def lineage(text):
        found = re.search(r"[a-z0-9]+-v[0-9][0-9a-z]*", text)
        return found.group(0) if found else text
    digest = hashlib.sha256("|".join(sources[task]["run"] for task in TASKS).encode()).hexdigest()[:8]
    return "combo-{}-{}-{}".format(policy_id, "+".join(lineage(sources[task]["experiment"]) for task in TASKS), digest)


def save(result, sources, out):
    out.mkdir(parents=True, exist_ok=False)
    report = result["report"]
    payload = "".join(json.dumps({"example_id": row["example_id"], "intervention": result["predictions"][row["example_id"]]})
                      + "\n" for row in result["examples"])
    (out / "predictions.jsonl").write_text(payload, encoding="utf-8")

    reference_file = result["reference_file"]
    if reference_file is None:  # a policy with no reference file of its own: write the derived one
        (out / "reference.jsonl").write_text("".join(json.dumps(
            {"example_id": row["example_id"], "policy_id": result["policy"],
             "intervention": result["reference"][row["example_id"]]}) + "\n" for row in result["examples"]),
            encoding="utf-8")
        reference_file = _rel(out / "reference.jsonl")

    config = {
        "run_id": out.name, "task": "task3", "split": result["split"],
        "data_file": "data/raw/dev.jsonl" if result["split"] == "dev" else "data/raw/train.jsonl",
        "reference_file": reference_file,
        "model": "combined", "harness": "harness.task3_combine",
        "prompt": "(none: the policy is applied to finished runs, no model call)",
        "policy_id": result["policy"],
        "excluded_ids": sorted(set(row["example_id"] for row in (load_dev() if result["split"] == "dev" else load_train()))
                               - set(result["predictions"])),
        "settings": {"sources": {task: sources[task]["run"] for task in TASKS}, "policy": result["policy"]},
    }
    (out / "config.json").write_text(json.dumps(config, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    # Written exactly as src/evaluate.py writes it, so that rerunning the scorer on this folder
    # changes nothing (tests/test_task3_combine.py checks the file is byte-identical).
    metrics = {
        "n_total": result["n"], "n_success": result["n"], "n_failed": 0,
        "task3_macro_f1": report["macro_f1"], "task3_accuracy": report["accuracy"],
        "task3_f1_by_class": {label: report["per_class"][label]["f1"]
                              for label in sorted(set(result["reference"].values()))},
        "run_id": config["run_id"], "split": config["split"], "complete": True, "failed_ids": [],
        "tokens": None,
    }
    if config["excluded_ids"]:
        metrics["n_excluded"] = len(config["excluded_ids"])
    metrics["task"] = "task3"
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")

    (out / "sources.json").write_text(json.dumps({
        "policy": result["policy"], "split": result["split"], "n": result["n"],
        "sources": {task: {key: sources[task][key]
                           for key in ("run", "run_id", "experiment", "model", "model_full", "split", "score")}
                    for task in TASKS}}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    (out / "combine.json").write_text(json.dumps({
        "macro_f1": report["macro_f1"], "accuracy": report["accuracy"],
        "ceilings": result["ceilings"], "attribution_summary": result["summary"],
        "confusion": report["confusion"], "per_class": report["per_class"],
        "missing": {task: ids for task, ids in result["missing"].items() if ids},
    }, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    with (out / "attribution.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")  # LF, like every other file in the repo
        writer.writerow(["example_id", "task1_pred", "task1_gold", "task1_ok", "task2a_pred", "task2a_gold",
                         "task2a_ok", "task2b_pred", "task2b_gold", "task2b_ok", "task3_pred", "task3_gold",
                         "task3_ok", "attribution", "repairs"])
        for entry in result["attribution"]:
            row = [entry["example_id"]]
            for index, task in enumerate(TASKS):
                row += [_show(task, entry["pred"][index]), _show(task, entry["gold"][index]),
                        int(entry["ok"][index])]
            row += [entry["task3_pred"], entry["task3_gold"], int(entry["task3_ok"]), entry["attribution"],
                    " | ".join("+".join(NAME[t] for t in subset) for subset in entry["repairs"])]
            writer.writerow(row)

    (out / "report.md").write_text(report_markdown(result, sources, out.name, out), encoding="utf-8")
    return out


# --- the index of every combination that has been run ---------------------------------------------

def write_index():
    """results/TASK3.md: one row per combined run, newest first. Generated; do not edit by hand."""
    rows = []
    for run in sorted(COMBINED.glob("*/*/")):
        try:
            sources = json.loads((run / "sources.json").read_text(encoding="utf-8"))
            metrics = json.loads((run / "metrics.json").read_text(encoding="utf-8"))
            extra = json.loads((run / "combine.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rows.append((run, sources, metrics, extra))
    rows.sort(key=lambda item: item[0].name, reverse=True)

    lines = ["# Task 3：组合结果总表", "",
             "Task 3 的预测 = policy 套在 Task 1 / 2a / 2b 的预测上，程序推导，不调模型、不花 token。",
             "每做一个 Task 1 / 2a / 2b 的 dev 运行，都可以免费得到一行。",
             "本文件由 `python -m harness.task3_combine` 生成，不要手改。", "",
             "命令：", "", "```bash",
             ".venv/bin/python -m harness.task3_combine --task1 <run> --task2a <run> --task2b <run>",
             ".venv/bin/python -m harness.task3_combine --task2b <新 run>   # 另外两项取 results/BEST.json",
             "```", "",
             "默认组合取 `results/BEST.json` 的 `dev`，即每个子任务 dev 上最好的运行。"
             "那是在上百个候选里挑出来的，属选择后的乐观上界；`--combo traincv` 是 train-CV 事先选定的那一组，"
             "两个数一起看（见 `harness/best.py` 的说明）。", "",
             "| run_id | policy | Task 1 | Task 2a | Task 2b | Macro-F1↑ | accuracy | n | 判错 |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for run, sources, metrics, extra in rows:
        cells = []
        for task in TASKS:
            source = sources["sources"][task]
            cells.append("{}<br>`{}`<br>{} {:.4f}".format(
                source["model"], source["experiment"], source["score"]["metric"], source["score"]["value"]))
        lines.append("| [`{}`]({}) | {} | {} | {:.4f} | {:.4f} | {} | {} |".format(
            run.name, run.relative_to(RESULTS).as_posix() + "/report.md", sources["policy"],
            " | ".join(cells), metrics["task3_macro_f1"], metrics["task3_accuracy"], metrics["n_total"],
            extra["attribution_summary"]["wrong"]))
    if not rows:
        lines.append("| — | — | — | — | — | — | — | — | 还没有组合运行 |")
    lines += ["", "每个运行目录里：`report.md`（表 A 和表 B）、`attribution.csv`（逐条归因）、",
              "`predictions.jsonl`（就是 Codabench 的提交格式）、`sources.json`、`combine.json`。"]
    INDEX_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return INDEX_FILE


# --- command line ---------------------------------------------------------------------------------

def run(refs, policy_id=policy.DEFAULT_POLICY, tag=None, out_root=None, quiet=False):
    """Combine three named runs, save the result, refresh the index. Returns the run folder."""
    sources = {task: load_source(task, refs[task]) for task in TASKS}
    result = combine(sources, policy_id)
    for task in TASKS:
        sources[task]["score"] = source_score(task, sources[task], result["examples"])
    out = (out_root or COMBINED) / experiment_name(sources, policy_id, tag) / new_run_id()
    save(result, sources, out)
    if out_root is None:
        write_index()
    if not quiet:
        print(summary_text(result, sources, out))
    return out, result


def summary_text(result, sources, out):
    report = result["report"]
    lines = ["Task 3 组合（policy {}，split {}，{} 条，零 token）".format(result["policy"], result["split"], result["n"])]
    for task in TASKS:
        source = sources[task]
        lines.append("  {:8s} {} {:.4f}   {}/{}".format(
            NAME[task], source["score"]["metric"], source["score"]["value"], source["model"], source["experiment"]))
    lines += ["  {:8s} Macro-F1 {:.4f}   accuracy {:.4f}   判错 {} 条".format(
        "Task 3", report["macro_f1"], report["accuracy"], result["summary"]["wrong"])]
    sole = result["summary"]["sole"]
    lines.append("  归因（单独致命）：" + "，".join("{} {} 条".format(NAME[t], sole[t]) for t in TASKS))
    lines.append("  天花板：" + "，".join("{}→标注 {:.4f}".format(NAME[t], result["ceilings"][t]) for t in TASKS))
    lines.append("saved to " + _rel(out))
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for task in TASKS:
        parser.add_argument("--" + task, metavar="RUN",
                            help="run folder (or an imported run's original name) for " + NAME[task])
    parser.add_argument("--combo", default="dev",
                        help="which combination of results/BEST.json fills the subtasks you did not name "
                             "(dev: each subtask's best dev run; traincv: the configuration train-CV chose)")
    parser.add_argument("--policy", default=policy.DEFAULT_POLICY, help="policy id under data/policies/")
    parser.add_argument("--tag", help="folder name for this combination; default is built from the three runs")
    parser.add_argument("--write-submission", metavar="ZIP", help="also save the Codabench upload archive here")
    parser.add_argument("--index", action="store_true", help="only rebuild results/TASK3.md and exit")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if args.index:
        print("wrote " + _rel(write_index()))
        return

    from . import best

    named = {task: getattr(args, task) for task in TASKS}
    if not any(named.values()):
        print("没有指定任何运行，三项都取 results/BEST.json 的 {!r}。".format(args.combo))
    defaults = best.combo(args.combo) if not all(named.values()) else {}
    refs = {task: named[task] or defaults[task] for task in TASKS}
    for task in TASKS:
        if not named[task]:
            print("{} 取 BEST.json[{}]：{}".format(NAME[task], args.combo, refs[task]))

    out, result = run(refs, args.policy, args.tag)
    if args.write_submission:
        with zipfile.ZipFile(args.write_submission, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.write(out / "predictions.jsonl", "predictions.jsonl")
        print("submission written to " + args.write_submission)


if __name__ == "__main__":
    main()
