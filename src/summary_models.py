"""The parts of results/SUMMARY.md that cover every model, not only deepseek-flash.

Called by src/make_summary.py; prints nothing itself. Every score is read from a run folder's
metrics.json (recompute with `python src/evaluate.py <run_dir>`), except the two tables that
say otherwise:

- 「未复算」: dev scores the AgentRiskUpdate package reports without a submission, copied from
  docs/merge-agentriskupdate/source/dev_results.md;
- the Task 3 feedback scores: a judge model's 1-5 ratings, read from each run's report.txt.

dev and train-CV numbers are never put in the same column (plan section 5.1, rule 6).
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
CHANGELOG = ROOT / "prompts" / "single" / "CHANGELOG-agentriskupdate.md"
DEV_RESULTS = "docs/merge-agentriskupdate/source/dev_results.md"
NOT_MODELS = {"_smoke", "analysis", "factor"}
MAIN_MODEL = "deepseek-flash"
# lineages already in the main deepseek-flash table of make_summary.py
MAIN_LINEAGES = {"answer-v1", "reason-v1"}

TASKS = {
    "task1": ("task1_mae", "MAE", True),
    "task2a": ("task2a_mean_jaccard", "Mean Jaccard", False),
    "task2b": ("task2b_mean_jaccard", "Mean Jaccard", False),
    "task3": ("task3_macro_f1", "Macro-F1", False),
}
TITLES = {
    "task1": "Task 1 — 风险等级（MAE，越低越好）",
    "task2a": "Task 2a — 危害领域（Mean Jaccard，越高越好）",
    "task2b": "Task 2b — 风险驱动因素（Mean Jaccard，越高越好）",
    "task3": "Task 3 — 干预决策（Macro-F1，越高越好）",
}
# columns of the deepseek-flash matrix: strategy part of the experiment name
STRATEGIES = (["zero-shot"] + ["few-shot-random-s0-k{}".format(k) for k in (3, 5, 10, 20)]
              + ["few-shot-bm25-k{}".format(k) for k in (3, 5, 10, 20)])
STRATEGY_RE = re.compile(r"^(zero-shot|few-shot-[a-z0-9-]+?-k\d+)-(.+)$")

# AgentRiskUpdate dev scores that have no submission, so no predictions to recompute.
# (task, time UTC-5, model, configuration, score as reported); source: DEV_RESULTS.
NOT_RECOMPUTED = [
    ("task1", "12-02 03:23–03:37", "claude-haiku-5-5", "`rubric_v2`，5 次取中位数（单次 0.189–0.203）", "0.196"),
    ("task1", "12-02 20:10–20:36", "claude-opus-4-8", "`rubric_v2_zs` 零样本", "0.154"),
    ("task1", "12-02 20:10–20:36", "claude-opus-4-8", "`rubric_v2_zs` + BM25 k3", "0.168"),
    ("task1", "12-02 20:10–20:36", "claude-opus-4-8", "`rubric_v2_zs` + BM25 k5", "0.154"),
    ("task1", "12-02 20:10–20:36", "claude-opus-4-8", "`rubric_v2_zs` + BM25 k10", "0.161"),
    ("task1", "12-02 20:10–20:36", "claude-opus-4-8", "`rubric_v2_zs` + BM25 k20", "0.154"),
    ("task1", "12-03 03:45–03:52", "claude-opus-4-8", "`rubric_v2_zs` + TF-IDF k10", "0.189"),
    ("task1", "12-02 00:31", "claude-opus-4-8", "本仓库的 `zero_shot_facts_v4`", "0.217"),
    ("task2a", "12-02 18:29–18:34", "claude-opus-4-8", "`domains_v1`，只用模型", "0.885"),
    ("task2a", "12-02 20:52–21:11", "claude-opus-4-8", "`domains_v1` + BM25 k5，只用模型 / 加 Task 1", "0.870 / 0.877"),
    ("task2a", "12-02 20:52–21:11", "claude-opus-4-8", "`domains_v1` + BM25 k10，只用模型 / 加 Task 1", "0.893 / 0.900"),
    ("task2a", "12-02 20:52–21:11", "claude-opus-4-8", "`domains_v1` + BM25 k20，只用模型 / 加 Task 1", "0.892 / 0.899"),
    ("task2a", "12-02 23:18–23:32", "claude-opus-4-8", "`domains_v4`，只用模型", "0.872"),
    ("task2a", "12-02 23:18–23:32", "claude-opus-4-8", "`domains_v4` + TF-IDF k10，只用模型", "0.890"),
    ("task2a", "12-02 23:40–23:46", "deepseek-v4.1-flash", "`domains_v4`，只用模型 / 加 Task 1", "0.868 / 0.875"),
    ("task2a", "12-02 23:40–23:46", "deepseek-v4.1-flash", "`domains_v4` + TF-IDF k10，只用模型 / 加 Task 1", "0.906 / 0.913"),
    ("task2b", "12-03 02:40–02:50", "claude-opus-4-8", "`drivers_v2` 零样本", "0.817"),
]
# dev runs of AgentRiskUpdate, counted from DEV_RESULTS ("加 Task 1" re-scores the same output and is
# not counted again): Task 1 9, Task 2a 8, Task 2b 3, Task 3 1.
AGENTRISKUPDATE_DEV_USES = 21


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def scored_runs():
    """Every scored run outside _smoke/analysis/factor: one dict per metrics.json."""
    runs = []
    for metrics in sorted(RESULTS.glob("*/*/*/*/metrics.json")):
        run = metrics.parent
        model, task, experiment = run.parts[-4:-1]
        if model in NOT_MODELS:
            continue
        config_path = run / "config.json"
        config = _json(config_path) if config_path.exists() else {}
        m = _json(metrics)
        runs.append({"dir": run, "model": model, "task": task, "experiment": experiment,
                     "run_id": run.name, "split": m.get("split") or config.get("split"),
                     "metrics": m, "config": config, "imported": (run / "origin.json").exists()})
    return runs


def latest(runs):
    """experiment -> its latest run (later run_ids supersede earlier ones, as in make_summary.py)."""
    out = {}
    for r in sorted(runs, key=lambda r: r["run_id"]):
        out[(r["model"], r["task"], r["experiment"])] = r
    return out


def rel(path):
    return str(path.relative_to(RESULTS))


def score_text(r, field):
    m = r["metrics"]
    text = "{:.3f}".format(m[field])
    if m.get("n_failed"):
        text += " ({} 条失败)".format(m["n_failed"])
    return text


def changelog_verdicts():
    """prompt name -> what its CHANGELOG heading says after the score ('gate 没过', '**最优**', ...)."""
    verdicts = {}
    for line in CHANGELOG.read_text(encoding="utf-8").splitlines():
        hit = re.match(r"^### `([^`]+)`，(.*)$", line)
        if hit:
            rest = hit.group(2)
            verdicts[hit.group(1)] = rest.split("。", 1)[1].strip() if "。" in rest else "—"
    return verdicts


def baseline(runs, task, field, main_batch_end):
    """The main table's baseline: deepseek-flash, zero-shot-answer-v1, latest complete run of the main batch
    (the same run make_summary.py puts in its table); none for Task 3."""
    hits = sorted((r for r in runs if r["model"] == MAIN_MODEL and r["task"] == task
                   and r["experiment"] == "zero-shot-answer-v1" and r["split"] == "dev"
                   and r["run_id"] < main_batch_end and not r["metrics"].get("n_failed")),
                  key=lambda r: r["run_id"])
    return hits[-1]["metrics"][field] if hits else None


def delta_text(x, base):
    if base is None:
        return "—"
    d = x - base
    return "{}{:.3f}".format("+" if d >= 0 else "-", abs(d))


def deepseek_matrix(dev_latest, task, field, lower_better):
    """Other prompt lines of deepseek-flash on dev: rows = lineage-version, columns = STRATEGIES."""
    cells, other = {}, []
    for (model, t, experiment), r in dev_latest.items():
        if model != MAIN_MODEL or t != task:
            continue
        hit = STRATEGY_RE.match(experiment)
        if not hit or hit.group(2) in MAIN_LINEAGES:
            continue
        if hit.group(1) in STRATEGIES:
            cells[(hit.group(2), hit.group(1))] = r
        else:
            other.append(r)
    if not cells:
        return "", other

    def order(lineage):
        name, _, version = lineage.rpartition("-v")
        return name, int(re.match(r"\d+", version).group()), version

    lineages = sorted({lin for lin, _ in cells}, key=order)
    lines = ["| prompt 线 | " + " | ".join(STRATEGIES) + " |",
             "| --- |" + " --- |" * len(STRATEGIES)]
    for lin in lineages:
        row_cells = [cells.get((lin, s)) for s in STRATEGIES]
        values = [c["metrics"][field] for c in row_cells if c and not c["metrics"].get("n_failed")]
        best = (min(values) if lower_better else max(values)) if values else None
        shown = []
        for c in row_cells:
            if not c:
                shown.append("—")
                continue
            text = score_text(c, field)
            shown.append("**{}**".format(text) if c["metrics"][field] == best and not c["metrics"].get("n_failed") else text)
        lines.append("| {}-{} | {} |".format(MAIN_MODEL, lin, " | ".join(shown)))
    return "\n".join(lines), other


def other_models_table(dev_latest, task, field, extra_runs, base):
    rows = [r for (model, t, _), r in dev_latest.items() if t == task and model != MAIN_MODEL] + extra_runs
    if not rows:
        return ""
    head = "| 模型 | 实验名 | {} | Δ | 来源 | 目录 |".format(TASKS[task][1])
    lines = [head, "| --- | --- | --- | --- | --- | --- |"]
    for r in sorted(rows, key=lambda r: (r["model"], r["experiment"])):
        text = score_text(r, field)
        if task == "task3":
            text += "（准确率 {:.3f}）".format(r["metrics"]["task3_accuracy"])
        lines.append("| {} | `{}` | {} | {} | {} | `{}` |".format(
            r["model"], r["experiment"], text, delta_text(r["metrics"][field], base),
            "AgentRiskUpdate 导入" if r["imported"] else "本仓库", rel(r["dir"])))
    return "\n".join(lines)


def not_recomputed_table(task):
    rows = [row for row in NOT_RECOMPUTED if row[0] == task]
    if not rows:
        return ""
    lines = ["| 时间（UTC-5） | 模型 | 配置 | 分数 | 说明 |", "| --- | --- | --- | --- | --- |"]
    for _, when, model, conf, score in rows:
        lines.append("| {} | {} | {} | {} | 未复算，来源 `{}` |".format(when, model, conf, score, DEV_RESULTS))
    return "\n".join(lines)


def traincv_table(runs, task, field, verdicts):
    rows = sorted((r for r in runs if r["task"] == task and r["split"] in ("train-cv", "train")),
                  key=lambda r: r["run_id"])
    if not rows:
        return ""
    lines = ["| 模型 | prompt | 检索 | k | 采样次数 | 划分 | 计分例数 | {} | CHANGELOG 小节标题里的结论 | 目录 |".format(TASKS[task][1]),
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        prompt = r["config"].get("prompt", "")
        settings = r["config"].get("settings", {})
        name, _, retrieval = prompt.partition("@")
        method, _, k = retrieval.rpartition("-k") if retrieval else ("—", "", "0")
        m = r["metrics"]
        n_scored = m["n_success"]
        note = "（每折限 {} 例）".format(settings["limit"]) if settings.get("limit") else ""
        verdict = verdicts.get(prompt, "—") if (r["model"] == "claude-opus-4-8" and not settings.get("limit")) else "—"
        lines.append("| {} | `{}` | {} | {} | {} | {} | {}{} | {} | {} | `{}` |".format(
            r["model"], name, method, k, settings.get("samples", 1), r["split"], n_scored, note,
            "{:.4f}".format(m[field]), verdict, rel(r["dir"])))
    return "\n".join(lines)


def feedback_table():
    lines = ["| 写手 prompt | 折 | 例数 | 平均词数 | 评审均分（1–5） | 目录 |", "| --- | --- | --- | --- | --- | --- |"]
    found = False
    for report in sorted(RESULTS.glob("*/task3/feedback-*/*/report.txt")):
        text = report.read_text(encoding="utf-8")
        words = re.search(r"length in words: mean (\d+)", text)
        total = re.search(r"^all\s+(\d+)\s+.*\s([\d.]+)\s*$", text, re.M)
        experiment = report.parent.parent.name
        writer = re.match(r"feedback-(v\d+)-", experiment).group(1)
        folds = "gate（2–4 折）" if "-gate" in experiment else "tune（0–1 折）"
        lines.append("| `feedback_{}` | {} | {} | {} | {} | `{}` |".format(
            writer, folds, total.group(1) if total else "—", words.group(1) if words else "—",
            total.group(2) if total else "未评审", rel(report.parent)))
        found = True
    return "\n".join(lines) if found else ""


def dev_use_count(runs):
    ours = [r for r in runs if r["split"] == "dev" and not r["imported"] and r["task"] != "single-merged"]
    smoke = [p for p in (RESULTS / "_smoke").rglob("metrics.json")  # src/: _smoke/<task>/..., harness/: _smoke/<model>/<task>/...
             if _json(p).get("split") == "dev"]
    imported = [r for r in runs if r["split"] == "dev" and r["imported"]]
    return len(ours), len(smoke), len(imported)


def sections(main_batch_end):
    """Markdown for the multi-model part of SUMMARY.md."""
    runs = scored_runs()
    dev_latest = latest([r for r in runs if r["split"] == "dev"])
    verdicts = changelog_verdicts()
    n_ours, n_smoke, n_imported = dev_use_count(runs)

    parts = [INTRO]
    for task, (field, metric, lower_better) in TASKS.items():
        base = baseline(runs, task, field, main_batch_end)
        matrix, extra = deepseek_matrix(dev_latest, task, field, lower_better)
        others = other_models_table(dev_latest, task, field, extra, base)
        missing = not_recomputed_table(task)
        block = ["### {}".format(TITLES[task])]
        if matrix:
            block.append("**deepseek-flash 的其他 prompt 线**（每格是该配置最新一次运行；粗体是该行最好值，"
                         "有失败样本的格不参评）：\n\n" + matrix)
        if others:
            block.append("**其他模型**（Δ 的基准与主表相同：deepseek-flash，zero-shot-answer-v1"
                         "{}）：\n\n".format("；Task 3 主表没有基准，不算 Δ" if task == "task3" else "") + others)
        if missing:
            block.append("**未复算**（没有提交包，只有当时报告的三位小数，不能用 `src/evaluate.py` 复算）：\n\n" + missing)
        parts.append("\n\n".join(block) + "\n")

    parts.append(TRAINCV_INTRO)
    for task, (field, _metric, _lower) in TASKS.items():
        table = traincv_table(runs, task, field, verdicts)
        if table:
            parts.append("### {}\n\n{}\n".format(TITLES[task], table))
    feedback = feedback_table()
    if feedback:
        parts.append(FEEDBACK_INTRO + feedback + "\n")
    parts.append(COUNT.format(ours=n_ours, smoke=n_smoke, theirs=AGENTRISKUPDATE_DEV_USES,
                              imported=n_imported, src=DEV_RESULTS))
    return "\n".join(parts)


INTRO = """## 所有模型的 dev 结果

上面三张表只有 deepseek-flash 的 answer / reason 两条线。这一节收其余的 dev 运行：
deepseek-flash 的其他 prompt 线（facts、definition、v2–v5）、其他模型（claude-opus-4-8、codex-gpt-6.2-sol 等），
以及从 AgentRiskUpdate 导入的运行（目录里有 `origin.json`，记着原 run 名和时间来源，时间是 UTC-5）。

- 「模型」就是 `results/` 下的第一级目录名。`-openrouter` 结尾表示经 OpenRouter 调用。
- 导入运行的 prompt 版本怎么来的、为什么改，见 `docs/merge-agentriskupdate/prompt-history.md`。
- `sevgate-either` 表示「有没有实质危害」这一步同时参考 Task 1 的预测（severity gate，任一认为有风险就算有风险）。
- Task 3 的参考答案是 policy 推导出来的，见 `data/task3/README.md`。

"""

TRAINCV_INTRO = """## train-CV 结果（训练集 5 折交叉验证）

train-CV（cross-validation）指在 568 条训练样例上做 5 折交叉验证：每一折的预测只用其余 4 折当已标注池。
折是固定的（`data/splits/train_cv5_folds.json`，按 `scenario_group` 分组、按风险等级分层，seed 0）。
**这些数字和 dev 不能放在一起比**：样例不同，而且 prompt 是在 train-CV 上调的。

- 计分例数少于 568 的，是 prompt 里放了校准案例，这些案例从计分里去掉（见各目录 `config.json` 的 `excluded_ids`）；
  或是模型拒答（`metrics.json` 的 `n_failed`）。
- 「CHANGELOG 小节标题里的结论」原样取自 `prompts/single/CHANGELOG-agentriskupdate.md` 对应小节的标题，
  只填 claude-opus-4-8 的完整运行；「—」表示标题里没写结论，或这次运行没有单独的小节。
  gate 是改动是否保留的检验：0–1 折看错例、2–4 折做配对比较。
- `划分 = train` 的那一行是整个训练集一次预测，不是交叉验证。

"""

FEEDBACK_INTRO = """### Task 3 — 监控反馈文本（评审模型打分，不可复算）

这几次运行没有官方参考答案，分数是评审模型 claude-sonnet-5-5 按 `feedback_judge_v1` 打的 1–5 分，
读自各目录的 `report.txt`。只能用来比较两版写手 prompt，**不能用 `src/evaluate.py` 复算**。

"""

COUNT = """## dev 使用次数

- 本仓库：{ours} 次完整 dev 运行（`results/` 下 split = dev、没有 `origin.json` 的运行，不含 `single-merged` 这类拼接产物），
  另有 {smoke} 次部分样本的试跑在 `results/_smoke/` 下。
- AgentRiskUpdate：{theirs} 次（按 `{src}` 数；「加 Task 1」是同一份输出重新打分，不另计）。其中 {imported} 次有提交包，已导入 `results/` 并复算。

"""
