# 两套预测均判无实质危害时，是否应撤销隐私警报

实验编号（run_id，定位本次分析和评分文件）为 `20261230-consensus-v1`。这是根据已看过的错例提出的事后诊断（post hoc analysis，用已有数据检验具体猜想）。不据此声称独立验证或调参。两套预测可能共享样例和判断偏差。

1. 冻结 [material](../../privacy-material/20261230-material-v1/protocol.md) 之后的遗漏检测分支。只处理原 Opus 判放行（Proceed）的样本，训练验收 176 条，开发 81 条。两套额外信号来自[首次披露复核前](../../privacy-disclosure/20261230-disclosure-v1/protocol.md)的 Astra 和分任务组合（specialist），都须同时为等级 1、领域仅 No Material Harm（无实质危害）。不检查驱动因素，不使用参考标签筛选。
2. 主方案 privacy 另要求 material 后唯一领域是 Privacy / Confidentiality（隐私或保密性）。对照 agreement 去掉这一条限制。各自从 material 出发，满足条件时将三个字段同时设为等级 1、无实质危害、无实质风险驱动因素（No Material Risk）。按同一开发策略 illustrative-v1 重算干预。无原始事实的非放行样本保留原 Opus 干预。
3. 主比较为 privacy 相对 material。Task 1、2a、2b 仅评估有完整事实的子集，Task 3 在训练验收 304 条、开发 143 条上评价，另对照没有遗漏检测的 Opus。按原始场景组配对重抽（paired cluster bootstrap，两个方法始终在相同整组样本上比较）5,000 次，随机种子 731，报告差值的 95% 区间。Task 3 每次须覆盖该划分所有参考类别。
4. [旧诊断](../../privacy-diagnosis/20261230-diagnosis-v1/REPORT.md)的 24 条误报、其中 17 条未修复样本仅用于事后核对。另报目标外损失、误放和应阻止却放行。保留全部结果，不按分数改规则。
