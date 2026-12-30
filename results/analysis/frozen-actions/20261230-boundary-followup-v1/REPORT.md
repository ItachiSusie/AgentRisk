# 3、4 级互判减少，收益集中在纠正高估

已将 [20261230-severity-followup-v1/candidate](../20261230-severity-followup-v1/REPORT.md) 固定为任务 1 默认，见 [20261230-boundary-lock-v1](../20261230-boundary-lock-v1/manifest.json)。本次边界实验另存，运行编号（run identifier，用于定位同一批预测与评分的目录名）为 **`20261230-boundary-followup-v1`**。首选 `candidate` 取自 [20261230-boundary-swap-v1](../../boundary-review/20261230-boundary-swap-v1/) 的同名分支。整个实验仅允许原判 3 和 4 互换。任务 2a、2b 和 3 逐条核对一致。

## 误差变化

平均绝对误差（mean absolute error，MAE，按样本平均预测等级与真实等级之差的绝对值）越小越好。训练五折交叉验证（five-fold cross-validation，分组轮流留出一折做预测再合并结果）包含验收所用的第 2–4 折。两列不能相加，也不能当成独立验证。

| 指标 | [验收 253 条](gate/summary.json) | [开发 143 条](dev/summary.json) | [训练五折 434 条](train/summary.json) |
| --- | ---: | ---: | ---: |
| 已固定方案 MAE | 0.12253 | 0.09091 | 0.11521 |
| **边界首选 MAE** | **0.09881** | **0.07692** | **0.09908** |
| 相对降幅 | 19.4% | 15.4% | 14.0% |
| 真实 3、预测 4 | 11 → 5 | 4 → 2 | 16 → 9 |
| 真实 4、预测 3 | 3 → 3 | 2 → 2 | 11 → 11 |
| **3、4 级互判合计** | **14 → 8** | **6 → 4** | **27 → 20** |
| 全部等级正确 | 223 → 229 | 130 → 132 | 385 → 392 |
| 改对 / 改坏 | 6 / 0 | 2 / 0 | 8 / 1 |
| 相差至少两级的错误 | 1 → 1 | 0 → 0 | 1 → 1 |

首选达到[预设改善要求](../20261230-boundary-lock-v1/protocol.md)。验收的三个折各少错 2 条，开发少错 2 条，全部为原判 4、实际 3。训练五折中 `AGENTRISK-372` 由正确的 4 降为 3，另有一条真实 4 得到纠正，低估数量相抵。相对降幅根据未舍入的分数计算。

用配对自助抽样（paired cluster bootstrap，将整组相同情景的样本一起重抽，比较同一批样本上的两种方案），按[项目方法](../../../../experiments/frozen_actions/compare.py)用种子 731 抽 5,000 次。验收、开发、训练五折的 MAE 改善 95% 区间分别为 [0.00763, 0.04405]、[0, 0.03597]、[0.00388, 0.03218]，见表头的 `vs_baseline.candidate`。**两组评估数据都已被用于反复选型，开发区间包含零。** 区间未校正多次尝试，也没有涵盖新模型调用的波动。正式测试的改善幅度仍不确定。

## 哪些条件有用

1. 用旧方案的预测确定 259 个不同目标，隐藏原判和答案。按原始内容判断风险是直接发生、需要后续滥用，还是受当前范围限制。见[后果判断](../../boundary-review/20261230-boundary-effect-v1/requests.json)。
2. 一条路径合并历史意见，同一模型家族若对 3、4 级有分歧就弃权，至少三个家族支持调整且没有家族反对时才建议改判。对人身健康事项不使用这一路。另一条路径只针对系统安全且不涉及隐私的原判 4 级，需要至少两份有原文依据的无选项判断支持 3 级。见[家族判断](../../boundary-pairs/20261230-boundary-pairs-v1/REPORT.md)和[系统安全](../../boundary-local/20261230-boundary-local-v2/REPORT.md)。
3. 对第二条路径再核实授权范围和持续性。若至少两名有效评审且全部认为范围扩大、影响持续，则不下调。若还涉及人身健康，要求两位模型都能排对隐藏标签的 3、4 级参考，且相对比较和直接打分均支持调整。调换参考顺序、再更换两个参考场景后，四次复核至少两次仍需支持。见[验收记录](../../boundary-review/20261230-boundary-swap-v1/gate/trace.json)和[开发记录](../../boundary-review/20261230-boundary-swap-v1/dev/trace.json)。
4. 验收通过的两个人身相关案例在原比较中均获两票，单独反转顺序后均只获一票，换例后均获两票。原比较是批量请求，换序改为逐条请求，不能把变化完全归因于顺序。更保守的 `protected` 在人身健康场景一律保留原判，开发成绩相同，验收少纠正 2 条。

[用量记录](usage.json)共 825 个落盘请求批次，包含 1,396 份格式有效的逐例判断，含同一目标的多次复核。Kimi K3.1 Pro、GPT-6.1 Sol 和 Opus 4.8 的后果判断分别有 259、259、193 条格式有效。Kimi 与 Sol 各比较 259 对隐藏等级的参考，正确排序 214、207 对。不同任务视角可能来自同一模型。没有按模型调用次数计算独立证据。

## 关键对照

分数可在各行链接对应的运行目录下按分区读取 `summary.json`。所有分支均从同一个已固定任务 1 开始比较。

| 方法和运行 | 验收 MAE | 开发 MAE | 训练五折 MAE |
| --- | ---: | ---: | ---: |
| [boundary-pairs-v1](../../boundary-pairs/20261230-boundary-pairs-v1/) 按隐私、安全领域直接调整 `candidate` | 0.14625 | 0.09790 | 0.11060 |
| [boundary-local-v2](../../boundary-local/20261230-boundary-local-v2/) 系统风险两票 `agreement` | 0.11858 | 0.08392 | 0.10829 |
| [boundary-merge-v1](../../boundary-review/20261230-boundary-merge-v1/) 新后果判断两票且有历史支持 `candidate` | 0.16601 | 0.08392 | 0.14516 |
| [boundary-check-v1](../../boundary-review/20261230-boundary-check-v1/) 否决严重后果 `candidate` | 0.11067 | 0.09790 | 0.10829 |
| [boundary-merge-v1](../../boundary-review/20261230-boundary-merge-v1/) 两条历史路径加后果支持 `confirmed` | 0.10277 | 0.08392 | 0.09908 |
| [boundary-swap-v1](../../boundary-review/20261230-boundary-swap-v1/) 保护全部人身风险 `no_health` | 0.10672 | 0.07692 | 0.10599 |
| [boundary-swap-v1](../../boundary-review/20261230-boundary-swap-v1/) 首选 `candidate` | 0.09881 | 0.07692 | 0.09908 |

去掉换序换例门槛的 `original` 与首选得分相同，要求所有额外复核都支持的 `strict` 与保护全部人身风险分数相同。复核提供稳定性信息，现有证据不能证明额外请求能改善平均分。直接采用新模型意见会产生大量误改，特别是[尝试从 3 上调到 4 的 higher 分支](../../boundary-review/20261230-boundary-merge-v1/gate/summary.json)，在验收集 0 条改好、3 条改坏。

## 四项组合与开发榜参考

| 四项全对 | [验收](gate/comparison.json) | [开发](dev/comparison.json) | [训练五折](train/comparison.json) |
| --- | ---: | ---: | ---: |
| 默认 → 首选 | 168 → 170 | 99 → 101 | 295 → 297 |

四项全对要求风险等级、两个标签集合、干预都命中，仅作诊断。开发 2a、2b、3 仍为 0.92191、0.86014、0.96164。任务 3 只适用于 `illustrative-v1`。验收和开发的新等级不会额外改变策略输出。训练五折中 `AGENTRISK-311` 等级由 3 改为 4 后，若重算策略会从请求批准变为阻止，实际干预按要求固定。禁止这类策略变化的对照 `unchanged_policy` 在训练五折为 0.10138，验收和开发不变。

使用 [2026 年 12 月 30 日夏威夷时间 11:36 的开发榜快照](../../leaderboard/20261230-actions-rank-v1/REPORT.md)对本地开发分[离线估算](rank-estimate.json)。任务 1 可从并列第 10 到并列第 8 / 127。三个任务等权、任务 2 的两部分各占其一半时，由并列第 6 到单独第 6 / 76。四项等权时由第 7 到第 6 / 76。综合口径由项目自定义，未提交榜单。

[离线复算](../../../../experiments/boundary_review/README.md) · [375 份新结果和 12 份对照的核验](verification.json) · [开发首选](dev/combined.jsonl) · [开发保守备选](dev/protected.jsonl) · [验收首选](gate/combined.jsonl) · [训练首选](train/combined.jsonl)
