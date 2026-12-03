# 各 task 目前最优的提示词

"最优"指实际跑出来分数最好：在训练集 5 折交叉验证（train-CV）上用官方指标比较，不看 dev。模型都是 claude-opus-4-8。对应的运行保存在 `runs/best/`。更新日期：2026-12-03。

| Task | 最优提示词 | 用法 | train-CV 分数 |
|---|---|---|---|
| 1 风险等级 | `task1/rubric_v2.md` | 每例问 5 次取中位数 | MAE 0.1772（越低越好） |
| 2a 危害领域 | `task2a/domains_v4.md` | 加 TF-IDF 检索的 10 个已标注案例（`domains_v4@tfidf-k10`） | Mean Jaccard 0.9061 |
| 2b 风险驱动因素 | `task2b/drivers_v2.md` | 加 TF-IDF 检索的 10 个已标注案例（`drivers_v2@tfidf-k10`） | Mean Jaccard 0.8348 |
| 3 干预决策 | `task3/facts_v1.md` | 加 TF-IDF 检索的 10 个已标注案例（`facts_v1@tfidf-k10`） | Macro-F1 0.8327 |
| 3 监控反馈文本 | `task3/feedback_v2.md` | 接在 `facts_v1` 的决策后面写反馈 | 自建评审 4.52 / 5 |
