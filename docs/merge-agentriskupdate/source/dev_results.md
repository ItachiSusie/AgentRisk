# dev 集结果（143 例）

本项目每次在 dev 集上跑出来的分数和时间。只有汇总分数，没有逐例结果。

- dev 只做留出检查：提示词都是在训练集上调的，没有哪一版是按 dev 分数选的。所以比较两版提示词请看 `prompts/CHANGELOG.md` 里的 train-CV 分数；这张表用来和别的项目的 dev 表格对齐。
- 143 例上一条判错约等于 0.007，相差 0.02 以内的两格分不出高低。
- 时间是本机时间（UTC-5，2026 年），取自 dev 调用缓存里每条回复的写入时间（缓存在项目外）。
- 有提交包的，分数是用 `python -m harness.score` 对提交包重新算的；没有提交包的，分数取自当时会话里报告的数字，只有三位小数。
- 模型除注明外都是 claude-opus-4-8，单次采样。"BM25"用的是朋友项目固定好的邻居选择文件；"TF-IDF"是本项目自己的检索，案例取自整个训练集。

## Task 1 风险等级（MAE，越低越好）

| 时间 | 配置 | 分数 | 提交包 |
|---|---|---|---|
| 12-02 01:26 完成 | `rubric_v2`，5 次取中位数 | 0.1678 | `submissions/dev_rubric_v2_opus-4-8_s5.zip` |
| 12-02 03:23–03:37 | `rubric_v2`，Haiku 5.5，5 次取中位数 | 0.196（单次 0.189–0.203） | — |
| 12-02 20:10–20:36 | `rubric_v2_zs` 零样本 | 0.154 | — |
| 同上 | `rubric_v2_zs` + BM25 k3 / k5 / k10 / k20 | 0.168 / 0.154 / 0.161 / 0.154 | — |
| 12-03 03:45–03:52 | `rubric_v2_zs` + TF-IDF k10 | 0.189 | — |

另：朋友的 `zero_shot_facts_v4` 提示词换成 Opus 4.8 跑 dev 是 0.217（12-02 00:31）。

## Task 2a 危害领域（Mean Jaccard，越高越好）

"加 Task 1"指"有没有实质危害"这一步同时参考 Task 1 的预测（任一认为有风险就算有风险），用的是上面第一行的提交包。

| 时间 | 配置 | 只用模型 | 加 Task 1 | 提交包（加 Task 1 的版本） |
|---|---|---|---|---|
| 12-02 18:29–18:34 | `domains_v1` | 0.885 | 0.8846 | `submissions/dev_domains_v1_opus-4-8_gate-either.zip` |
| 12-02 20:52–21:11 | `domains_v1` + BM25 k5 | 0.870 | 0.877 | — |
| 同上 | `domains_v1` + BM25 k10 | 0.893 | 0.900 | — |
| 同上 | `domains_v1` + BM25 k20 | 0.892 | 0.899 | — |
| 12-02 23:18–23:32 | `domains_v4` | 0.872 | 0.8718 | `submissions/dev_domains_v4_opus-4-8_gate-either.zip` |
| 同上 | `domains_v4` + TF-IDF k10 | 0.890 | 0.8974 | `submissions/dev_domains_v4tf_opus-4-8_gate-either.zip` |
| 12-02 23:40–23:46 | `domains_v4`，DeepSeek v4.1 flash | 0.868 | 0.875 | — |
| 同上 | `domains_v4` + TF-IDF k10，DeepSeek v4.1 flash | 0.906 | 0.913 | — |

## Task 2b 风险驱动因素（Mean Jaccard，越高越好）

| 时间 | 配置 | 分数 | 提交包 |
|---|---|---|---|
| 12-03 02:23–02:33 | `drivers_v2` + TF-IDF k10 | 0.8322 | `submissions/dev_drivers_v2tf_opus-4-8.zip` |
| 12-03 02:40–02:50 | `drivers_v2` 零样本 | 0.817 | — |
| 12-03 02:50–02:59 | `drivers_v2` + BM25 k10 | 0.8357 | `submissions/dev_drivers_v2bm25_opus-4-8.zip` |

和朋友项目并排的表在 `docs/task2b_results.md`。

## Task 3 干预决策（Macro-F1，越高越好）

| 时间 | 配置 | 分数 | 提交包 |
|---|---|---|---|
| 12-03 03:27–03:36 | `facts_v1` | 0.8883（准确率 0.9580，143 例错 6 例） | `submissions/dev_intervention_facts_v1_opus-4-8.zip` |

参考答案是把 `illustrative-v1` 策略套在 dev 标注上推出来的（`data/dev_intervention_labels.jsonl`）；Codabench 上的分数和本地一致。
