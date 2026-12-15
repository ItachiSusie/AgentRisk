# Task 3：组合结果总表

Task 3 的预测 = policy 套在 Task 1 / 2a / 2b 的预测上，程序推导，不调模型、不花 token。
每做一个 Task 1 / 2a / 2b 的 dev 运行，都可以免费得到一行。
本文件由 `python -m harness.task3_combine` 生成，不要手改。

命令：

```bash
.venv/bin/python -m harness.task3_combine --task1 <run> --task2a <run> --task2b <run>
.venv/bin/python -m harness.task3_combine --task2b <新 run>   # 另外两项取 results/BEST.json
```

默认组合取 `results/BEST.json` 的 `dev`，即每个子任务 dev 上最好的运行。那是在上百个候选里挑出来的，属选择后的乐观上界；`--combo traincv` 是 train-CV 事先选定的那一组，两个数一起看（见 `harness/best.py` 的说明）。

| run_id | policy | Task 1 | Task 2a | Task 2b | Macro-F1↑ | accuracy | n | 判错 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [`20261216-062211`](combined/task3/combo-illustrative-v1-rubric-v2zs+domains-v4+drivers-v2-01411597/20261216-062211/report.md) | illustrative-v1 | claude-opus-4-8<br>`few-shot-bm25-k20-rubric-v2zs`<br>MAE 0.1538 | deepseek-v4.1-flash-1017-openrouter<br>`few-shot-tfidf-k10-domains-v4-sevgate-either`<br>Jaccard 0.9149 | claude-opus-4-8<br>`few-shot-bm25-k10-drivers-v2`<br>Jaccard 0.8357 | 0.8218 | 0.9371 | 143 | 9 |
| [`20261216-062211`](combined/task3/combo-illustrative-v1-zs-rubric-v2-s5+fs-tfidf-k10-domains-v4-sg-either+fs-tfidf-k10-drivers-v2/20261216-062211/report.md) | illustrative-v1 | claude-opus-4-8<br>`zero-shot-rubric-v2-samples5`<br>MAE 0.1678 | claude-opus-4-8<br>`few-shot-tfidf-k10-domains-v4-sevgate-either`<br>Jaccard 0.8974 | claude-opus-4-8<br>`few-shot-tfidf-k10-drivers-v2`<br>Jaccard 0.8322 | 0.8820 | 0.9510 | 143 | 7 |

每个运行目录里：`report.md`（表 A 和表 B）、`attribution.csv`（逐条归因）、
`predictions.jsonl`（就是 Codabench 的提交格式）、`sources.json`、`combine.json`。
