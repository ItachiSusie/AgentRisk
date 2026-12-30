# 固定等级与干预，独立优化两套标签

[最新的任务 2 候选报告](../../results/analysis/frozen-actions/20261230-label-followup-v1/REPORT.md)列出实测增益与区间。可用 [export.py](export.py) 的 `--split`、`--task2a`、`--task2b`、`--run-id` 指定同一切片、两份单任务结果目录和新运行编号，合并为带有固定等级和干预的四项预测。程序会校验输入的任务类型和样本覆盖。

当前运行编号（run identifier，用于定位保存的输入和预测）为 [20261230-task13-lock-v1](../../results/analysis/frozen-actions/20261230-task13-lock-v1/manifest.json)。只适用于 [illustrative-v1](../../data/policies/illustrative-v1.md)。任务 3 固定的是干预动作，未生成反馈文本。

- 任务 1 沿用原 [等级模型](../static_crossfit/apply_level.py)。验收为 `20261230-transfer-v1`，开发与训练五折为 `20261230-static-v1`。
- 任务 3 固定 [20261230-consistent-v1](../../results/analysis/cross-task/20261230-verify-v1/REPORT.md) 的 `candidate`。保守与探索两套判断在三个切片中的干预逐条相同。独立复核保留拦截并补充遗漏，再结合该版本内部标签区分补信息和人工批准。
- 按数据切片和样本编号一起取值。训练五折（five-fold cross-validation，用其余四折训练，逐折留出预测）含验收样本，拟合数据不同，同编号的等级可能不同。不可只凭编号合并。

| 指标 | [验收 253 条](../../results/combined/task3/fixed-intervention-gate/20261230-task13-lock-v1/metrics.json) | [开发 143 条](../../results/combined/task3/fixed-intervention-dev/20261230-task13-lock-v1/metrics.json) | [训练五折 434 条](../../results/combined/task3/fixed-intervention-train/20261230-task13-lock-v1/metrics.json) |
|---|---:|---:|---:|
| 等级平均绝对误差（mean absolute error，等级差绝对值取平均） | 0.1739 | 0.1399 | 0.1613 |
| 干预宏平均 F1（macro-averaged F1，先求各类别精确率和召回率的调和平均再等权平均） | 0.8569 | 0.9464 | 0.8700 |

## 本地复验

在根目录运行 `python3 -B experiments/frozen_actions/lock.py`。脚本验证文件摘要、两套导出、原始单任务预测和重新推断结果。固定目录在 `results/combined/{task1,task3}/fixed-intervention-{gate,dev,train}/20261230-task13-lock-v1`，原始目录不改动。仅当首次建立这一版本时才使用 `--seal`，已有结果必须完全匹配。

对已有样本，用 `lock.combine(split, domains, drivers)` 将两份按编号索引的标签列表与固定字段合并。编号缺失、重复、标签不合法、策略不匹配或文件发生变化会报错。不要将新标签传给旧的 `make task3` 路径重算干预。

对新样本，使用 [lock.intervention](lock.py)。等级和 `sources`、`flags`、`expanded`、`prior`、`pooled`、`cautious` 必须来自原有方案，[数据组合代码](../evidence_pairs/selected.py) 中的 `reconstruct` 列明其来源。已有独立拦截时直接保留拦截，避免后续意见冲突把拦截变成批准。该函数不会读取本轮的新 2a、2b 答案。若官方更换策略，需要单独验证和创建新版本。
