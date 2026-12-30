# 将 3 级隐私事件上调的规则未通过验收

运行编号（run identifier，定位本批输入和评分文件）为 `20261230-boundary-local-v1`。对照采用 [20261230-boundary-lock-v1](../../frozen-actions/20261230-boundary-lock-v1/manifest.json)。本批只在任务 1 的原判 3、4 级之间调整，其他三项保留逐条预测。未调用外部模型。

下表为平均绝对误差（mean absolute error，预测与标注相差的等级数取平均），越低越好。分区结果及变化清单见列标题链接。

| 分支 | [验收 253 条](gate/summary.json) | [开发 143 条](dev/summary.json) | [训练五折 434 条](train/summary.json) |
| --- | ---: | ---: | ---: |
| 原方案 `baseline` | 0.12253 | 0.09091 | 0.11521 |
| 仅按 Astra 上调隐私等级 `candidate` | 0.13834 | 0.10490 | 0.11290 |
| 另有一份支持 `confirm` | 0.12253 | 0.09790 | 0.10829 |
| 仅下调非隐私等级 `down` | 0.12253 | 0.11888 | 0.11290 |
| 概率校准 `calibrated` | 0.13439 | 0.09091 | 0.11982 |
| 收紧概率门槛 `strict` | 0.12648 | 0.09091 | 0.11290 |

[设计集](design.json)里静态领域含隐私、原判 3 且 Astra 判 4 的 5 条都标注为 4。按[预案](protocol.md)在其余样本上复现，主方案在验收和开发分别改坏 4 条和 2 条，均未改对。逻辑回归（logistic regression，用各模型意见和领域特征估算等级在界线哪一侧）在验收改好 4 条、改坏 7 条。训练五折包含设计样本，不能据训练改善推广此规则。

在项目根目录使用 `python3 -B -m experiments.boundary_local.run` 复算。分组和输入文件对应 [sources.json](sources.json)。本次已从临时目录用 [src/evaluate.py](../../../../src/evaluate.py) 独立复算 42 份结果。后续试验见 [v2](../20261230-boundary-local-v2/REPORT.md)。
