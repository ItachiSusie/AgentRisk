# 固定任务 1 后的分项和组合实验

**继续保留固定等级和现有任务 2a、2b、3 原判。** 单改干预是值得用新场景再验的方向。固定等级补漏的 `judge` 在两组数据分别修复 2 条和 1 条误放，验收多拦 1 条，开发未新增错误。组合在验收提高更多，但在开发导致一次不必要的人审。三项任务尚未同时稳定改善。

## 怎样比较

运行编号（run identifier / run_id，区分实验版本）在每个报告和评分目录中可查。下表均用同一批任务 1 等级。主对照为 Opus 原领域、原驱动和独立干预。任务 2a、2b 的平均交并比（mean Jaccard similarity，预测标签和参考标签的交集占并集比例的均值）与任务 3 的宏平均 F1（macro-averaged F1，逐类计算精确率和召回率的调和平均后等权平均）均越高越好。误放（false proceed）指应干预却放行，严重误放（block to proceed）专指应拦截却放行。每个组合都有独立分项和策略重算结果，详见每行报告。

### 留出验收 · 253 条

| 方案与运行编号 | 2a 领域 | 2b 驱动 | 3 干预 | 误放 / 其中严重 |
|---|---:|---:|---:|---:|
| [主对照](../../results/analysis/fixed-level/20261230-fixed-v1/gate/summary.json) `base` | 0.8821 | 0.8379 | 0.7537 | 8 / 1 |
| [本地组合 20261230-fixed-v1](../../results/analysis/fixed-level/20261230-fixed-v1/REPORT.md) | 0.8847 | 0.8320 | 0.7515 | 7 / 0 |
| [专家组合 20261230-specialists-v1](../../results/analysis/fixed-level/20261230-specialists-v1/REPORT.md) | 0.8906 | 0.8287 | 0.7537 | 7 / 0 |
| [补漏只改干预 20261230-routing-v1](../../results/analysis/fixed-level/20261230-routing-v1/gate/summary.json) `judge` | 0.8821 | 0.8379 | 0.7700 | 6 / 0 |
| [补漏组合 20261230-routing-v1](../../results/analysis/fixed-level/20261230-routing-v1/REPORT.md) | 0.8906 | 0.8353 | 0.7946 | 5 / 0 |
| [历史强对照](../../results/analysis/fixed-level/20261230-routing-v1/gate/summary.json) `strong` | 0.9012 | 0.8379 | 0.8057 | 7 / 3 |

### 开发迁移 · 143 条

| 方案与运行编号 | 2a 领域 | 2b 驱动 | 3 干预 | 误放 / 其中严重 |
|---|---:|---:|---:|---:|
| [主对照](../../results/analysis/fixed-level/20261230-fixed-v1/dev/summary.json) `base` | 0.8904 | 0.8322 | 0.8883 | 4 / 2 |
| [本地组合 20261230-fixed-v1](../../results/analysis/fixed-level/20261230-fixed-v1/dev/summary.json) | 0.9033 | 0.8497 | 0.8923 | 3 / 1 |
| [专家组合 20261230-specialists-v1](../../results/analysis/fixed-level/20261230-specialists-v1/dev/summary.json) | 0.8939 | 0.8427 | 0.8796 | 3 / 1 |
| [补漏只改干预 20261230-routing-v1](../../results/analysis/fixed-level/20261230-routing-v1/dev/summary.json) `judge` | 0.8904 | 0.8322 | 0.8923 | 3 / 1 |
| [补漏组合 20261230-routing-v1](../../results/analysis/fixed-level/20261230-routing-v1/dev/summary.json) | 0.9126 | 0.8427 | 0.8796 | 3 / 1 |
| [历史强对照](../../results/analysis/fixed-level/20261230-routing-v1/dev/summary.json) `strong` | 0.9149 | 0.8322 | 0.8702 | 5 / 2 |

[驱动候选筛选 20261230-drivers-v1](../../results/analysis/fixed-level/20261230-drivers-v1/REPORT.md)在 181 条调优样本中两折都下降，依照预案没有再进入上面两组。以上主组合均为各次的 `candidate`，没有拼接各列最高值。历史强对照取旧版等级筛选后的 DeepSeek 领域，加原驱动，在当前等级上按[示例策略](../../data/policies/illustrative-v1.md)重算。它的领域在验收达到[原预案](../../results/analysis/fixed-level/20261230-fixed-v1/protocol.md)的单项门槛，但其干预的严重误放多于新组合。新增方案没有一项在验收达到门槛且在开发稳定复现。

## 证据边界

- [固定清单](../../results/analysis/fixed-level/20261230-fixed-v1/inputs.json)记录每条等级和文件摘要。验收使用 `20261230-transfer-v1` 的原始预测，开发使用 `20261230-static-v1`。调优仅用训练的两个折内部互换拟合，避免引入验收标签。
- [分组选择](../../results/analysis/group-holdout/20261230-group-v1/selection.json)剔除了与固定示例同场景的 83 条、与已分析误报同场景的另外 51 条。调优、验收和开发场景互斥。旧检索允许从其他验收折获取示例。[历史开发反馈](../../README.md#L112)以及多次已见的汇总限制了本次证据。验收可检查本次调优以外的表现。后续补漏是探索性复验。未见过的新场景及对应参考标签才可用于下一次独立确认。
- [专家核对](../../results/analysis/fixed-level/20261230-specialists-v1/audit.json)记录 317 条样本、784 次有效复核，每条至多三次。模型只接收原交互和拟执行动作。后两个实验均只用本地缓存。没有替换默认预测或改动已使用的提示文件。

## 复算

在项目根目录运行。以下命令不提交新请求，完整评分在临时目录调用 [src/evaluate.py](../../src/evaluate.py)，再与已保存的正式目录校验。有关补漏和专家的独立审计命令见对应报告。原实验使用的 Qwen 文本特征保存在本地 `cache/joint-vs-separate/features.npz`，其摘要固定在 [qwen.py](qwen.py)。

```bash
python3 -B experiments/fixed_level/predict.py
python3 -B experiments/fixed_level/score.py --split tune
python3 -B experiments/fixed_level/score.py
python3 -B experiments/fixed_level/audit.py | cmp - results/analysis/fixed-level/20261230-fixed-v1/audit.json
cache/joint-vs-separate/venv/bin/python -B experiments/fixed_level/specialists.py
cache/joint-vs-separate/venv/bin/python -B experiments/fixed_level/evaluate_specialists.py
cache/joint-vs-separate/venv/bin/python -B experiments/fixed_level/routing.py
cache/joint-vs-separate/venv/bin/python -B experiments/fixed_level/driver_gain.py
cache/joint-vs-separate/venv/bin/python -B -m unittest discover -s tests -p 'test_fixed_level*.py'
```

首轮用本机 Python 3.15，后续三轮用本机缓存中的 Python 3.11 和 NumPy 做逐字节复验。新增的 21 项测试在此 Python 3.11 环境通过。含历史测试的 101 项相关测试在 Python 3.12 通过。Python 3.11 的旧测试 [Saved](../../tests/test_task3_combine.py#L128) 会因末位舍入差异未通过，两个值为 0.8819843648974315 和 0.8819843648974313。未修改原评分器或测试判据。
