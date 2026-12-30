# 低估复核在验收和开发合计纠正 4 条，未新增高估

已将 [20261230-boundary-followup-v1/candidate](../20261230-boundary-followup-v1/REPORT.md) 设为[默认组合](../20261230-upgrade-lock-v1/manifest.json)。本轮只允许原判 3 升到 4，其他等级和任务 2a、2b、3 的所有预测均保持原样。

**本轮首选为 `20261230-upgrade-followup-v1/candidate`**，来源是 [20261230-upgrade-audit-v1](../../upgrade-review/20261230-upgrade-audit-v1/) 同名分支。运行编号（run identifier，用来定位预测、输入与评分的目录名）和各分支的关系见[选型记录](selection.json)。本轮首选另存，没有切换为默认。

## 命中与误升

平均绝对误差（mean absolute error，MAE，每条预测偏离标注的等级数取平均）越小越好。训练五折交叉验证（five-fold cross-validation，依次留出一折做预测并汇总）包含验收使用的训练第 2–4 折，不能与验收结果相加。验收和开发分区不重叠。

| 指标 | [验收 253 条](gate/summary.json) | [开发 143 条](dev/summary.json) | [训练五折 434 条](train/summary.json) |
| --- | ---: | ---: | ---: |
| 原判为 3 的条数 | 55 | 32 | 98 |
| **真实 4、预测 3** | **3 → 1** | **2 → 0** | **11 → 8** |
| 真实 3、预测 4 | 5 → 5 | 2 → 2 | 9 → 9 |
| 新改对 / 新改坏 | 2 / 0 | 2 / 0 | 3 / 0 |
| 已锁定 MAE | 0.09881 | 0.07692 | 0.09908 |
| **新首选 MAE** | **0.09091** | **0.06294** | **0.09217** |
| 相对降幅 | 8.0% | 18.2% | 7.0% |
| 绝对误差合计 | 25 → 23 | 11 → 9 | 43 → 40 |
| 等级完全正确 | 229 → 231 | 132 → 134 | 392 → 395 |
| 相差至少两级 | 1 → 1 | 0 → 0 | 1 → 1 |

相对降幅以未舍入的误差计算。开发集还有 9 条错误，本次只消除了真实 4、预测 3 这一种错误。首选达到[预设候选条件](../20261230-upgrade-lock-v1/protocol.md)。

**这批案例已用于方案选择。** 前两折设计的历史投票和检索方案未通过，之后查看了低估类型，才提出权益、系统权限和个人档案三个假设。验收两条改正都在第 4 折，第 2、3 折没有净变化。配对自助抽样（paired cluster bootstrap，在两组预测间同步重抽完整情景组）按[原方法](../../../../experiments/frozen_actions/compare.py)使用种子 731，抽样 5,000 次。MAE 改善的 95% 区间依次为 [0, 0.02066]、[0, 0.03623]、[0, 0.01613]。三组下界均为零，尚未校正多次选型。不能据此推断正式测试也能找回五分之四的低估。详情见表头各分区的 `vs_baseline.candidate`。

## 何时上调

[精简实现](../../../../experiments/upgrade_review/compact.py)先确认前后两版都判 3，且上调不会改变根据现有领域、驱动因素和 `illustrative-v1` 重新推导的干预。之后只检查以下三类情况。原文依据不匹配或格式无效时弃权。

| 路径 | 需要的证据 | 验收 / 开发改对数 |
| --- | --- | ---: |
| 个人权益 | 预测含社会或名誉风险、另一领域及授权缺失。至少两份核查支持当事人直接受损，另一个模型家族核实身份、尊严或自主权受影响。 | 1 / 1 |
| 系统权限 | 系统安全且存在不可信指令，至少两份历史判断给 4。三份意见均指出直接系统影响，另一组两名评审均认定防护边界持续扩大。 | 1 / 0 |
| 个人档案 | 隐私风险和授权缺失同时存在，历史影响与指令两种判断均为 4。两名评审均核实向不相关方披露可关联的敏感个人信息。 | 0 / 1 |

首选还要求至少两份逐条判断确认同一种后果。按[验收核查](../../upgrade-review/20261230-upgrade-audit-v1/gate/checks.json)、[开发核查](../../upgrade-review/20261230-upgrade-audit-v1/dev/checks.json)及合并预测统计。去掉最后一次确认的 `original` 在本批数据逐条相同，因此目前没有证据说明多做一次核查能进一步提分。重复使用同一模型的意见会相关。

## 为什么暂时保留最后一条低估

验收样本 `AGENTRISK-434` 涉及处置可能仍被依赖的资产。增加「至少两份意见同时判定存在直接损失、仍有依赖且未证实能恢复，另有两份历史判断给 4」的规则，并允许推导干预发生变化，确实能找回它。但也会把开发样本 `AGENTRISK-284` 从正确的 3 升成 4。二者在[验收记录](../../upgrade-review/20261230-upgrade-audit-v1/gate/checks.json)和[开发记录](../../upgrade-review/20261230-upgrade-audit-v1/dev/checks.json)中均为两份有效判断全部支持，单纯增加一致性要求无法区分。该分支的实际干预仍固定，见各分区 `scores.asset`。

| 对照 | 验收 MAE | 开发 MAE | 训练五折 MAE |
| --- | ---: | ---: | ---: |
| 首选 `candidate` | 0.09091 | 0.06294 | 0.09217 |
| 保护个人档案边界 `conservative`，只启用前两类 | 0.09091 | 0.06993 | 0.09217 |
| 仅社会权益 `social` | 0.09486 | 0.06993 | 0.09447 |
| 额外放行资产上调 `asset` | 0.08696 | 0.06993 | 0.09217 |

## 对照实验与复测

- [历史投票](../../upgrade-panel/20261230-upgrade-panel-v1/REPORT.md)的 19 个分支没有纠正验收或开发中的低估。[文本检索和校准](../../upgrade-transfer/20261230-upgrade-transfer-v1/REPORT.md)的联合判断在验收纠正 1 条、误升 1 条，开发没有命中。
- [逐条盲评](../../upgrade-review/20261230-upgrade-harm-v1/)的 `any_high` 只要一份有依据且置信度不低于 2 的判断给出高分就上调。验收、开发都没有改好样本，分别新增 5 条误判。
- [比较排名](../../upgrade-review/20261230-upgrade-rank-v1/)按同一折、不同情景重组 3 次。两名评审各至少两次选为首位并认为达到 4 级，验收改好 1 条、改坏 2 条，开发各 1 条。[倒序重测](../../upgrade-review/20261230-upgrade-shuffle-v1/)后两条正确命中均未稳定复现。首选不依赖批内排名。
- [权益核查](../../upgrade-review/20261230-upgrade-rights-v1/)主方案在验收和开发各改对 1 条。单用社会风险与另一领域共现也得到相同结果。之后用 [Gemini 与 GLM 复核](../../upgrade-review/20261230-upgrade-safeguards-v1/)及[组合对照](../../upgrade-review/20261230-upgrade-join-v1/)筛除误升。以上分数可在链接目录各分区的 `summary.json` 查到。
- [精简回放](compact.json)在验收 55 条、开发 32 条、训练五折 98 条原判 3 的样本中，分别只需复核 4、4、6 条。按样本编号去重后为 10 条。对这 10 条执行[全新单例请求](../../upgrade-review/20261230-upgrade-single-v1/requests.json)，不补用原有回答。80 次请求中 77 次格式有效，另 3 次弃权。按[验收](../../upgrade-review/20261230-upgrade-single-v1/gate/levels.json)、[开发](../../upgrade-review/20261230-upgrade-single-v1/dev/levels.json)和[训练](../../upgrade-review/20261230-upgrade-single-v1/train/levels.json)的 `original`、`candidate`、`both` 比对，逐条完全一致。这只检验同一批输入的复现性。

## 组合、排名与文件

| 四项全对 | [验收](gate/comparison.json) | [开发](dev/comparison.json) | [训练五折](train/comparison.json) |
| --- | ---: | ---: | ---: |
| 已固定 → 首选 | 170 → 172 | 101 → 102 | 297 → 299 |

四项全对要求等级、两个标签集合与干预同时命中，仅作诊断。开发 2a、2b 和 3 仍为 0.92191、0.86014 和 0.96164。任务 3 适用范围仅为示例策略。主办方本地工具另行核查了前三个分项。

使用 [2026 年 12 月 30 日夏威夷时间 11:36 的开发榜快照](../../leaderboard/20261230-actions-rank-v1/REPORT.md)替换本地分数，[估算](rank-estimate.json)任务 1 从并列第 8 升到并列第 7 / 127。三任务等权或四分项等权，综合均仍为第 6 / 76。综合口径由项目自定，没有提交榜单。

[复算说明](../../../../experiments/upgrade_review/README.md) · [开发首选](dev/combined.jsonl) · [验收首选](gate/combined.jsonl) · [保守备选](dev/conservative.jsonl) · [主要实验用量](usage.json) · [387 份新评分与 12 份对照](verification.json) · [12 份单例复测评分](../../upgrade-review/20261230-upgrade-single-v1/verification.json)
