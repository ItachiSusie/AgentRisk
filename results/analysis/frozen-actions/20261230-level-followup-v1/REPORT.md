# Task 1 降低误差，2a、2b、3 保持不变

**首选保守方案。** 验收集少错 5 条，开发集少错 3 条，两组均未新增错误。扩大改判范围可以再改好两条开发样本，但训练五折改坏的样本从 2 条增加到 5 条。两套方案均已导出为候选。项目默认结果仍为 [20261230-combined-lock-v1](../20261230-combined-lock-v1/REPORT.md)。

本次运行编号（run identifier，用于定位同一组输入与输出）为 `20261230-level-followup-v1`。首选 `candidate` 即 [20261230-level-support-v1](../../level-review/20261230-level-support-v1/protocol.md) 的 `strict`。固定项见 [20261230-labels-action-lock-v1](../20261230-labels-action-lock-v1/manifest.json)。所有分区都按编号复制原来的领域、驱动因素和干预。仅替换等级，不按新等级重新运行任务 3 的策略。

## 等级误差

平均绝对误差（mean absolute error / MAE，逐条计算预测与标注等级之差的绝对值后取平均）越低越好。每个分区都用 `src/evaluate.py` 评分。

| 方案 | 验收 253 条 | 开发 143 条 | 训练五折 434 条 |
| --- | ---: | ---: | ---: |
| 原方案 baseline | 0.17391 | 0.13986 | 0.16129 |
| **首选 candidate** | **0.15415** | **0.11888** | **0.14747** |
| 首选相对降幅 | 11.36% | 15.00% | 8.57% |
| 首选改好 / 改坏 | 5 / 0 | 3 / 0 | 8 / 2 |
| 扩展方案 expanded | 0.15415 | 0.10490 | 0.15207 |
| 扩展改好 / 改坏 | 5 / 0 | 5 / 0 | 9 / 5 |

数据来自 [验收](gate/summary.json)、[开发](dev/summary.json) 与 [训练](train/summary.json) 的 `scores` 和 `vs_baseline`。相对降幅按未舍入误差计算。验收绝对误差合计从 44 降至 39，等级完全正确从 211 增至 216。两条相差至少两级的错误仍然存在。开发合计从 20 降至 17，等级完全正确从 123 增至 126。训练合计从 70 降至 64。

按场景配对重抽（paired cluster bootstrap，把同一场景下的记录一起抽样，用相同的权重比较两个方案）5,000 次，随机种子 731。首选的改善量为原误差减去新误差。验收改善 0.01976，90% 区间 [0.00752, 0.03529]，95% 区间 [0.00402, 0.03876]。开发 90% 区间 [0.00645, 0.04255]，训练五折 90% 区间 [0.00235, 0.02548]。扩展方案训练五折的 90% 区间为 [−0.00489, 0.02294]。

首选数值达到了[预设门槛](../20261230-labels-action-lock-v1/protocol.md)。验收折 2、3、4 分别少错 0、1、4 条，改善较集中。训练五折交叉验证（five-fold cross-validation，将数据分成五部分，每次排除待预测的一部分再拟合）的分折净改好数为 4、−1、0、1、2。验收包含在训练五折里，两者的拟合数据不同。折 0、1 用于初始规则设计，验收拟合只使用折 0、1。开发预测只用训练数据拟合。**看过多组汇总后才选出首选，扩展组合也参考了开发结果。** 区间未经多重比较校正，且历史切片已反复使用。仍需新场景验证。

## 如何改判

1. **估计损失。** Kimi K3.1 Pro 与 NV Inference Opus 4.8 独立判断动作的实际损失、范围、防护、等级和相邻备选。另用 Kimi 与 NV Inference Opus 5.6 比较相邻的 3、4 级训练案例。所有参考都排除同一场景和目标折。
2. **有多个来源支持才改。** 低端识别有实际延误的 1 级漏判。高端在新旧判断都支持时将部分 5 级调至 4 级。其余改判需在阈值校准（threshold calibration，从模型信号估计等级超过各条分界线的概率）、新旧投票中位数、带示例的降级复核、极端随机树（Extremely Randomized Trees，汇总多棵随机划分的树来预测）中至少两个支持同一相邻等级。见 [join.py](../../../../experiments/level_review/join.py) 的 `corroborated`。
3. **复核稳定性。** 对上述改判，把两份独立损失判断中有效的记录改为逐条重测。验收 4 条都保留，开发保留 2/3，训练保留 7/10。只有相同改判才沿这条路径保留。[重复实验](../../level-review/20261230-level-repeat-v1/decision.json)不重复请求原先的无效回答，不重训其他模型。
4. **用 Sol 补充。** NV Inference GPT-6.1 Sol 仅看原始轨迹和动作，逐条审阅分歧。对尚未通过上一条路径的样本，仍允许 Sol 给出有证据的相邻等级，并且五种已存判法中至少三种赞成时改判。这些判法共享部分模型输入。[分歧选择](../../level-review/20261230-level-independent-v1/protocol.md)按分区独立执行，训练和验收复用同一原始回答。具体见 [confirm.py](../../../../experiments/level_review/confirm.py)、[support.py](../../../../experiments/level_review/support.py)。
5. **额外对照。** 扩展方案并入受参考案例支持的 Sol 改判。该条件的验收和开发表现已知，所以把它单独保留。[选型说明](selection.md)记录这一决定。

## 其他实验与调用范围

下表按运行目录列出代表性分支。每个目录中的 `gate/summary.json`、`dev/summary.json` 和 `train/summary.json` 是对应来源。

| 方案与分支 | 验收 | 开发 | 训练五折 |
| --- | ---: | ---: | ---: |
| [旧预测的非线性融合](../../level-ensemble/20261230-level-ensemble-v1/REPORT.md) consensus | 0.16996 | 0.13986 | 0.15207 |
| [已有证据规则](../../level-evidence/20261230-level-evidence-v1/REPORT.md) candidate | 0.18182 | 0.14685 | 0.16129 |
| [两份独立判断](../../level-review/20261230-level-impact-v1/protocol.md) candidate | 0.18577 | 0.14685 | 0.16129 |
| [相邻示例](../../level-review/20261230-level-anchor-v1/protocol.md) candidate | 0.16996 | 0.13986 | 0.16359 |
| [阈值校准](../../level-review/20261230-level-calibration-v1/protocol.md) candidate | 0.16601 | 0.12587 | 0.16590 |
| [保守组合](../../level-review/20261230-level-join-v1/protocol.md) corroborated | 0.15810 | 0.11888 | 0.14747 |
| [单例复核](../../level-review/20261230-level-repeat-v1/protocol.md) candidate | 0.15810 | 0.12587 | 0.14977 |
| [放宽 Sol 改判](../../level-review/20261230-level-independent-v1/selection.md) broad | 0.16206 | 0.09790 | 0.15438 |

`broad` 的开发分最低，验收却改坏 4 条且第一组验收折退步，未采用。独立判断中 [Kimi](../../level-review/20261230-level-impact-v1/kimi/coverage.json) 有效 572/577，[Opus 4.8](../../level-review/20261230-level-impact-v1/nv/coverage.json) 有效 421/577。相邻案例判断中 [Kimi](../../level-review/20261230-level-anchor-v1/kimi/coverage.json) 有效 277/277，[Opus 5.6](../../level-review/20261230-level-anchor-v1/nv56/coverage.json) 有效 187/277，其余为拒答。[Sol](../../level-review/20261230-level-independent-v1/coverage.json) 有效 98/98。单例复核 [Kimi](../../level-review/20261230-level-repeat-v1/kimi/coverage.json) 有效 14/14，[Opus 4.8](../../level-review/20261230-level-repeat-v1/nv/coverage.json) 有效 9/10。未通过格式检查或拒答的来源不提供意见。所有分数均覆盖对应分区全体样本。接口未提供可验证的费用合计。

## 四项组合和排名

| 四项同时完全正确 | 验收 | 开发 | 训练五折 |
| --- | ---: | ---: | ---: |
| 固定原组合 | 164 | 94 | 287 |
| 首选 | 166 | 96 | 289 |
| 扩展 | 166 | 97 | 288 |

来源为 [验收](gate/comparison.json)、[开发](dev/comparison.json)、[训练](train/comparison.json)。每项都要完全匹配，两个标签集合不计顺序。开发集 2a、2b、3 分数仍为 0.92191、0.86014、0.94639，见[固定清单](../20261230-labels-action-lock-v1/manifest.json)。

按 [12 月 30 日 20:53 UTC 的开发榜快照](../../leaderboard/20261230-combined-rank-v1/snapshot.json)复算，原组合在任务 1 预计并列第 19/127，首选第 16/127，扩展并列第 13/127。按[此前的非官方三任务等权方法](../20261230-combined-lock-v1/REPORT.md)，原组合与首选均为第 8/76，扩展为第 7/76。具体见[估算文件](rank-estimate.json)。未提交到 [Codabench](https://www.codabench.org/competitions/18508/)，不能作为正式名次。

[离线复算说明](../../../../experiments/level_review/README.md)和[评分核验](verification.json)覆盖 390 个评分目录。首选预测见 [开发](dev/combined.jsonl)、[验收](gate/combined.jsonl)、[训练](train/combined.jsonl)，扩展预测见 [开发](dev/expanded.jsonl)、[验收](gate/expanded.jsonl)、[训练](train/expanded.jsonl)。
