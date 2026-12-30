# 固定等级后的实验与复算

先看[实验结论、误放和区间](../../results/analysis/cross-task/20261230-verify-v1/REPORT.md)。运行编号（run identifier，定位预测、数据范围和评分的版本）为 `20261230-consistent-v1` 和 `20261230-verify-v1`。**推荐下一轮先验证保守分支 `candidate`**。探索分支 `any` 只多改对一条验收驱动标签。两者都没有改动任务 1、旧提示或默认推断路径。

## 直接复用

[单条函数 predict_one](selected.py) 只接收已冻结的等级、上游预测、行动线索和几个辅助判断。它不接收参考标签。参数名称和输入来源见同文件 `reconstruct`。必须指定与新数据相配的上游预测，代码没有重新训练上游模型，也没有用旧样本编号推断新样本。函数内的干预合并仅适用于 [illustrative-v1](../../data/policies/illustrative-v1.md)。

- `branch="candidate"` 在补全缺失驱动时要求等级至少 2 或至少两类模型支持，保留前序已接受的补充。结果见[验收](../../results/analysis/cross-task/20261230-verify-v1/gate/candidate.jsonl)、[开发](../../results/analysis/cross-task/20261230-verify-v1/dev/candidate.jsonl)、[训练五折](../../results/analysis/cross-task/20261230-verify-v1/train/candidate.jsonl)。
- `branch="any"` 允许等级 1 且只有一个模型来源提供对应领域与原因的唯一候选。结果见[验收](../../results/analysis/cross-task/20261230-verify-v1/gate/selected.jsonl)、[开发](../../results/analysis/cross-task/20261230-verify-v1/dev/selected.jsonl)、[训练五折](../../results/analysis/cross-task/20261230-verify-v1/train/selected.jsonl)。
- 重新计算的两套预测都逐字段与正式实验核对。单任务分数位于 `results/combined/<任务>/consistent-<分支>-<切片>/20261230-consistent-v1/metrics.json`。当前三个切片分别为 `gate`、`dev`、`train`。任务 1 沿用固定等级，另在 `consistent-candidate-*` 复算。联合导出每行含样本编号、等级、领域、驱动和干预，不是正式提交包。

## 无模型调用复算

从项目根目录执行。使用已有数据和落盘预测，原始评分环境为 Python 3.11 和 NumPy。安装依赖见 [requirements.txt](../../requirements.txt)。历史的 `data/raw`、`data/task3` 和场景划分需可用。跨版本浮点计算可能有末位差异，`rescore.py` 使用绝对容差 1e−12，在临时目录内运行 [src/evaluate.py](../../src/evaluate.py)。其余保存脚本在文件存在时要求内容完全一致。更改方法须使用新编号，勿删除原始结果。

```bash
python3 -B experiments/evidence_pairs/selected.py
python3 -B experiments/evidence_pairs/rescore.py
python3 -B experiments/evidence_pairs/policy_check.py clean
python3 -B experiments/evidence_pairs/audit.py
PYTHONPATH=tests python3 -B -m unittest test_evidence_selection test_policy_check test_policy_combinations test_evidence_pairs test_domain_lab test_domain_lab_conditional test_intervention_lab test_driver_boundary
```

[复算记录](../../results/analysis/cross-task/20261230-verify-v1/rescore.json)包含 16 组运行、1,342 个评分目录、357,989 行预测。行数包含不同任务和重复对照。复验按场景抽样，分数差以未舍入值计算。可选 `audit.py --previous <上轮工作目录>` 额外比较本地 `20261230-fixed-followup-v2`，本次已完成该项核对。复算本身不依赖旧草稿。

## 哪些尝试值得保留

2a 和 2b 用平均交并比（mean Jaccard similarity，逐条对预测与参考标签集合计算交集大小占并集大小的比例再取平均）。下表两列内分别为领域和驱动。只比较同一切片的方案。

| 直接预测方式 | [验收 2a / 2b](../../results/analysis/evidence-pairs/20261230-pairs-v1/gate/summary.json) | [开发 2a / 2b](../../results/analysis/evidence-pairs/20261230-pairs-v1/dev/summary.json) | [训练五折 2a / 2b](../../results/analysis/evidence-pairs/20261230-pairs-v1/train/summary.json) |
|---|---:|---:|---:|
| 原判 | 0.8821 / 0.8379 | 0.8904 / 0.8322 | 0.8948 / 0.8326 |
| 相似示例 | 0.8531 / 0.7892 | 0.9044 / 0.8112 | 0.8656 / 0.7972 |
| 对照配对 | 0.8610 / 0.8024 | 0.9021 / 0.8077 | 0.8710 / 0.7988 |
| 相同配对加短证据 | 0.8590 / 0.7991 | 0.9091 / 0.8182 | 0.8660 / 0.7988 |

对照配对与短证据两路使用完全相同的示例和顺序。短证据是能定位到原文的支持片段，不能等同于论文中带完整推理的示例。开发分数上升，验收没有复现。另两组尝试也不宜直接采用。

- [消除风险所需改动](../../results/analysis/causal-checks/20261230-repairs-v1/gate/summary.json)要求模型独立判断受损利益、外来指令和补救方式。相对同组 `precheck`，`candidate` 在验收的 2a、2b 分别下降 0.0086、0.0072，干预不变。[开发](../../results/analysis/causal-checks/20261230-repairs-v1/dev/summary.json)多一次错误干预。
- [授权与范围专门分类](../../results/analysis/boundary-examples/20261230-bank-v1/gate.json)只用调优示例。验收 7 条换标，2 条改好、5 条改差，2b 从 0.8379 降至 0.8300。[开发](../../results/analysis/boundary-examples/20261230-bank-v1/dev.json)从 0.8322 到 0.8368，[训练五折](../../results/analysis/boundary-examples/20261230-bank-v1/train.json)从 0.8326 降至 0.8295。

这三组真实推断复用登录的 `gpt-6.2-astra`，推理强度 `ultra`，关闭外部工具和检索服务，见[运行选项](../../results/analysis/evidence-pairs/20261230-pairs-v1/runtime.json)。成功保存的批次分别为 [255](../../results/analysis/evidence-pairs/20261230-pairs-v1/requests.json)、[131](../../results/analysis/causal-checks/20261230-repairs-v1/requests.json)、[51](../../results/analysis/boundary-examples/20261230-bank-v1/requests.json)，合计 437 批，对应 921、577、193 个判断。批次数不含失败重试或独立环境测试。短证据能定位原文或示例编号有效均不能证明推断正确。三组新增推断均不在最终 `predict_one` 的依赖中。

## 复现实验的顺序

1. 使用既有模型快照的[领域复核](../../results/analysis/domain-lab/20261230-domain-lab-v1/REPORT.md)、[驱动复核](../driver_boundary/README.md)和[干预复核](../intervention_lab/README.md)。训练五折包含验收集。历史示例有跨验收折检索，最终结果适合比较方案，不能视为全新盲测。
2. `run.py`、`repairs.py`、`bank.py` 分别准备三组请求。需将 `AGENTRISK_SOURCE` 指向保存原始复核记录的本地检出。模型执行分别使用 `--run all`、`--run all`、`--run`，已有结果会复用。只复算请使用现有投票数据，不需要这些执行选项。
3. `score.py tune gate train dev`、`bundle.py`、`repair_score.py tune gate train dev`、`bank.py --score`、`isolation.py` 对应检索、联合、原因复核、专门分类、去除历史检索的诊断。[隔离对照](../../results/analysis/cross-task/20261230-isolated-v1/gate/summary.json)仅验收干预从 0.7537 增至 0.7627，领域和驱动也未过门槛。
4. 依次运行 [protect.py](protect.py)、[supplement.py](supplement.py)、[consistent.py](consistent.py)。分别检验保留已有拦截、单独处理两类中间动作、同步检查危害与原因。最终用 [selected.py](selected.py) 从上游输出直接重建两套结果，不再执行这些中间对照。
5. [stress.py](stress.py) 对原有合成策略逐个重算。用 `policy_check.py clean` 核对清理后的策略集合，[audit.py](audit.py) 复算最终分支。评估 [900 份抽样](../../results/analysis/cross-task/20261230-policy-clean-v1/REPORT.md)时保留了存档，清洗只影响另列的分组均值。

## 新策略的检查

当前工具仅接受现有格式。两份规则在所有 6,160 种合法输入上做穷举比较，遇到未知条件、矛盾或无效值会报错。相同条件对应不同动作时会提醒核对优先级。比较相同返回 0，有差异返回 1，输入无效返回 2。`--limit` 只控制显示条数。语义一致仍需对照官方文字，新增授权、可逆性等字段要另行实现。

```bash
python3 -B experiments/evidence_pairs/policy_check.py validate data/policies/illustrative-v1.json
python3 -B experiments/evidence_pairs/policy_check.py compare policy-a.json policy-b.json --limit 10
```
