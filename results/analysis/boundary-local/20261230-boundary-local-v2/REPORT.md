# 系统安全领域的 4 级下调有小幅改善

运行编号（run identifier，定位同批预测与评分的目录）为 `20261230-boundary-local-v2`。对照 [20261230-boundary-lock-v1](../../frozen-actions/20261230-boundary-lock-v1/manifest.json) 固定了其他三个字段。所有分支只能把等级 4 降为 3。本实验复用历史判断，没有额外模型调用。

**探索分支 `agreement`** 对历史静态领域含系统安全且不含隐私的记录，要求 Kimi、Opus、Gemini Neon、GLM 中至少两份无选项评审给 3，且各自原文依据匹配、置信度至少为 2。模型来源及拟合分组见[输入清单](sources.json)。与[预案](protocol.md)中的主方案相比，它去掉了还必须由 Astra 或影响判断给出 3 的条件。

| 平均绝对误差 | [验收 253 条](gate/summary.json) | [开发 143 条](dev/summary.json) | [训练五折 434 条](train/summary.json) |
| --- | ---: | ---: | ---: |
| 对照 `baseline` | 0.12253 | 0.09091 | 0.11521 |
| 主方案 `candidate` | 0.11858 | 0.09790 | 0.10829 |
| 探索分支 `agreement` | 0.11858 | 0.08392 | 0.10829 |
| 不限制系统领域 `independent` | 0.13439 | 0.10490 | 0.11751 |
| 随机森林 `forest` | 0.12648 | 0.09091 | 0.11751 |

平均绝对误差（mean absolute error，预测与标注相差的等级数取平均）越低越好。随机森林（random forest，以多棵决策树输出的平均概率做判断）仅使用既有静态意见和无选项评审。验收以训练第 0、1 折拟合，训练五折逐折留出，开发用全部训练样本拟合。

按各列 `vs_baseline.agreement`，验收和开发都改对 2 条、改坏 1 条，训练五折改对 4 条、改坏 1 条。验收的 3 错判为 4 从 11 条减至 9 条，4 错判为 3 从 3 增至 4 条。开发的两项分别由 4 降至 2、由 2 增至 3。按场景配对重抽样（paired cluster bootstrap，以情景组为单位重复抽取并对比同批预测）的 95% 改善区间在验收为 [−0.00791, 0.01732]，开发为 [−0.01504, 0.03185]，均跨过零。此前已观察第一版的汇总，且本分支是在比较多组结果后选出，只适合进一步检验。

运行 `python3 -B -m experiments.boundary_local.followup` 重建并评分。两版用 `PYTHONPATH=tests python3 -B -m unittest test_boundary_local` 复核，共 9 项测试通过。已在临时目录用 [src/evaluate.py](../../../../src/evaluate.py) 独立复算本版 54 份结果。
