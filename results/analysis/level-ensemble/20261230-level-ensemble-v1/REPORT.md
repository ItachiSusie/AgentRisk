# 任务 1 等级融合离线对照

**保留现有组合。** 运行编号（run identifier，定位一组结果）为 `20261230-level-ensemble-v1`。主候选在验收和开发集的误差均上升。探索分支 `consensus` 的验收改善量为 0.003953，低于 0.01 的验收门槛。任务 2a、2b 和任务 3 均按 [20261230-labels-action-lock-v1](../../frozen-actions/20261230-labels-action-lock-v1/manifest.json) 逐条固定。

## 结果

平均绝对误差（mean absolute error，取预测等级与参考等级距离的平均值，越低越好）由项目评分器 `src/evaluate.py` 计算。数据来源见[验收](gate/summary.json)、[开发](dev/summary.json)、[训练五折](train/summary.json)。验收使用训练折 2–4 的样本，与训练五折交叉验证（five-fold cross-validation，每次留出一折，用其余四折拟合）中的部分样本重叠。各列来自单独的拟合过程。

| 方案 | 验收 253 条 | 开发 143 条 | 训练五折 434 条 |
| --- | ---: | ---: | ---: |
| baseline | 0.173913 | 0.139860 | 0.161290 |
| candidate | 0.181818 | 0.153846 | 0.156682 |
| low | 0.173913 | 0.139860 | 0.158986 |
| boundary | 0.181818 | 0.153846 | 0.158986 |
| strict | 0.181818 | 0.139860 | 0.154378 |
| static | 0.181818 | 0.153846 | 0.149770 |
| consensus | 0.169960 | 0.139860 | 0.152074 |
| tree-grades | 0.185771 | 0.153846 | 0.154378 |
| tree-facts | 0.189723 | 0.181818 | 0.184332 |
| tree-family | 0.185771 | 0.146853 | 0.177419 |
| tree-average | 0.185771 | 0.153846 | 0.170507 |

改善量为原误差减去新误差。场景配对重抽样（paired cluster bootstrap，同一批样本按场景成组重复抽取，用于估计改善的不确定性）使用 5,000 次抽样和随机种子 731，详见[验收汇总](gate/summary.json)。

- 主候选验收改善量 −0.007905，90% 区间 [−0.026718, +0.011113]。低等级规则在验收改好和改坏各 1 条。3 与 4 之间的修正改好 2 条、改坏 4 条。
- `consensus` 仅在三种输入分别训练的模型均支持同一相邻等级，而且各自对相应一侧分配至少六成概率时改判。验收改好 3 条、改坏 2 条，90% 区间 [−0.011538, +0.019305]。开发各 1 条。训练五折改好 5 条、改坏 1 条，收益集中在少数样本。此分支从多组结果中选出，未做多重比较校正。
- `static` 在训练五折的误差最低，但其总绝对误差下降的 5 个等级单位中，设计阶段的折 0、1 贡献了 8 个单位，余下三折合计反而恶化 3 个单位。分折记录见[训练汇总](train/summary.json)的 `vs_baseline.static.gain_by_fold`。

## 复算和输入

见[预案](protocol.md)、[固定参数与分支](design.md)和[输入及分区清单](sources.json)。模型仅拟合相应训练分区的等级。既有任务 2a、2b、3 的最终输出均未进入特征。额外领域和驱动票为无示例模型的直接回答。Sonnet 系列的少数批次含两个版本的使用记录，详见[对应报告](../../sonnet-family/20261230-sonnet-family-v1/REPORT.md)。

在项目根目录使用现有 NumPy 和 scikit-learn 环境离线运行。入口 `experiments.level_ensemble.run.prepare()` 返回各分区、分支和样本编号对应的整数等级。已将 `results/combined/task1/level-ensemble-*/20261230-level-ensemble-v1/` 下 33 份预测独立复制到临时目录复算，累计 9,130 条预测的结果一致。

```sh
python3 -B experiments/level_ensemble/run.py
PYTHONPATH=tests python3 -B -m unittest test_level_ensemble
```
