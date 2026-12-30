# 按领域区分上调和下调，在验收集上失效

运行编号（run identifier，定位实验及其预测文件）为 `20261230-boundary-pairs-v1`。**保留 [20261230-boundary-lock-v1](../../frozen-actions/20261230-boundary-lock-v1/manifest.json)**。预设方案在验收集改好 2 条、改坏 8 条，开发集也新增 1 条错误。以下数值为平均绝对误差（mean absolute error，预测与标注相差的等级数取平均，越低越好）。

| 分支 | [验收 253](gate/summary.json) | [开发 143](dev/summary.json) | [训练五折 434](train/summary.json) |
| --- | ---: | ---: | ---: |
| 固定等级 baseline | 0.122530 | 0.090909 | 0.115207 |
| 预设方案 candidate | 0.146245 | 0.097902 | 0.110599 |
| 隐私上调 privacy | 0.134387 | 0.090909 | 0.112903 |
| 安全下调 security | 0.134387 | 0.097902 | 0.115207 |
| 增加跨家族确认 strict | 0.122530 | 0.090909 | 0.110599 |
| 直接影响判断 direct | 0.122530 | 0.097902 | 0.103687 |
| 双模型无选项判断 blind | 0.126482 | 0.090909 | 0.115207 |
| 家族投票 votes | 0.114625 | 0.097902 | 0.110599 |

[设计计数](design.json)取自训练第 0、1 折共 75 条原判 3 或 4 级的记录。[预案](protocol.md)基于这两折确定隐私风险上调、安全风险下调的条件。训练五折交叉验证（five-fold cross-validation，每折轮流留出评估）包含设计及验收样本。主方案在设计两折合计减少 8 级误差，但其余三折分别增加 3、2、1 级，见[训练分区](train/summary.json)里的 `vs_baseline.candidate.gain_by_fold`。

`votes` 只接受有原文依据且置信度至少为 2 的判断。同一模型家族对 3、4 级判断不一致就弃权，其他家族各计一票。至少三个家族支持另一等级、没有家族支持原级才改判。该对照在[验收分区](gate/summary.json)中将 3 级高估为 4 级的错误从 11 条降为 7 条，把 4 级低估为 3 级的错误从 3 条增至 5 条。平均绝对误差改善的 95% 区间为 [−0.01158, 0.02756]，跨过零。[开发分区](dev/summary.json)新增 1 条低估，未观察到纠正。没有充分证据将这一分支替换为默认方案。

[输入记录](sources.json)含原模型输出及文件摘要。参考案例按训练折和情景组排除目标，双等级对照按当前分区选择。没有新模型请求。任务 2a、2b、3 和其他等级保持锁定。

在仓库根目录用 `python3 -B -m experiments.boundary_pairs.run` 复算各分支。原评分目录为 `results/combined/task1/boundary-pairs-<分支>-<分区>/20261230-boundary-pairs-v1/`，示例见[预设方案验收得分](../../../combined/task1/boundary-pairs-candidate-gate/20261230-boundary-pairs-v1/metrics.json)。本次用 [src/evaluate.py](../../../../src/evaluate.py) 独立复算 48 份评分，结果一致。测试命令为 `PYTHONPATH=tests python3 -B -m unittest test_boundary_pairs`。
