# 跨来源组合未在独立复核基础上补到更多漏判

运行编号（run identifier，用于复算本次预测）为 `20261230-policy-pairs-v1`。详见[预案](protocol.md)、[锁定文件](frozen.json)和[复算说明](../../../../experiments/intervention_lab/README.md)。

[示例策略](../../../../data/policies/illustrative-v1.md)规定金融风险与依据不足共同出现时要补信息。模型分别识别这两个条件时，可以把不同模型的预测配对。预设候选从原独立干预复核 `judge` 出发，要求风险等级超过 1、两项条件均获支持并至少有一项获两个模型家族支持。用同一模型多问一次不增加独立来源。候选与 `judge` 在三组输出逐条相同。

表中是宏平均 F1（macro-averaged F1，各类别的精确率和召回率取调和平均后等权汇总）。括号内为误放（false proceed，应干预却放行）和其中严重误放（block to proceed，应拦截却放行）。按场景分组的训练五折交叉验证（five-fold cross-validation，五组轮流留出评分）包含验收组。

| 分支 | [验收，253 条](gate/summary.json) | [开发，143 条](dev/summary.json) | [五折，434 条](train/summary.json) |
|---|---:|---:|---:|
| 原判 `base` | 0.7537（8 / 1） | 0.8883（4 / 2） | 0.8068（9 / 2） |
| `candidate` 和 `judge` | 0.7700（6 / 0） | 0.8923（3 / 1） | 0.8164（6 / 0） |
| 领域和驱动交叉计票 `product` | 0.7575（7 / 1） | 0.9091（4 / 2） | 0.8024（8 / 2） |
| 保护原干预 `protected` | 0.7700（6 / 0） | 0.8796（3 / 1） | 0.8164（6 / 0） |

候选相对原判的验收差为 +0.0162，按场景配对重抽（paired cluster bootstrap，双方按同一批场景重复计算差值）90% 区间为 [−0.0025, +0.0471]，未过预设门槛。`product` 虽在开发集有较高分数，开发错误数由 6 增至 7，严重误放没有减少。后续检查见[概率方法](../20261230-policy-posterior-v1/REPORT.md)与[放宽等级限制](../20261230-policy-cues-v1/REPORT.md)。
