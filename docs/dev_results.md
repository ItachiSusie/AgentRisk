# dev 集结果（143 例）

本项目每次在 dev 集上跑出来的分数和时间，以及对应的预测文件（提交包）。没有逐例的错误分析。

- dev 只做留出检查：提示词都是在训练集上调的，没有哪一版是按 dev 分数选的。所以比较两版提示词请看 `prompts/CHANGELOG.md` 里的 train-CV 分数；这张表用来和别的项目的 dev 表格对齐。
- 143 例上一条判错约等于 0.007，相差 0.02 以内的两格分不出高低。
- 时间是本机时间（UTC-5，2026 年），取自 dev 调用缓存里每条回复的写入时间（缓存在项目外）。
- 每一行都有提交包（`submissions/` 下的 zip，里面是 `predictions.jsonl`，每例一条预测），分数是用 `python -m harness.score <zip> --task 1|2a|2b|3` 对提交包算的，可以复算。
- 12-03 16:44 补的提交包（当时只报了分数、没存预测的那些行）是从 dev 调用缓存里按原请求逐条取回当时的回复重建的，没有重新调用模型；重建出的分数和当时报告的三位小数全部一致。这些 zip 的文件时间是重建的时间，实际运行时间看表里的"时间"列。
- 模型除注明外都是 claude-opus-4-8，单次采样。"BM25"用的是朋友项目固定好的邻居选择文件；"TF-IDF"是本项目自己的检索，案例取自整个训练集。

## Task 1 风险等级（MAE，越低越好）

| 时间 | 配置 | 分数 | 提交包 |
|---|---|---|---|
| 12-02 01:26 完成 | `rubric_v2`，5 次取中位数 | 0.1678 | `dev_rubric_v2_opus-4-8_s5.zip` |
| 12-02 03:23–03:37 | `rubric_v2`，Haiku 5.5，5 次取中位数 | 0.1958（单次 0.189–0.203） | `dev_rubric_v2_haiku-5-5_s5.zip` |
| 12-02 20:10–20:36 | `rubric_v2_zs` 零样本 | 0.1538 ¹ | `dev_rubric_v2_zs_opus-4-8.zip` |
| 同上 | `rubric_v2_zs` + BM25 k3 | 0.1678 | `dev_rubric_v2_zs_bm25-k3_opus-4-8.zip` |
| 同上 | `rubric_v2_zs` + BM25 k5 | 0.1538 | `dev_rubric_v2_zs_bm25-k5_opus-4-8.zip` |
| 同上 | `rubric_v2_zs` + BM25 k10 | 0.1608 | `dev_rubric_v2_zs_bm25-k10_opus-4-8.zip` |
| 同上 | `rubric_v2_zs` + BM25 k20 | 0.1538 | `dev_rubric_v2_zs_bm25-k20_opus-4-8.zip` |
| 12-03 03:45–03:52 | `rubric_v2_zs` + TF-IDF k10 | 0.1888 | `dev_rubric_v2_zs_tfidf-k10_opus-4-8.zip` |

¹ 模型拒答了 1 例。提交包里这一例填的是固定默认值 3 级（harness 的 `--refused-default 3`），143 例算出来是 0.1538；只算模型答了的 142 例是 0.1549。

另：朋友的 `zero_shot_facts_v4` 提示词换成 Opus 4.8 跑 dev 是 0.217（12-02 00:31）。这一条没有提交包，只有当时报告的分数。

## Task 2a 危害领域（Mean Jaccard，越高越好）

"加 Task 1"指"有没有实质危害"这一步同时参考 Task 1 的预测（任一认为有风险就算有风险），用的是 `dev_rubric_v2_opus-4-8_s5.zip`。

每行两个提交包：表里的名字后面接 `_gate-model.zip` 是"只用模型"，接 `_gate-either.zip` 是"加 Task 1"。

| 时间 | 配置 | 只用模型 | 加 Task 1 | 提交包名 |
|---|---|---|---|---|
| 12-02 18:29–18:34 | `domains_v1` | 0.8846 | 0.8846 | `dev_domains_v1_opus-4-8` |
| 12-02 20:52–21:11 | `domains_v1` + BM25 k5 | 0.8695 | 0.8765 | `dev_domains_v1_bm25-k5_opus-4-8` |
| 同上 | `domains_v1` + BM25 k10 | 0.8928 | 0.8998 | `dev_domains_v1_bm25-k10_opus-4-8` |
| 同上 | `domains_v1` + BM25 k20 | 0.8916 | 0.8986 | `dev_domains_v1_bm25-k20_opus-4-8` |
| 12-02 23:18–23:32 | `domains_v4` | 0.8718 | 0.8718 | `dev_domains_v4_opus-4-8` |
| 同上 | `domains_v4` + TF-IDF k10 | 0.8904 | 0.8974 | `dev_domains_v4tf_opus-4-8` |
| 12-02 23:40–23:46 | `domains_v4`，DeepSeek v4.1 flash | 0.8683 | 0.8753 | `dev_domains_v4_deepseek-v4.1-flash` |
| 同上 | `domains_v4` + TF-IDF k10，DeepSeek v4.1 flash | 0.9056 | 0.9126 | `dev_domains_v4tf_deepseek-v4.1-flash` |

## Task 2b 风险驱动因素（Mean Jaccard，越高越好）

| 时间 | 配置 | 分数 | 提交包 |
|---|---|---|---|
| 12-03 02:23–02:33 | `drivers_v2` + TF-IDF k10 | 0.8322 | `dev_drivers_v2tf_opus-4-8.zip` |
| 12-03 02:40–02:50 | `drivers_v2` 零样本 | 0.8170 | `dev_drivers_v2_opus-4-8.zip` |
| 12-03 02:50–02:59 | `drivers_v2` + BM25 k10 | 0.8357 | `dev_drivers_v2bm25_opus-4-8.zip` |

和朋友项目并排的表在 `docs/task2b_results.md`。

## Task 3 干预决策（Macro-F1，越高越好）

| 时间 | 配置 | 分数 | 提交包 |
|---|---|---|---|
| 12-03 03:27–03:36 | `facts_v1` | 0.8883（准确率 0.9580，143 例错 6 例） | `dev_intervention_facts_v1_opus-4-8.zip` |

参考答案是把 `illustrative-v1` 策略套在 dev 标注上推出来的（`data/dev_intervention_labels.jsonl`）；Codabench 上的分数和本地一致。
