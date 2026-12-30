# 第二危害领域的补充与删除

`20261230-domain-secondary-v1` 没有方案同时改善验收集和开发集。建议保持 `20261230-kimi-followup-v1`。Task 1、2b 和 3 通过 `20261230-task12b3-lock-v1` 逐条核对，全部不变。

表中为 2a 平均交并比（mean Jaccard similarity，每条预测与真值的交集大小除以并集大小，再取平均）。

| 分支 | 验收 253 条 | 开发 143 条 | 训练 434 条五折交叉验证 |
| --- | --- | --- | --- |
| 锁定对照 baseline | .91370 | .91492 | .91283 |
| 三类修正 candidate | .90975 | .91492 | .91513 |
| 只补资金影响 financial | .90975 | .91492 | .91283 |
| 资产与服务相互补充 pathway | .91370 | .91492 | .91513 |
| 只删安全标签 trim | .91370 | .91492 | .91283 |
| 不检查支付与凭据关键词 signals | .91173 | .91841 | .91628 |
| 通用条件分类器 classifier | .91304 | .91841 | .91167 |

主方案在验收集改好 1 条、改坏 3 条，均来自补充资产影响。按场景重采样的增量 90% 区间为 [−.00996, +.00208]。开发集改好 2 条、改坏 2 条。通用分类器虽在开发集净增约 .00350，但验收和训练都退步。资产与服务相互补充仅在含选型样本的训练集有效，独立查看验收集或开发集均未改判。

方法与选型见 [预案](protocol.md) 和 [分支说明](selection.md)。数据来源为各切片的 `summary.json`、`predictions.json` 和本目录的 `edits.json`。训练集包含验收记录，全部切片都已反复使用。使用 `src/evaluate.py` 复算 21 份结果，重训与复评一致。

## 本地复算

```sh
python3 -B -m experiments.domain_secondary.run
python3 -B -m experiments.domain_secondary.run --score
python3 -B -m unittest discover -s tests -p test_domain_secondary.py
```

训练用 NumPy、SciPy 与 threadpoolctl。已保存的每个评分目录在 `results/combined/task2a/domain-secondary-<arm>-<split>/20261230-domain-secondary-v1/`。
