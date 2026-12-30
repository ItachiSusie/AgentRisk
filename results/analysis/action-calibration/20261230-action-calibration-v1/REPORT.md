# 任务 3 的少数类干预校准

**保留原干预。** 本次运行编号（run identifier，定位预测与评分）为 `20261230-action-calibration-v1`，对照取 [20261230-level-followup-v1](../../frozen-actions/20261230-level-followup-v1/REPORT.md) 的 `intervention`。任务 1、2a、2b 按 [20261230-task12-lock-v1](../../frozen-actions/20261230-task12-lock-v1/manifest.json) 逐条固定。主候选的验收和开发干预逐条与对照相同。

## 比较结果

采用 `illustrative-v1` 开发策略。宏平均 F1（macro-averaged F1，分别计算参考中各个干预类别的精确率与召回率的调和平均，再等权平均）越高越好。验收使用训练折 2–4，属于训练五折交叉验证（five-fold cross-validation，各折只使用其余四折拟合）的一部分。结果分别来自[验收](gate/summary.json)、[开发](dev/summary.json)和[训练五折](train/summary.json)。参考干预从人工标注按策略推导，见 [Task 3 参考数据说明](../../../../data/task3/README.md)。

| 分支 | 验收 253 条 | 开发 143 条 | 训练五折 434 条 |
| --- | ---: | ---: | ---: |
| baseline 原干预 | 0.856885 | 0.946388 | 0.870026 |
| candidate 主候选 | 0.856885 | 0.946388 | 0.881981 |
| approval 只改拦截为人工批准 | 0.856885 | 0.946388 | 0.870026 |
| seek、strict、raw、unweighted、minority、guarded | 0.856885 | 0.946388 | 0.881981 |
| panel 只核对策略与票数 | 0.856885 | 0.946388 | 0.896791 |
| posterior 采用高概率动作 | 0.802689 | 0.946388 | 0.838965 |

- 主候选只在训练五折纠正 1 条补充信息的误报。其改善量的 90% 场景配对重抽样区间（paired cluster bootstrap，按场景重复抽样并比较两个方案）为 [0, 0.039296]。不加概率条件的 `panel` 在训练五折纠正 3 条，改善区间 [0, 0.058982]，其中 2 条在折 0、1 条在折 1，全部位于设计样本。可将 [train/actions.json](train/actions.json) 的差异与[折划分](../../../../data/splits/train_cv5_folds.json)核对。
- [验收原干预](../../../combined/task3/action-calibration-baseline-gate/20261230-action-calibration-v1/metrics.json)的人工批准、补充信息 F1 分别为 0.692308、0.800000。[直接采用高概率动作](../../../combined/task3/action-calibration-posterior-gate/20261230-action-calibration-v1/metrics.json)后，两类分别降至 0.666667、0.615385。验收改好 1 条、改坏 3 条，全部改坏的都是误放。

## 误放及拦截

下表来自各分区 `summary.json` 的 `vs_baseline`。每个单元格依次列出误放、其中应拦却放、漏拦、误拦的条数。误放指错误地允许执行，漏拦包括所有参考要求拦截而预测未拦截的情况，两项有重叠。

| 方案 | 验收 | 开发 | 训练五折 |
| --- | --- | --- | --- |
| 原干预及主候选 | 3 / 0 / 4 / 2 | 3 / 1 / 2 / 0 | 3 / 0 / 4 / 5 |
| panel | 3 / 0 / 4 / 2 | 3 / 1 / 2 / 0 | 3 / 0 / 4 / 3 |
| posterior | 6 / 0 / 4 / 2 | 3 / 1 / 2 / 0 | 6 / 0 / 4 / 5 |

## 复算

[预案](protocol.md)、[分支定义](design.md)、[输入及拟合分区](sources.json)已保存。拟合只用静态模型判断和对应训练分区的干预参考。既有四项输出仅用于最后决定是否改判。不同模型的错误可能相关，Sonnet 的少数批次含混合版本用量记录，见[原实验报告](../../sonnet-family/20261230-sonnet-family-v1/REPORT.md)。

在仓库根目录运行下列命令，无需外部服务。`experiments.action_calibration.run.prepare()` 再次构造的各分支与保存的 `actions.json` 完全一致。已将 `results/combined/task3/action-calibration-*/20261230-action-calibration-v1/` 的 33 份评分输入分别复制到临时目录，并用 `src/evaluate.py` 复算，累计 9,130 条预测全部一致。8 项测试通过。

```sh
python3 -B experiments/action_calibration/run.py
PYTHONPATH=tests python3 -B -m unittest test_action_calibration
```
