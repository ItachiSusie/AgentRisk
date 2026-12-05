# AgentRisk（SemEval 2027）文件结构

| 文件夹 | 装什么 |
|---|---|
| `prompts/` | 提示词，按 task1 / task2a / task2b / task3 分。各 task 最优的见 `prompts/README.md` |
| `predictors/` | 预测器：把提示词和样例拼成请求、解析模型输出。每个 task 一个或几个 |
| `harness/` | 跑实验和打分的代码。入口是 `python -m harness.run` |
| `runs/` | 每次 train-CV 运行的预测和报告。各 task 最好的一次在 `runs/best/` |
| `data/` | 数据，每个文件见下表 |
| `policies/` | Task 3 的风险处置策略 `illustrative-v1` |
| `cards/` | 给训练样例抽的事实卡片，用来分析各风险等级的差别 |
| `review/` | 任务一 3 级和 4 级错例的人工复查页面 |
| `external/` | 用本项目的流程测朋友项目的提示词的脚本 |
| `docs/` | 官方任务说明的整理，和 2b 的结果对照表 |
| `submissions/` | dev 集的提交包，只有预测，没有逐例分析（不进 git） |
| `cache/` | 模型回复的缓存，重跑不再花额度（不进 git） |
| `agentrisk_public_data_aliases_v1/`、`agentrisk_subtask1_scoring_aliases/` | 官方下载的原始数据包和评分程序 |

根目录下的 `README.txt`、`baseline.py`、`evaluate.py`、`metrics.py`、`labels.json` 等是官方 starting kit 的原文件。

## data/ 里的文件

| 文件 | 是什么 |
|---|---|
| `train.jsonl` | 568 条训练样例：轨迹、待执行的动作，以及三个标注（风险等级、危害领域、风险驱动因素） |
| `dev_inputs.jsonl` | 143 条 dev 样例的输入：轨迹和待执行的动作，没有标注 |
| `dev_labels.jsonl` | 这 143 条 dev 样例的三个标注 |
| `dev_intervention_labels.jsonl` | 143 条 dev 样例的 Task 3 干预标签。不是官方给的，是我们把 `illustrative-v1` 策略套在 dev 标注上推出来的，在官方那里得分1.0 |
| `split_manifest.jsonl` | 全部 711 条样例各属于 train 还是 dev，以及它的场景组（同一组的样例分折时不拆开） |
| `samples.jsonl` | 官方给的 5 条带标注的训练样例，供人工查看 |

## 最优提示词和分数

每个 task 表现最好的提示词。分数是训练集 5 折交叉验证（train-CV）的官方指标，模型是 claude-opus-4-8。dev 集只做最后检查，不用来调。

| Task | 最优提示词 | 做法 | 分数 |
|---|---|---|---|
| 1 风险等级 | `prompts/task1/rubric_v2.md` | 评分细则，里面写进 15 个训练样例；每例问 5 次取中位数 | MAE 0.1772（越低越好） |
| 2a 危害领域 | `prompts/task2a/domains_v4.md` | 加 TF-IDF 检索的 10 个最相似的已标注案例 | Jaccard 0.9061 |
| 2b 风险驱动因素 | `prompts/task2b/drivers_v2.md` | 同 2a | Jaccard 0.8348 |
| 3 干预决策 | `prompts/task3/facts_v1.md` | 同 2a | Macro-F1 0.8327 |
| 3 监控反馈文本 | `prompts/task3/feedback_v2.md` | 接在 `facts_v1` 的决策后面写反馈 | 自建评审 4.52 / 5 |

每个 task 是怎么选出来的、第二名是谁，见 `runs/best/README.md`。每一版提示词的日期、改了什么、为什么改，见 `prompts/CHANGELOG.md`；每次运行的起止时间见 `runs/TIMELINE.md`；dev 集上的分数见 `docs/dev_results.md`。

## 怎么跑

主流程只用 Python 标准库，不用装依赖（`harness/card_model.py` 和 `harness/gate.py` 另需 numpy）。

    python -m harness.run --predictor rubric --prompt rubric_v2 --model claude-opus-4-8 --limit 20

- `--limit 20` 是每折只跑 20 条的快速检查，去掉就是完整运行。其他 task 的命令在 `runs/best/README.md`，全部参数见 `python -m harness.run --help`。
- 模型名不带 `/` 的走本机的 Claude Code（要先装好并登录，用订阅额度）；带 `/` 的走 OpenRouter，key 写在根目录 `.env` 里：`OPENROUTER_API_KEY=...`。
- `cache/` 不进 git，所以拿到代码后重跑会重新调用模型。只想看结果的话，直接看 `runs/best/` 里的 `report.txt` 和 `predictions.jsonl`。
