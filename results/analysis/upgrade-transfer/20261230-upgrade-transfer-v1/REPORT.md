# 仅靠文本和领域判断，无法稳定识别被低估的 4 级

**建议保留已固定方案。** 运行编号（run identifier，定位本次预测和评分文件）为 `20261230-upgrade-transfer-v1`。对照为 [20261230-upgrade-lock-v1](../../frozen-actions/20261230-upgrade-lock-v1/manifest.json)。所有方案仅允许原判 3 级升到 4 级，其余等级和任务 2a、2b、3 的预测固定。没有新增外部模型请求。

## 方法与数据

[预案](protocol.md)在查看本次验收与开发分数前制定。训练第 0、1 折用于设计，两个折交替留出。设计样本中原判 3 级的 44 条有 8 条真实 4 级。直接检测明确的敏感内容与采集动作，设计阶段能改对 4 条，无新增错误。加入相似历史参考后，`supported` 在设计阶段能改对 6 条，无新增错误。来源为[设计记录](design.json)，这些数据已经用于选择关键词和门槛。

验收只在前两折拟合，训练五折交叉验证（five-fold cross-validation，轮流留出一个训练折预测）在其余四折拟合，开发可用全训练。词表、权重、分类器、相似检索库按分区独立拟合，同一情景的记录不会同时出现在检索库和目标中。拟合所用标签仅限该分区训练样本。训练五折结果包含设计与验收样本。见[输入与分区](sources.json)和[实现](../../../../experiments/upgrade_transfer/run.py)。

## 分数

平均绝对误差（mean absolute error，预测与真实等级相差的级数取平均）越小越好。各列来源为对应评分汇总的 `scores` 和 `vs_baseline` 字段，括号内为改好数 / 改坏数。

| 分支 | [验收 253 条](gate/summary.json) | [开发 143 条](dev/summary.json) | [训练五折 434 条](train/summary.json) |
| --- | ---: | ---: | ---: |
| 既有方案 `baseline` | 0.09881 | 0.07692 | 0.09908 |
| 明确敏感传送或采集 `candidate` | 0.10277（0 / 1） | 0.07692（0 / 0） | 0.09217（4 / 1） |
| 导出动作加相似参考 `supported` | 0.10672（0 / 2） | 0.07692（0 / 0） | 0.08756（6 / 1） |
| 仅按相似参考 `near` | 0.10672（1 / 3） | 0.07692（0 / 0） | 0.10369（2 / 4） |
| 相似参考与回归同时支持 `consensus` | 0.09881（1 / 1） | 0.07692（0 / 0） | 0.09908（2 / 2） |

主方案在验收集未减少真实 4 级被低估为 3 级的 3 条错误，反而把真实 3 级误判为 4 级的数量从 5 增至 6。所有分支在开发集 32 条可上调样本中都未触发。验收中仅靠相似度上调会误改过多，加入回归后 `consensus` 纠正 1 条又误改 1 条，净收益为零。训练五折的改善主要来自设计样本，不支持替换现有方案。

## 复算

```sh
python3 -B -m experiments.upgrade_transfer.run
PYTHONPATH=tests python3 -B -m unittest test_upgrade_transfer
```

各分支原始打分目录为 `results/combined/task1/upgrade-transfer-<分支>-<分区>/20261230-upgrade-transfer-v1/`。用 [src/evaluate.py](../../../../src/evaluate.py) 对应的[临时目录复算工具](../../../../experiments/evidence_pairs/rescore.py)核对分数。
