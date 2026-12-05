# 实验运行时间表

每次运行实际是什么时候跑的。压缩包和 git 都不保留文件时间，所以单独记在这里。

- 时间是本机时间（UTC-5，2026 年），精确到分钟。
- **来源**：模型调用缓存 `cache/` 里每条回复的写入时间。一次运行的"开始"是它第一条回复落盘的时间，"结束"是最后一条。共 27,617 条调用，按提示词和模型归到各次运行。
- 分数是 train-CV 的官方指标，和各目录里的 `report.json` 一致。
- 表里没有 dev 集的运行：dev 的时间、分数和提交包见 `docs/dev_results.md`。

## 打分运行

按开始时间排序。"运行目录"都在 `runs/` 下。

| 开始 | 结束 | 运行目录 | 模型 | 例数 | 分数 |
|---|---|---|---|---|---|
| 12-01 21:02 | 12-01 21:19 | `zero_shot-zero_shot_v0-opus-4-8-cv` | opus-4-8 | 568 | MAE 0.2553 |
| 12-01 22:12 | 12-01 22:40 | `rubric-rubric_v1-opus-4-8-cv` | opus-4-8 | 555 | MAE 0.2018 |
| 12-01 22:46 | 12-01 23:12 | `rubric-rubric_v2-opus-4-8-cv` | opus-4-8 | 553 | MAE 0.1826 |
| 12-01 23:16 | 12-02 00:24 | `rubric-rubric_v2-opus-4-8-cv-s5`（补第 2-5 次采样，第 1 次用上一行的） | opus-4-8 | 553 | MAE 0.1772 |
| 12-02 00:21 | 12-02 00:31 | `external-zero_shot_facts_v4-opus-4-8-train`（朋友的提示词）¹ | opus-4-8 | 568 | MAE 0.2412 |
| 12-02 02:28 | 12-02 02:30 | `haiku-5-5-rubric_v2-pilot` | haiku-5-5 | 95 | MAE 0.1579 |
| 12-02 02:30 | 12-02 02:58 | `rubric-rubric_v2-haiku-5-5-cv-s5` | haiku-5-5 | 553 | MAE 0.1844 |
| 12-02 04:18 | 12-02 04:46 | `retr-rubric_v2-tfidf-k5-haiku-5-5-cv`² | haiku-5-5 | 553 | MAE 0.1881 |
| 12-02 04:18 | 12-02 04:46 | `retr-rubric_v2-tfidf-k10-haiku-5-5-cv`² | haiku-5-5 | 553 | MAE 0.2098 |
| 12-02 04:18 | 12-02 04:46 | `retr-rubric_v2-tfidf-k20-haiku-5-5-cv`² | haiku-5-5 | 553 | MAE 0.2061 |
| 12-02 04:18 | 12-02 04:46 | `retr-rubric_v2-random-k10-haiku-5-5-cv`² | haiku-5-5 | 553 | MAE 0.1971 |
| 12-02 15:54 | 12-02 16:07 | `domains-domains_v1-opus-5-5-cv`（拒答 124 例） | opus-5-5 | 444 | Jaccard 0.8986 |
| 12-02 16:07 | 12-02 16:32 | `domains-domains_v1-opus-4-8-cv` | opus-4-8 | 568 | Jaccard 0.8882 |
| 12-02 16:33 | 12-02 16:58 | `domains-domains_v2-opus-4-8-cv` | opus-4-8 | 568 | Jaccard 0.8985 |
| 12-02 17:59 | 12-02 18:23 | `domains-domains_v1@tfidf-k10-opus-4-8-cv` | opus-4-8 | 568 | Jaccard 0.9023 |
| 12-02 18:40 | 12-02 19:37 | `domains-domains_v1-opus-4-8-cv-s3`（补第 2-3 次采样） | opus-4-8 | 568 | Jaccard 0.8876 |
| 12-02 19:18 | 12-02 19:35 | `rubric-rubric_v2-deepseek-v4.1-flash-1017-DeepInfra-cv` | deepseek-v4.1-flash | 553 | MAE 0.1844 |
| 12-02 19:35 | 12-02 19:41 | `zero_shot-zero_shot_v0-deepseek-v4.1-flash-1017-DeepInfra-cv` | deepseek-v4.1-flash | 568 | MAE 0.2377 |
| 12-02 20:14 | 12-02 20:36 | `domains-domains_v3-opus-4-8-cv` | opus-4-8 | 568 | Jaccard 0.8641 |
| 12-02 22:01 | 12-02 22:26 | `domains-domains_v4-opus-4-8-cv` | opus-4-8 | 568 | Jaccard 0.8955 |
| 12-02 22:47 | 12-02 23:12 | `domains-domains_v4@tfidf-k10-opus-4-8-cv` | opus-4-8 | 568 | Jaccard 0.9061 |
| 12-02 23:51 | 12-03 00:22 | `drivers-drivers_v1-opus-4-8-cv` | opus-4-8 | 568 | Jaccard 0.8011 |
| 12-03 00:27 | 12-03 01:00 | `drivers-drivers_v1@tfidf-k10-opus-4-8-cv` | opus-4-8 | 568 | Jaccard 0.8219 |
| 12-03 01:04 | 12-03 01:41 | `drivers-drivers_v2-opus-4-8-cv` | opus-4-8 | 568 | Jaccard 0.8184 |
| 12-03 01:43 | 12-03 02:21 | `drivers-drivers_v2@tfidf-k10-opus-4-8-cv` | opus-4-8 | 568 | Jaccard 0.8348 |
| 12-03 02:49 | 12-03 03:24 | `intervention-facts_v1-opus-4-8-cv` | opus-4-8 | 553 | Macro-F1 0.8182 |
| 12-03 03:46 | 12-03 04:24 | `intervention-facts_v2-opus-4-8-cv` | opus-4-8 | 547 | Macro-F1 0.7944 |
| 12-03 04:35 | 12-03 05:08 | `intervention-facts_v1@tfidf-k10-opus-4-8-cv` | opus-4-8 | 553 | Macro-F1 0.8327 |
| 12-03 05:15 | 12-03 05:16 | `feedback-feedback_v1-…-tune-pc8` | 写作 opus-4-8，评审 sonnet-5-5 | 25 | 评审 4.44 |
| 12-03 05:16 | 12-03 05:17 | `feedback-feedback_v2-…-tune-pc8` | 同上 | 25 | 评审 4.62 |
| 12-03 05:17 | 12-03 05:18 | `feedback-feedback_v1-…-gate-pc8` | 同上 | 30 | 评审 4.45 |
| 12-03 05:17 | 12-03 05:19 | `feedback-feedback_v2-…-gate-pc8` | 同上 | 30 | 评审 4.52 |

¹ 这次运行的缓存不在本项目里，时间取自当时的会话记录（命令启动和报告结果的时间）。

² 这四次是同时跑的，缓存里分不开，给的是四次合起来的起止时间。

## 运行目录已删除的实验

这些实验没有保留下来（见 `prompts/CHANGELOG.md`），目录已从仓库删除，时间仍可从缓存查到。

| 开始 | 结束 | 实验 | 模型 |
|---|---|---|---|
| 12-02 01:49 | 12-02 02:23 | 自动改提示词的循环，2 轮 | opus-4-8 |
| 12-02 03:03 | 12-02 03:54 | 自动改提示词的循环，4 轮 | haiku-5-5 |
| 12-02 05:50 | 12-02 05:57 | rubric v3 判定标准，只跑 gate 折（331 例） | opus-4-8、haiku-5-5 |
| 12-03 06:20 | 12-03 06:47 | `domains_v5@tfidf-k10` | opus-4-8 |

## 不是打分的模型调用

| 开始 | 结束 | 做什么 | 例数 |
|---|---|---|---|
| 12-01 21:29 | 12-01 22:00 | 用 `cards_v1` 抽事实卡片 | 568 |
| 12-02 00:50 | 12-02 01:08 | 用 `path_v1` 抽"动作到损害的路径"卡片 | 568 |
| 12-02 04:21 | 12-02 04:29 | 用 `fin_v1` 抽财务类卡片 | 80 |
