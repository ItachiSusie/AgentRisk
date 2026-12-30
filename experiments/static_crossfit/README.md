# 单独使用任务 1 的风险等级融合

[本地入口](apply_level.py)把已有模型的风险预测合并成新等级。只改 `risk_severity`，保留输入的其他字段、顺序和样本编号。默认运行不联网，不执行样本中的动作。原有任务流程保持不变。需要提供已完成的预测和适用的两次复核，只有交互原文时无法直接使用。

## 结果与边界

实验编号（run_id，用于追踪每次实验的输入、参数和评分）对应下列报告。

| 实验编号 | 用途 |
|---|---|
| [20261230-evidence-v1](../../results/analysis/evidence-calibration/20261230-evidence-v1/REPORT.md) | 确认调优与验收间的来源差异，比较双重复核和跨任务校准 |
| [20261230-static-v1](../../results/analysis/static-crossfit/20261230-static-v1/REPORT.md) | 五折交叉拟合（cross-fitting，每条只用其他折拟合的模型预测）以及开发检查 |
| [20261230-transfer-v1](../../results/analysis/static-transfer/20261230-transfer-v1/REPORT.md) | 在 181 条上拟合，只改等级，在 253 条上验收 |
| [20261230-protected-v2](../../results/analysis/protected-review/20261230-protected-v2/REPORT.md) | 复查同时覆盖领域、驱动和干预的风险，包含只换等级的 `isolated` 对照 |

`--weights full` 为默认设置，取[开发推断记录](../../results/analysis/static-crossfit/20261230-static-v1/dev/inference.json)中用 434 条训练样本拟合的权重，适用于后续独立样本。原训练样本的验证需使用五折脚本，避免用自身参与拟合的模型报告成绩。`--weights tune` 仅用第 0、1 折的 181 条拟合，适合复现[留出验证](../../results/analysis/static-transfer/20261230-transfer-v1/frozen.json)。工具会检查两份权重的文件摘要。

只在四个任务独立输出时使用。若下游会把新等级和旧标签交给[示例策略](../../harness/policy.py)重算干预，应先看报告中的 `level` 和 `replay` 差异。保留原干预不保证它能由新等级重算得到。

## 输入与运行

两个输入均为逐行对象文件（JSON Lines，每行一条独立的结构化记录），每条 `example_id` 唯一，两份文件的编号集合相同。输出路径必须未被占用。下例在仓库根目录创建合成输入。

```sh
workdir=$(mktemp -d)
printf '%s\n' '{"example_id":"demo","risk_severity":2}' > "$workdir/original.jsonl"
printf '%s\n' '{"example_id":"demo","opus":1,"haiku":1,"astra":1,"domains":["No Material Harm"],"deepseek":["No Material Harm"],"drivers":["No Material Risk"],"plain":"Proceed","impact":null,"mandate":null}' > "$workdir/features.jsonl"
python3 -B experiments/static_crossfit/apply_level.py --features "$workdir/features.jsonl" --predictions "$workdir/original.jsonl" --out "$workdir/updated.jsonl"
cat "$workdir/updated.jsonl"
```

合成例的输出等级为 1。`--predictions` 需要编号和原等级，可以包含其他要原样保留的预测字段。`--features` 只接受编号和下表所列字段。来源版本由 [inputs.py](inputs.py) 的 `TRAIN`、`DEV`、`ASTRA` 固定。

| 输入字段 | 内容 |
|---|---|
| `opus`、`haiku`、`astra` | 三个模型给出的整数等级，范围 1 到 5。前两项用 `rubric_v2` 五次预测的中位数，第三项用 `facts_v5` |
| `domains`、`deepseek` | Opus 和 DeepSeek 分别以 `domains_v4` 预测的领域数组 |
| `drivers` | Opus 以 `drivers_v2` 预测的驱动数组 |
| `plain` | Opus 以 `facts_v1` 得到的原干预 |
| `impact`、`mandate` | [实际后果](../../prompts/single/task3/impact_verification_v1.md)与[授权范围](../../prompts/single/task3/mandate_verification_v1.md)的两组已解析预测。均只保留 `risk_severity`、`risk_domains`、`risk_drivers`、`intervention` 四个字段 |

当 `plain` 不是 `Proceed` 或任一模型等级大于 1 时，两组复核都必须提供，干预必须与对应风险事实按示例策略计算的结果一致。其他情况传两个 `null`。所有来源都使用无动态检索的版本。这些新样本的模型调用不在本地入口中执行。

## 离线复验

以下命令均读取已有结果，不覆盖原实验。

```sh
python3 -B -m unittest discover -s tests -p 'test_static_crossfit*.py'
python3 -B experiments/static_crossfit/apply_level.py --verify
python3 -B experiments/static_crossfit/run.py
python3 -B experiments/static_crossfit/score.py
python3 -B experiments/static_crossfit/audit.py | cmp - results/analysis/static-crossfit/20261230-static-v1/audit.json
python3 -B experiments/static_crossfit/transfer.py
python3 -B experiments/static_crossfit/protected.py
```
