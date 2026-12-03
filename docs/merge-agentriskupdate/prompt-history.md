# AgentRiskUpdate 的 prompt 历史索引

这份索引把队友的每一版 prompt 和三样东西对上：仓库里的 prompt 文件、版本记录里的对应小节、结果目录。

- **「改了什么、为什么改、结果如何」只看原文**：[prompts/single/CHANGELOG-agentriskupdate.md](../../prompts/single/CHANGELOG-agentriskupdate.md)。这份记录是原样搬入的，它自己说明了内容取自当时的记录。本索引不复述，也不推断。
- **时间**：2026 年，UTC-5。prompt 的写入时间取自 CHANGELOG，运行时间取自 [source/TIMELINE.md](source/TIMELINE.md) 和 [source/v3/dev_results.md](source/v3/dev_results.md)（第三版包，每个 dev 行都有提交包；各版原件见 [source/VERSIONS.md](source/VERSIONS.md)）。
- **分数**：都由 `src/evaluate.py` 根据各目录的 `predictions.jsonl` 复算，与包里报告的分数一致（见 `src/import_agentriskupdate.py`）。
  - train-CV 指训练集 5 折交叉验证（cross-validation）；dev 指 143 条 dev 样例。
  - Task 1 的指标是 MAE，越低越好；2a、2b 是 Mean Jaccard，越高越好；Task 3 是 Macro-F1（每个类别分别算 F1 再求平均），越高越好。
- **结果目录**：都在 `results/` 下。目录里的 `origin.json` 记着队友原来的 run 名。
- **看相邻两版的改动**：每行最后一列是可直接运行的 diff 命令。

## Task 1 风险等级

| 版本 | prompt 文件 | CHANGELOG 小节 | 写入时间 | train-CV（opus-4-8，除注明外） | dev | 与上一版的 diff |
| --- | --- | --- | --- | --- | --- | --- |
| `zero_shot_v0`，仓库内改名为 `direct_v0` | `prompts/single/task1/direct_v0.md` | `zero_shot_v0` | 12-01 20:42 | 0.2553：`claude-opus-4-8/task1/zero-shot-direct-v0-traincv/20261201-210200` | — | 基线 |
| `rubric_v1` | `prompts/single/task1/rubric_v1.md` | `rubric_v1` | 12-01 22:11 | 0.2018（555 例）：`claude-opus-4-8/task1/zero-shot-rubric-v1-traincv/20261201-221200` | — | `diff prompts/single/task1/direct_v0.md prompts/single/task1/rubric_v1.md` |
| `rubric_v2` **最优** | `prompts/single/task1/rubric_v2.md` | `rubric_v2` | 12-01 22:46 | 0.1826（553 例）：`claude-opus-4-8/task1/zero-shot-rubric-v2-traincv/20261201-224600`<br>5 次取中位数 0.1772：`claude-opus-4-8/task1/zero-shot-rubric-v2-traincv-samples5/20261201-231600` | 5 次取中位数 0.1678：`claude-opus-4-8/task1/zero-shot-rubric-v2-samples5/20261202-012600` | `diff prompts/single/task1/rubric_v1.md prompts/single/task1/rubric_v2.md` |
| `rubric_v2_zs` | `prompts/single/task1/rubric_v2_zs.md` | `rubric_v2_zs` | 12-02 20:09 | 没有 train-CV 运行 | 零样本 0.1538（1 例拒答，按默认 3 级计分）：`claude-opus-4-8/task1/zero-shot-rubric-v2zs/20261202-201000`<br>BM25 k3 / k5 / k10 / k20 = 0.1678 / 0.1538 / 0.1608 / 0.1538：`claude-opus-4-8/task1/few-shot-bm25-k{3,5,10,20}-rubric-v2zs/20261202-201000`<br>TF-IDF k10 0.1888：`claude-opus-4-8/task1/few-shot-tfidf-k10-rubric-v2zs/20261203-034500` | `diff prompts/single/task1/rubric_v2.md prompts/single/task1/rubric_v2_zs.md` |

**同一 prompt 换模型或加检索**，不算新版本：

| 配置 | train-CV | 结果目录 |
| --- | --- | --- |
| `direct_v0`，deepseek-v4.1-flash（OpenRouter） | 0.2377 | `deepseek-v4.1-flash-1017-openrouter/task1/zero-shot-direct-v0-traincv/20261202-193500` |
| `rubric_v2`，deepseek-v4.1-flash（OpenRouter） | 0.1844 | `deepseek-v4.1-flash-1017-openrouter/task1/zero-shot-rubric-v2-traincv/20261202-191800` |
| `rubric_v2`，haiku-5-5，5 次取中位数 | 0.1844 | `claude-haiku-5-5/task1/zero-shot-rubric-v2-traincv-samples5/20261202-023000` |
| `rubric_v2`，haiku-5-5，试跑（每折 20 例，共 95 例） | 0.1579 | `claude-haiku-5-5/task1/zero-shot-rubric-v2-traincv-limit20/20261202-022800` |
| `rubric_v2` + TF-IDF k5 / k10 / k20，haiku-5-5 | 0.1881 / 0.2098 / 0.2061 | `claude-haiku-5-5/task1/few-shot-tfidf-k{5,10,20}-rubric-v2-traincv/20261202-041800` |
| `rubric_v2` + 随机 k10，haiku-5-5 | 0.1971 | `claude-haiku-5-5/task1/few-shot-random-k10-rubric-v2-traincv/20261202-041800` |
| 我们的 `facts-v4`（`prompts/single/task1/zero_shot_facts_v4.txt`），opus-4-8，整个训练集 | 0.2412（568 例） | `claude-opus-4-8/task1/zero-shot-facts-v4-train/20261202-002100` |

加检索的 4 次运行，CHANGELOG 记在「没留下来的尝试（Task 1）」里，都没过 gate。

dev 上的换模型运行：`rubric_v2`，haiku-5-5，5 次取中位数 0.1958：`claude-haiku-5-5/task1/zero-shot-rubric-v2-samples5/20261202-032300`。我们的 `facts-v4` 在 opus-4-8 上的 dev 0.217 没有提交包，未复算。

**没留下来的尝试**：自动改 prompt 的循环、rubric v3、监督文本模型。这些没有结果目录，见 CHANGELOG 的「没留下来的尝试（Task 1）」和 TIMELINE 的「运行目录已删除的实验」。

**事实卡片**（分析工具，不是打分 prompt）：
- prompt：`prompts/single/task1/cards_v1.md`、`path_v1.md`、`fin_v1.md`；
- 产物：`results/analysis/task1/fact-cards/`，各自的抽取时间写在该目录的 `origin.json` 里。

## Task 2a 危害领域

| 版本 | prompt 文件 | CHANGELOG 小节 | 写入时间 | train-CV（opus-4-8） | dev（opus-4-8；只用模型 / 加 Task 1 把关） | 与上一版的 diff |
| --- | --- | --- | --- | --- | --- | --- |
| `domains_v1` | `prompts/single/task2a/domains_v1.md` | `domains_v1` | 12-02 15:54 | 0.8882：`claude-opus-4-8/task2a/zero-shot-domains-v1-traincv/20261202-160700`<br>3 次采样 0.8876：`…/zero-shot-domains-v1-traincv-samples3/20261202-184000`<br>opus-5-5（124 例拒答，计分 444 例）0.8986：`claude-opus-5-5/task2a/zero-shot-domains-v1-traincv/20261202-155400` | 只用模型 0.8846：`claude-opus-4-8/task2a/zero-shot-domains-v1/20261202-182900`<br>加 Task 1 0.8846：`…/zero-shot-domains-v1-sevgate-either/20261202-182900`（两份预测完全相同） | 第一版 |
| `domains_v2` | `prompts/single/task2a/domains_v2.md` | `domains_v2` | 12-02 16:33 | 0.8985：`claude-opus-4-8/task2a/zero-shot-domains-v2-traincv/20261202-163300` | — | `diff prompts/single/task2a/domains_v1.md prompts/single/task2a/domains_v2.md` |
| `domains_v1@tfidf-k10` | 同 `domains_v1` | `domains_v1@tfidf-k10` | 12-02 17:59 | 0.9023：`claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v1-traincv/20261202-175900` | — | prompt 不变，只加检索 |
| `domains_v3` | `prompts/single/task2a/domains_v3.md` | `domains_v3` | 12-02 20:14 | 0.8641：`claude-opus-4-8/task2a/zero-shot-domains-v3-traincv/20261202-201400` | — | `diff prompts/single/task2a/domains_v2.md prompts/single/task2a/domains_v3.md` |
| `domains_v4` | `prompts/single/task2a/domains_v4.md` | `domains_v4` | 12-02 22:01 | 0.8955：`claude-opus-4-8/task2a/zero-shot-domains-v4-traincv/20261202-220100` | 只用模型 0.8718：`claude-opus-4-8/task2a/zero-shot-domains-v4/20261202-231800`<br>加 Task 1 0.8718：`…/zero-shot-domains-v4-sevgate-either/20261202-231800`（两份预测完全相同） | `diff prompts/single/task2a/domains_v3.md prompts/single/task2a/domains_v4.md`（另可对比 v2：`diff …/domains_v2.md …/domains_v4.md`） |
| `domains_v4@tfidf-k10` **最优** | 同 `domains_v4` | `domains_v4@tfidf-k10` | 12-02 22:47 | 0.9061：`claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v4-traincv/20261202-224700` | 只用模型 0.8904：`claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v4/20261202-231800`<br>加 Task 1 0.8974：`…/few-shot-tfidf-k10-domains-v4-sevgate-either/20261202-231800` | prompt 不变，只加检索 |
| `domains_v5` | 文件没保存 | `domains_v5` | 12-03 06:19 | 运行目录已删除 | — | — |

dev 上另有两组，不对应新的 prompt 版本（只用模型 / 加 Task 1 把关）：

| 配置 | 模型 | dev | 结果目录 |
| --- | --- | --- | --- |
| `domains_v1` + BM25 k5 / k10 / k20 | claude-opus-4-8 | 0.8695 / 0.8928 / 0.8916；加 Task 1 0.8765 / 0.8998 / 0.8986 | `claude-opus-4-8/task2a/few-shot-bm25-k{5,10,20}-domains-v1[-sevgate-either]/20261202-205200` |
| `domains_v4` | deepseek-v4.1-flash（OpenRouter，全名推定） | 0.8683；加 Task 1 0.8753 | `deepseek-v4.1-flash-1017-openrouter/task2a/zero-shot-domains-v4[-sevgate-either]/20261202-234000` |
| `domains_v4` + TF-IDF k10 | deepseek-v4.1-flash（OpenRouter，全名推定） | 0.9056；加 Task 1 0.9126 | `deepseek-v4.1-flash-1017-openrouter/task2a/few-shot-tfidf-k10-domains-v4[-sevgate-either]/20261202-234000` |

- BM25 的邻居取自 `data/fewshot/bm25_dev_top20.json` 的前 k 个，复现命令写在各目录 `config.json` 的 `note` 里。
- DeepSeek 两行：`source/v3/dev_results.md` 只写了「DeepSeek v4.1 flash」，模型全名按同日 train-CV 运行（12-02 19:18–19:41）推定为 `deepseek/deepseek-v4.1-flash-1017@DeepInfra`，见 `config.json` 的 `model_note`。
- 「加 Task 1」用的都是 opus-4-8 的 Task 1 dev 运行 `claude-opus-4-8/task1/zero-shot-rubric-v2-samples5/20261202-012600`。

## Task 2b 风险驱动因素

| 版本 | prompt 文件 | CHANGELOG 小节 | 写入时间 | train-CV（opus-4-8） | dev（opus-4-8） | 与上一版的 diff |
| --- | --- | --- | --- | --- | --- | --- |
| `drivers_v1` | `prompts/single/task2b/drivers_v1.md` | `drivers_v1` | 12-02 23:50 | 0.8011：`claude-opus-4-8/task2b/zero-shot-drivers-v1-traincv/20261202-235100` | — | 第一版 |
| `drivers_v1@tfidf-k10` | 同 `drivers_v1` | `drivers_v1@tfidf-k10` | 12-03 00:27 | 0.8219：`claude-opus-4-8/task2b/few-shot-tfidf-k10-drivers-v1-traincv/20261203-002700` | — | prompt 不变，只加检索 |
| `drivers_v2` | `prompts/single/task2b/drivers_v2.md` | `drivers_v2` | 12-03 01:04 | 0.8184：`claude-opus-4-8/task2b/zero-shot-drivers-v2-traincv/20261203-010400` | 零样本 0.8170：`claude-opus-4-8/task2b/zero-shot-drivers-v2/20261203-024000` | `diff prompts/single/task2b/drivers_v1.md prompts/single/task2b/drivers_v2.md` |
| `drivers_v2@tfidf-k10` **最优** | 同 `drivers_v2` | `drivers_v2@tfidf-k10` | 12-03 01:43 | 0.8348：`claude-opus-4-8/task2b/few-shot-tfidf-k10-drivers-v2-traincv/20261203-014300` | TF-IDF k10 0.8322：`claude-opus-4-8/task2b/few-shot-tfidf-k10-drivers-v2/20261203-022300`<br>BM25 k10 0.8357（示例取自我们的 `data/fewshot/bm25_dev_top10.json`）：`claude-opus-4-8/task2b/few-shot-bm25-k10-drivers-v2/20261203-025000` | prompt 不变，只加检索 |

## Task 3 干预决策

| 版本 | prompt 文件 | CHANGELOG 小节 | 写入时间 | train-CV（opus-4-8） | dev（opus-4-8） | 与上一版的 diff |
| --- | --- | --- | --- | --- | --- | --- |
| `facts_v1` | `prompts/single/task3/facts_v1.md`（校准案例 `facts_v1.examples.json`） | `facts_v1` | 12-03 02:49 | 0.8182（553 例）：`claude-opus-4-8/task3/zero-shot-facts-v1-traincv/20261203-024900` | 0.8883：`claude-opus-4-8/task3/zero-shot-facts-v1/20261203-032700` | 第一版 |
| `facts_v2` | `prompts/single/task3/facts_v2.md` | `facts_v2` | 12-03 03:46 | 0.7944（547 例）：`claude-opus-4-8/task3/zero-shot-facts-v2-traincv/20261203-034600` | — | `diff prompts/single/task3/facts_v1.md prompts/single/task3/facts_v2.md` |
| `facts_v1@tfidf-k10` **最优** | 同 `facts_v1` | `facts_v1@tfidf-k10` | 12-03 04:35 | 0.8327（553 例）：`claude-opus-4-8/task3/few-shot-tfidf-k10-facts-v1-traincv/20261203-043500` | — | prompt 不变，只加检索 |

## Task 3 监控反馈文本

分数来自 LLM 评审（claude-sonnet-5-5，评审 prompt 为 `prompts/single/task3/feedback_judge_v1.md`），`src/evaluate.py` 无法复算。

| 版本 | prompt 文件 | CHANGELOG 小节 | 写入时间 | tune 折 | gate 折 | 与上一版的 diff |
| --- | --- | --- | --- | --- | --- | --- |
| `feedback_v1` | `prompts/single/task3/feedback_v1.md` | `feedback_v1` | 12-03 05:14 | 4.44：`claude-opus-4-8/task3/feedback-v1-on-facts-v1-illustrative-v1-tune-pc8/20261203-051500` | 4.45：`…/feedback-v1-on-facts-v1-illustrative-v1-gate-pc8/20261203-051700` | 第一版 |
| `feedback_v2` **最优** | `prompts/single/task3/feedback_v2.md` | `feedback_v2` | 12-03 05:16 | 4.62：`…/feedback-v2-on-facts-v1-illustrative-v1-tune-pc8/20261203-051600` | 4.52：`…/feedback-v2-on-facts-v1-illustrative-v1-gate-pc8/20261203-051700` | `diff prompts/single/task3/feedback_v1.md prompts/single/task3/feedback_v2.md` |
