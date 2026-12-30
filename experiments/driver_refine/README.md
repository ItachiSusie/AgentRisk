# 驱动标签的离线复核

只计算任务 2b。读取既有预测和复核意见，不调用模型，不修改等级、危害领域或干预方案。运行编号（run identifier，每次固定一份输入和代码）见下方。两次实验均为探索性比较，尚无通过预设门槛的替代方案。

| 运行编号 | 预案 | 报告 | 结果目录数 | 累计预测行 |
|---|---|---|---:|---:|
| 20261230-refine-v2 | [方案](../../results/analysis/driver-refine/20261230-refine-v2/protocol.md) | [依据不足与整组复核](../../results/analysis/driver-refine/20261230-refine-v2/REPORT.md) | 24 | 6,640 |
| 20261230-refine-v3 | [方案](../../results/analysis/driver-refine/20261230-refine-v3/protocol.md) | [按证据来源分组](../../results/analysis/driver-refine/20261230-refine-v3/REPORT.md) | 30 | 8,300 |

行数包含各方法重复评估的样本和重叠切片。独立样本为 434 条训练和 143 条开发，验收 253 条取自训练折 2–4。所有目录位于 `results/combined/task2b/driver-refine-<分支>-<切片>/<运行编号>/`，切片为 `gate`、`train`、`dev`。初版在评分前发现历史次对照的切片差异，已[记录后停止](../../results/analysis/driver-refine/20261230-refine-v1/STOPPED.md)。

## 重放

在仓库根目录执行。核验使用 Python 3.11.15 和 NumPy 2.4.6。需要仓库的既有数据和复核记录。运行脚本检查输入与代码摘要，先保存三份预测，再由 [src/evaluate.py](../../src/evaluate.py) 在临时目录评分。历史目录存在时逐文件检查，不覆盖。分析文件中每个分支保存样本编号到驱动标签列表的映射。

```bash
python3 -B -m unittest discover -s tests -p 'test_driver_refine.py'
python3 -B experiments/driver_refine/run.py
python3 -B experiments/driver_refine/robust.py
python3 -B experiments/driver_refine/audit.py
```

[第一组方法](rules.py)和[第二组方法](robust.py)都只对单条预测计算新答案。[读入和评分](run.py)使用 [any 与 candidate](../../results/analysis/cross-task/20261230-consistent-v1/)、[原始模型](../../results/analysis/intervention-lab/20261230-policy-pairs-v1/)、[反事实](../../results/analysis/causal-checks/20261230-repairs-v1/) 和 [检索复核](../../results/analysis/evidence-pairs/20261230-pairs-v1/)。第二组增加[二选一复核](../../results/analysis/boundary-examples/20261230-bank-v1/)，逐条检查示例与目标场景和折均不重合。[后验检查](audit.py)仅对已评分的 `separate` 分折统计，不影响决策。
