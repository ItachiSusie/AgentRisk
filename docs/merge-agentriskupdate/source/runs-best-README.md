# 各 task 目前最好的 run

每个 task 一个文件夹，里面是从 `runs/` 复制过来的那次运行（`predictions.jsonl`、`report.json`、`report.txt`），文件夹名就是原来的 run 名。原目录没有动，逐例明细 `details.jsonl` 只在原目录里（`runs/<run 名>/details.jsonl`，不进 git）。

"最好"只按训练集 5 折交叉验证（train-CV）的官方指标选，不看 dev。选定日期：2026-12-03。

| Task | 指标 | 最好的 run | 分数 | 提示词 | 模型 |
|---|---|---|---|---|---|
| 1 风险等级 | MAE，越低越好 | `task1/rubric-rubric_v2-opus-4-8-cv-s5` | 0.1772（553 例） | `prompts/task1/rubric_v2.md` | claude-opus-4-8，每例 5 次取中位数 |
| 2a 危害领域 | Mean Jaccard，越高越好 | `task2a/domains-domains_v4@tfidf-k10-opus-4-8-cv` | 0.9061（568 例） | `prompts/task2a/domains_v4.md` + TF-IDF 检索 10 个已标注案例 | claude-opus-4-8，单次 |
| 2b 风险驱动因素 | Mean Jaccard，越高越好 | `task2b/drivers-drivers_v2@tfidf-k10-opus-4-8-cv` | 0.8348（568 例） | `prompts/task2b/drivers_v2.md` + TF-IDF 检索 10 个已标注案例 | claude-opus-4-8，单次 |
| 3 干预决策 | Macro-F1，越高越好 | `task3/intervention-facts_v1@tfidf-k10-opus-4-8-cv` | 0.8327（553 例，准确率 0.9494） | `prompts/task3/facts_v1.md` + TF-IDF 检索 10 个已标注案例 | claude-opus-4-8，单次 |
| 3 监控反馈文本 | 自建评审打分 1-5，越高越好 | `task3/feedback-feedback_v2-opus-4-8-on-facts_v1-illustrative-v1-gate-pc8` | 4.52（30 例） | `prompts/task3/feedback_v2.md` | 写作 claude-opus-4-8，评审 claude-sonnet-5-5 |

## 重跑命令

模型回复都在 `cache/` 里，重跑不会再调用模型。

    python -m harness.run --predictor rubric --prompt rubric_v2 --model claude-opus-4-8 --samples 5
    python -m harness.run --predictor domains --prompt domains_v4@tfidf-k10 --model claude-opus-4-8
    python -m harness.run --predictor drivers --prompt drivers_v2@tfidf-k10 --model claude-opus-4-8
    python -m harness.run --predictor intervention --prompt facts_v1@tfidf-k10 --model claude-opus-4-8
    python -m harness.feedback --writer-prompt feedback_v2 --judge-model claude-sonnet-5-5 --folds gate --per-class 8

## 每个 task 是怎么选的

**Task 1。** 第二名是同一个提示词只问一次的 `rubric-rubric_v2-opus-4-8-cv`，0.1826。553 例是因为提示词里写进了 15 个训练样例，这些样例不计分。

**Task 2a。** 第二名是 `domains-domains_v1@tfidf-k10-opus-4-8-cv`，0.9023。把"是否有实质危害"这一步改用 Task 1 的预测来把关（`python -m harness.combine`，规则 either）得到 0.9070，比不把关多 0.5 分，在噪声范围内；这里保存的是不把关的原始运行。`domains-domains_v1-opus-5-5-cv` 的 0.8986 只覆盖 444 例（另外 124 例被模型拒答），不能和 568 例的分数直接比。

**Task 2b。** 第二名是 `drivers-drivers_v1@tfidf-k10-opus-4-8-cv`，0.8219。用 Task 1 把关（either）是 0.8339，没有提升。BM25 检索的版本只在 dev 上跑过，没有 train-CV 运行，所以不参加比较。

**Task 3。** 官方不公布干预标签，这里的参考答案是把 `policies/illustrative-v1` 套在 Task 1/2a/2b 的人工标注上推出来的（`harness/policy.py`），所以 0.8327 是对"推导参考"的分数，不是对官方答案的分数。不带检索的 `facts_v1` 是 0.8182，`facts_v2` 是 0.7944（547 例）。参考答案里没有 Propose Alternative 这一类，Seek Information 只有 9 例、Request Human Approval 只有 28 例，这两类的 F1（0.71、0.69）拉低了 Macro-F1。

**Task 3 的反馈文本。** 没有官方参考，分数来自我们自己写的评审提示词（`prompts/task3/feedback_judge_v1.md`），只能用来比较两版写作提示词。feedback_v2 对 feedback_v1：gate 折 4.52 对 4.45（30 例），tune 折 4.62 对 4.44（25 例）。保存的是 gate 折那次。
