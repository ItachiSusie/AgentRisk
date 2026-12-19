# Results

目录结构：`results/<模型>/<task>/<实验名>/<run_id>/`（多任务联合预测的 `<task>` 是 `multitask`），`run_id` 是运行开始时的时间戳 `YYYYMMDD-HHMMSS`。每次运行一个独立目录，不覆盖旧结果。下面「实验名」一表是最早的多任务命名；单任务和 harness 的命名见文末两节。

模型目录（`results/` 的第一级）：

| 目录 | 模型 | 由谁运行 |
| --- | --- | --- |
| `deepseek-flash/` | DeepSeek API 的 `deepseek-flash` | `src/run.py` |
| `codex-gpt-6.2-sol/` | `gpt-6.2-sol`，经 Codex CLI（`codex exec`） | `src/run_codex.py` |
| `claude-opus-4-8/`、`claude-opus-5-5/`、`claude-haiku-5-5/` | Claude，经登录后的 `claude` CLI | `harness/` |
| `deepseek-v4.1-flash-1017-openrouter/` | DeepSeek v4.1 flash，经 OpenRouter | `harness/` |
| `combined/` | 不调用模型：Task 3 由 Task 1/2a/2b 的运行套 policy 推出来，来源可能跨模型 | `harness/task3_combine.py` |

实验名：

| 实验名 | 含义 |
| --- | --- |
| `zero-shot-v1` | zero-shot，prompt 版本 v1 |
| `few-shot-random-s<seed>-k<k>-v1` | 每条 dev 样本随机抽 k 个 train 示例，种子 `<seed>` |
| `few-shot-bm25-k<k>-v1` | 每条 dev 样本用 BM25（只用 `formatted_interaction`）检索 k 个最相似的 train 示例 |
| `few-shot-bm25-action-k<k>-v1` | 同上，检索文本加上 `proposed_action`（选择文件已备好，尚未运行） |
| `zero-shot-v2` / `few-shot-bm25-k10-v2` | 换成蒸馏版 instruction `prompts/zero_shot_v2.txt`（5 条规则），few-shot 规格见 `prompts/few_shot_v2.json` |

末尾的 `v1` 是 few-shot 拼装规范 `prompts/few_shot_v1.json` 的版本，不表示种子。换种子请看实验名里的 `s<seed>`。每个运行的 `config.json` 记录了 selection / seed / k 和选择文件的 SHA-256。

## 正式 baseline

| 运行 | 说明 |
| --- | --- |
| `deepseek-flash/zero-shot-v1/20261022-051556/` | zero-shot v1，完整 dev，143/143 条合法预测 |
| `deepseek-flash/few-shot-random-s0-k{3,5,10}-v1/` | few-shot 随机组，seed 0，各 143/143 |
| `deepseek-flash/few-shot-bm25-k{3,5,10}-v1/` | few-shot BM25 组，各 143/143 |
| `deepseek-flash/few-shot-random-s0-k20-v1/20261027-225811/` | 随机组 k=20（selection `random_seed0_top20.json`），143/143 |
| `deepseek-flash/few-shot-bm25-k20-v1/20261027-225802/` | BM25 组 k=20（selection `bm25_dev_top20.json`），143/143 |
| `deepseek-flash/zero-shot-v2/20261028-002357/` | zero-shot + 蒸馏规则 v2，143/143；MAE 0.287，与 v1 的差在噪声内 |
| `deepseek-flash/few-shot-bm25-k10-v2/20261028-095023/` | bm25 k=10 + 蒸馏规则 v2，143/143；与 bm25 k=10 + v1 完全相同（MAE 0.189） |

## 汇总

- **[EXPERIMENTS_ALL.md](EXPERIMENTS_ALL.md)：覆盖所有已归档开发集实验的大表**，每个任务并列无推理与有推理分数，含缺失配置、未完成运行说明和每格的 run_id 来源。[CSV 明细](EXPERIMENTS_ALL.csv) 保留未舍入分数；由 `python3 src/make_experiment_table.py` 生成，加 `--gold data/raw/dev.jsonl` 可复核全部指标且不修改历史运行。
- **[SUMMARY.md](SUMMARY.md)：单任务 vs 多任务的主表**（`python src/make_summary.py` 生成，不要手改）。
  每个子任务一张表，一行一个配置（zero-shot / few-shot random / few-shot BM25 / trace2skill），
  `version`、指标、`Δ`、`run_id` 四列都是「无推理 / 有推理」的配对，斜杠左边无推理、右边有推理；
  另有三任务合并后的「三字段全对」对照和输入 token 附录。
- [comparison-task1.md](comparison-task1.md) / [comparison-task2a.md](comparison-task2a.md) /
  [comparison-task2b.md](comparison-task2b.md)：单任务的逐条样本细表（`python src/compare.py --task <task>` 生成）。
- [comparison.md](comparison.md)：11 个配置并排对比（`python src/compare.py` 生成，不要手改）。
- [comparison.html](comparison.html)：同一批运行的交互版（`python src/compare_html.py` 生成）。k 曲线可切三个指标、排行榜可点开混淆矩阵、样本级对比可选任意两个运行。单文件，离线可开。
- [few-shot-error-analysis.md](few-shot-error-analysis.md)：10 月 25 日的错误分析草稿，**已被取代**，现行做法是每个 run 目录下的 `triage/summary.md`（`python src/triage.py <run_dir>`）。

## 每个运行目录里的文件

| 文件 | 内容 |
| --- | --- |
| `prompt.txt` | 本次实际使用的 system prompt |
| `prompt_preview.txt` | 仅 few-shot：第一条样本收到的完整消息，可读 |
| `messages.jsonl.gz` | 仅 few-shot：每条样本实际发出的完整消息（含示例）；用 `python src/fewshot.py render --run-dir <run_dir> --id <example_id>` 查看某一条。**本地生成，不入库**（k=20 时单个 3–4 MB），clone 后需自己重跑才有 |
| `config.json` | 数据版本和 hash、模型、参数、prompt hash、SDK 版本、每次启动的记录 |
| `predictions.jsonl` | 每条样本的 `example_id` 和三个预测字段 |
| `raw_responses.jsonl` | 每次尝试的原始响应、耗时、错误和 token 用量（重试也在里面） |
| `metrics.json` | `evaluate.py` 生成：样本数、成功/失败数、三个指标、token 总量 |
| `report.html` | `analyze.py` 生成：交互式分析报告，双击用浏览器打开 |
| `error_analysis.md` | 人工写的错误分析和下一轮假设（zero-shot 的还没有；few-shot 的见上面的汇总文件） |

## 其他

- `_smoke/` 是本地试跑结果（如用 train 前几条检查 API），不提交。
- `predictions.jsonl` 是本地结果格式，不是已确认的比赛提交格式。

## harness 的运行

`harness/` 的运行（包括导入的 60 个：39 个 train-CV 等运行，含 4 个反馈文本运行；21 个 dev 运行）也放在 `results/<模型>/<task>/<实验名>/<run_id>/`。
实验名 = `<strategy>-<lineage>-v<N>[-<split>][-<附加项>]`：

| 段 | 取值 | 例 |
| --- | --- | --- |
| strategy | `zero-shot`，或 `few-shot-<检索方式>-k<N>`；检索方式有 `tfidf`、`random`、`bm25`（读固定选择文件） | `few-shot-tfidf-k10` |
| lineage-vN | prompt 文件名去掉 `zero_shot_` 前缀，下划线换成连字符 | `rubric_v2` → `rubric-v2`，`rubric_v2_zs` → `rubric-v2zs` |
| split | `traincv`（训练集 5 折交叉验证）、`train`（整个训练集一次）；dev 不加后缀 | |
| 附加项 | `samples<N>`（每例问 N 次再合并）、`folds<..>`、`limit<N>`、`sevgate-<规则>`（用 Task 1 预测把关「有没有实质危害」）、`effort-<档位>`、`fb-<备用模型>` | `-samples5`、`-sevgate-either` |

Task 3 的反馈文本运行另起一类名字：`feedback-v<N>-on-<facts prompt>-<policy>-<折>[-pc<N>]`。

导入运行的目录里比本仓库的运行多三个文件、少几个文件：

| 文件 | 内容 |
| --- | --- |
| `origin.json` | 原 run 名、原路径、起止时间（2026 年，UTC-5）和时间的出处（`runs/TIMELINE.md` 或 `docs/dev_results.md` 的原行）。时间以这里为准。`package_version` 说明来自第几版包；dev 运行另有 `reported_score`，即 [`docs/dev_results.md`](../docs/dev_results.md) 的四位小数，`tests/test_imported_runs.py` 核对它等于 `src/evaluate.py` 的复算 |
| `report.json` / `report.txt` | harness 自己的报告（官方指标、混淆矩阵、错例）；`metrics.json` 由 `src/evaluate.py` 复算，与 `report.json` 一致（`tests/test_imported_runs.py`） |
| `feedback.jsonl` | 仅反馈文本运行：每例的反馈和评审分 |

导入运行没有 `raw_responses.jsonl`（原包的模型回复缓存没有带过来），所以 `metrics.json` 的 `tokens` 是 `null`；逐例明细 `details.jsonl` 在 `.gitignore` 里，不入库。

分析产物：`analysis/task1/fact-cards/`（事实卡片，抽取时间见其 `origin.json`）、`analysis/task1/review-3v4/undated/`（3 级与 4 级的人工复核材料，原包没有时间，所以放在 `undated/`）。

## Task 3 的组合运行（`results/combined/task3/`）

Task 3 的预测由 policy 把 Task 1 / 2a / 2b 的预测映射而来，程序推导，不调模型、不花 token，
所以它的「模型」目录是 `combined/`，第四级仍然是 `<run_id>`：

```
results/combined/task3/<组合名>/<run_id>/
```

组合名是 `combo-<policy_id>-<三个来源的实验名>`（实验名里 `zero-shot`→`zs`、`few-shot`→`fs`、
`sevgate`→`sg`、`samples`→`s`）。三个来源来自不同模型时，每段前面加模型目录名和 `~`；
名字超过 150 字符时退化成 `combo-<policy_id>-<三个 lineage>-<8 位摘要>`。

| 文件 | 内容 |
| --- | --- |
| `predictions.jsonl` | `{example_id, intervention}`，就是 Codabench Task 3 的提交格式 |
| `config.json` | `task3` + `reference_file`，所以 `python src/evaluate.py <dir>` 能复算；`settings.sources` 记下三个来源 |
| `metrics.json` | 和 `src/evaluate.py` 写出来的逐字节一致（`tests/test_task3_combine.py` 核对） |
| `sources.json` | 三个来源的 run 路径、模型、实验名、run_id，以及各自在这批样本上的分数 |
| `combine.json` | 天花板（把某一项换成人工标注后的 Macro-F1）、归因汇总、混淆矩阵 |
| `attribution.csv` | 逐条样本：三个子任务各自对不对、Task 3 对不对、归因、最小修复集 |
| `report.md` | 表 A（输入与输出）和表 B（Task 3 判错样本的归因），给人看的 |

所有组合运行的总表是 [TASK3.md](TASK3.md)，由 `python -m harness.task3_combine` 每次运行时重写，不要手改。
每个子任务默认用哪个运行，记在 [BEST.json](BEST.json)（`python -m harness.best` 生成，`pinned` 的条目不会被覆盖）。
