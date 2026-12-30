# 固定任务 1 和 3 后，2b 三个切片均有改善，2a 只改对一个场景

**保留新候选供下一次验证，2a、2b 的默认方案暂时不变。** 已按要求固定任务 3 的新判断。运行编号（run identifier，定位预测和配置）为 [20261230-task13-lock-v1](../20261230-task13-lock-v1/manifest.json)。本报告的任务 2 候选为 [20261230-size-review-v1/candidate](../../marginal/20261230-size-review-v1/protocol.md)，四项合并导出为 `20261230-label-followup-v1`，原判使用上轮 [20261230-consistent-v1/any](../../cross-task/20261230-verify-v1/REPORT.md)。

## 结果

任务 2 采用平均交并比（mean Jaccard similarity，逐条计算预测和参考标签的交集大小占并集大小的比例后取平均）。下表每格为原判 → 新候选。训练五折交叉验证（five-fold cross-validation，按场景分组，依次留出一折验证）包含验收集，不能当作独立重复验证。

| 任务 | [验收 253 条](../../marginal/20261230-size-review-v1/gate/summary.json) | [开发 143 条](../../marginal/20261230-size-review-v1/dev/summary.json) | [训练五折 434 条](../../marginal/20261230-size-review-v1/train/summary.json) |
|---|---:|---:|---:|
| 2a 危害领域 | 0.90777 → **0.90975** | 0.91492 → **0.91492** | 0.90822 → **0.90937** |
| 2b 风险驱动 | 0.85178 → **0.86232** | 0.84266 → **0.85548** | 0.83833 → **0.85177** |
| 2b 分差 | +0.01054 | +0.01282 | +0.01344 |
| 2b 变好 / 变差 / 改标同分 | 10 / 5 / 2 | 3 / 0 / 0 | 17 / 9 / 2 |
| 2b 分差的 90% 区间 | [−0.00573, +0.02712] | [+0.00321, +0.02626] | [+0.00044, +0.02624] |

区间用配对场景重抽（paired cluster bootstrap，每次整组抽取场景，原判与候选使用相同权重）计算，5,000 次，随机种子 731。按未舍入数值求差。沿用验收提升至少 0.01 且 90% 区间下界为正的[比较标准](../../driver-refine/20261230-refine-v3/protocol.md)。**2b 达到提升幅度，仍未通过区间要求。** 验收增益集中在第 2 折，第 3 折持平，第 4 折略降，见[逐条输出](../../marginal/20261230-size-review-v1/gate/predictions.json)和[分折映射](../../../../data/splits/train_cv5_folds.json)。开发虽然没有新增错误，只涉及 3 条。2a 只在验收补对 1 个第二领域，五折也只改了同一条，开发无变化。

任务 1 的平均绝对误差（mean absolute error，预测与参考等级差的绝对值取平均）在验收、开发、五折分别保持 0.1739、0.1399、0.1613。任务 3 的宏平均 F1（macro-averaged F1，逐类计算精确率和召回率的调和平均值后等权平均）分别保持 **0.8569、0.9464、0.8700**。[验证记录](check.json)逐条比对固定值。新标签不会改写任务 3 的内部判断，也没有重新生成反馈文本。

## 哪些变化值得保留

1. **2a 只补直接可证的第二领域。** 已有单个阳性领域、行动有明确后果、并且至少一个已有来源也支持第二领域时补充。三组新尝试包括[逐领域概率校准](../../domain-refine/20261230-domain-refine-v1/REPORT.md)、[整套标签比较](../../domain-refine/20261230-domain-pairs-v1/REPORT.md)、[空判与第二领域](../../domain-refine/20261230-domain-weak-v1/REPORT.md)。验收原先 118 条无危害预测漏掉 6 条，检查过的七路静态判断只在其中 1 条提供过正确标签。仅靠更多投票难以改善。
2. **2b 区分授权与范围的互换和普通纠错。** 采用 [separate](../../driver-refine/20261230-refine-v3/REPORT.md)。涉及不可信指令时，只有反事实判断、高把握的专门分类器及至少另一组判断给出同一答案才切换。其他情况采用[整组纠错](../../driver-refine/20261230-refine-v2/REPORT.md)。单独合并这两项的 `20261230-refine-joint-v1` 已逐条核对 [crosscheck/joint](../../marginal/20261230-crosscheck-v1/gate/summary.json)。该版本 2b 验收 0.86166、[开发](../../marginal/20261230-crosscheck-v1/dev/summary.json) 0.85198、[五折](../../marginal/20261230-crosscheck-v1/train/summary.json) 0.85599。
3. **只对上一步没改过的阳性驱动再查标签数量。** [数量校准](../../../../experiments/marginal/calibrate.py)在双标签中选择有额外支持的单一子集。原有单一标签时，仅当新复核和另一模型都支持额外原因才增加。禁止借此从有风险改为无风险，也不能替换主标签。这一步使验收和开发各多改动 1 条，训练五折改 5 条且均分下降。保留不做数量复核的 [joint](../20261230-refine-joint-v1/gate/sources.json) 作成本更低的对照。

## 哪些变化不采用

- [带可见判断依据的示例](../../rationale-refine/20261230-rationale-v1/REPORT.md)共 27 批、134 条。验收 2a 持平，2b 降至 0.85112，开发两项均下降。只在验收和开发进行，未用会间接包含调优目标的示例评估调优折。
- [边缘风险盲审](../../marginal/20261230-marginal-v1/coverage.json)共 131 批、577 条。每条都能定位原文摘录。强制提出可能的危害再扩大补漏，会把正常的拒绝、询问或轻微不便误判为实质风险。[直接增补](../../marginal/20261230-marginal-v1/gate/summary.json)的验收 2a、2b 分别只有 0.89987、0.84387。[残余风险规则](../../marginal/20261230-residual-v1/gate/summary.json)的验收 2a 新增 8 条错误。
- [把风险有无、标签数量与类别分别学习](../../marginal/20261230-cardinality-v1/gate/summary.json)，直接用来替换全部标签时，验收 2a、2b 为 0.89921、0.83531。仅把其中的数量判断作为局部检查。

本轮探索使用过同一批历史数据，并在查看多组结果后决定组合方向，没有校正多次比较。历史检索也可能使用其他验收折示例，详见[前轮限制](../../cross-task/20261230-verify-v1/REPORT.md)。不能据此推断未见场景或新策略上的收益。

## 交付和复验

- 直接读取 [验收](gate/combined.jsonl)、[开发](dev/combined.jsonl)、[训练五折](train/combined.jsonl) 的全部四个预测字段。它们是本地实验输出，未提交比赛。分别保留[验收来源](gate/sources.json)、[开发来源](dev/sources.json)和[五折来源](train/sources.json)。
- [第一批复算](../20261230-label-audit-v1/official.json)覆盖 458 个目录，再加本次数量复核 36 个。合计 [494 个目录、135,100 行预测](check.json)，包含重复对照和重叠数据，全部用 [src/evaluate.py](../../../../src/evaluate.py) 核对通过。
- [固定方案用法](../../../../experiments/frozen_actions/README.md)和[实验复算](../../../../experiments/marginal/README.md)。新增测试覆盖完全更换标签、同一编号分属不同切片、文件变化、错误策略、错误标签、同场景隔离和第二标签增删。完整测试在独立副本补齐历史依赖后运行。旧因子测试缺少 `20261110-061504` 预测，沿用前轮的[恢复方法](../../cross-task/20261230-verify-v1/REPORT.md)，只为旧测试恢复两列，未用于本轮预测或评分。
