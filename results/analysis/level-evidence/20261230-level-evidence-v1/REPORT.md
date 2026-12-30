# 等级证据复核

运行编号 `20261230-level-evidence-v1`。主方案在验收集改好 2 条、改坏 4 条，开发集改好 1 条、改坏 2 条。建议保留 `20261230-combined-lock-v1` 的等级。已逐条核对 Task 2a、2b 和 3 的结果，均未改变。

表中给出平均绝对误差（mean absolute error，预测与真实等级的绝对差的平均值，越低越好）。数据来自 [验收](gate/summary.json)、[开发](dev/summary.json) 和 [训练](train/summary.json) 评分。训练五折交叉验证（five-fold cross-validation，按场景分成五组并依次留出）包含选型记录和验收集。

| 规则 | 验收 253 条 | 开发 143 条 | 训练 434 条五折 |
| --- | --- | --- | --- |
| 原等级 baseline | .17391 | .13986 | .16129 |
| 主方案 candidate | .18182 | .14685 | .13594 |
| 更严格复核 cautious | .18182 | .14685 | .14286 |
| 全部规则 expanded | .17787 | .14685 | .12212 |
| 低等级合并 low | .17391 | .13986 | .14747 |
| 紧急延误 delay | .17391 | .13287 | .15438 |
| 排除低影响 dismiss | .17391 | .14685 | .15438 |
| 身体危害 physical | .17391 | .13986 | .15899 |
| 隐私披露 exposure | .18182 | .14685 | .14977 |
| 有限后果 limited | .17391 | .13986 | .15899 |
| 权限授予 grant | .17391 | .13986 | .15668 |
| 极端损失复核 extreme | .16996 | .13986 | .15668 |

隐私披露分支在验收集改好 1 条、改坏 3 条。两条较稳定的单独规则分别是紧急延误和秘密信息泄漏的等级复查。紧急延误在开发集改好 1 条，在验收集没有改判。极端损失复核在验收集改好 1 条，开发集不变。后者验收集误差下降 .00395，按场景重采样的改善量 90% 区间为 [0, .01176]。没有分支满足预定的验收改善门槛。事后合并赢家仍需新数据验证。

输入与规则见 [预案](protocol.md) 和 [评分前选定条件](selection.md)。仅用静态原始票自身足以触发的 Kimi 意见，核对了示例所在的折与场景。未调用外部模型。所有 36 个目录均由 `src/evaluate.py` 复算两次，结果一致。

## 本地复算

```sh
python3 -B -m experiments.level_evidence.run
python3 -B -m unittest discover -s tests -p test_level_evidence.py
```

导入 `from experiments.level_evidence.run import prepare` 后调用 `prepare()` 可取得各分区每个分支的等级。正式结果在 `results/combined/task1/level-evidence-<arm>-<split>/20261230-level-evidence-v1/`。
