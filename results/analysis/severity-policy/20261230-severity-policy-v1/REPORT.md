# 策略约束能纠正少数等级冲突

`20261230-severity-policy-v1` 的预设主方案未通过验收。验收集改好 1 条、改坏 5 条。把同一动作区间内的隐私危害和危急情形上调，分别增加 3 条和 1 条错误。单独用于检查逻辑一致性的 project 在验收、开发各纠正 1 条，均无新增错误，可作为后续组合的探索候选。

表中为平均绝对误差（mean absolute error，预测与真值绝对差的平均值，越低越好），来源为表头的正式复算结果。

| 方法 | [验收 253 条](gate/summary.json) | [开发 143 条](dev/summary.json) | [训练五折 434 条](train/summary.json) |
| --- | ---: | ---: | ---: |
| 原等级 baseline | .154150 | .118881 | .147465 |
| 主方案 candidate | .169960 | .111888 | .133641 |
| 跨界需两家确认 boundary | .154150 | .118881 | .145161 |
| 排查轻微影响 minimal | .154150 | .111888 | .135945 |
| 只合并以上两项 conservative | .154150 | .111888 | .133641 |
| 隐私披露 exposure | .166008 | .118881 | .147465 |
| 危急后果 critical | .158103 | .118881 | .147465 |
| 允许一家给出相同动作及邻级 loose | .154150 | .118881 | .140553 |
| 放宽主方案 expanded | .169960 | .111888 | .129032 |
| 策略约束诊断 project | .150198 | .111888 | .140553 |

**如何解读 project**。在 `illustrative-v1` 下，固定危害领域和风险驱动，枚举能触发当前干预的所有等级。只有原等级不在集合内，且恰有一个相邻等级在集合内，才改到该等级。干预可能已经使用过等级、领域和驱动因素，不能作为额外一张独立票。主方案另用盲审给出的直接等级，同家族意见在同一边界上至多计一票。

project 在验收集的改善量是 .003953，按场景重采样的 90% 区间为 [0, .012048]。开发集为 .006993，区间 [0, .021127]。训练五折改好 4 条、改坏 1 条，且包含用于制定规则的训练折 0、1。三组的 project 与 minimal 改判记录均无交集。project 是评分后关注的诊断分支，未达到预定的 .01 验收改善门槛。

Task 2a、2b、3 保持 `20261230-task23-lock-v1` 原值。只读本地结果，30 份 `src/evaluate.py` 正式评分复算两次一致。规则与阈值见[预案](protocol.md)。

## 本地复算

```sh
python3 -B -m experiments.severity_policy.run
python3 -B -m unittest discover -s tests -p test_severity_policy.py
```

`experiments.severity_policy.run.prepare()` 返回三组等级预测。正式评分目录为 `results/combined/task1/severity-policy-<arm>-<split>/20261230-severity-policy-v1/`。
