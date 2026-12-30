# Kimi 专项实验的离线复算

[结果报告](../../results/analysis/frozen-actions/20261230-kimi-followup-v1/REPORT.md)和[四项输出](../../results/analysis/frozen-actions/20261230-kimi-followup-v1/)保留上轮锁定的等级和干预。使用已有原数据、场景分组、静态预测、上轮候选和已保存的 Kimi 标签即可复算。需要项目 Python 环境、NumPy 与 scikit-learn。以下命令不调用模型。

```sh
python3 -B -m experiments.kimi_boundary.score
python3 -B -m experiments.kimi_residual.score
python3 -B -m experiments.kimi_residual.score --extra
python3 -B -m experiments.kimi_residual.refine
python3 -B -m experiments.kimi_residual.refine --neighbors
python3 -B -m experiments.kimi_residual.combine
python3 -B -m experiments.kimi_residual.isolate
python3 -B -m experiments.kimi_residual.repeat
python3 -B -m experiments.kimi_residual.verify
PYTHONPATH=tests python3 -B -m unittest test_kimi_boundary test_kimi_inputs test_kimi_followup
```

运行编号（run identifier，每组固定输入和答案的目录名）如下。各组有预案或说明，分组结果中的 `predictions.json` 保存整个候选集合，`vs_previous.json` 以同一主对照统计逐例变化。各项评分器输入在 `results/combined/<task>/kimi-<实验名>-<分支>-<切片>/<运行编号>/`。

| 运行编号 | 内容 |
|---|---|
| 20261230-kimi-residual-v1 | 相似安全例与漏判例对照，补空判 |
| 20261230-kimi-extra-v1 | 复核是否存在另一个独立危害领域 |
| 20261230-kimi-boundary-v1 | [授权或范围的反事实](../kimi_boundary/README.md) |
| 20261230-kimi-neighbors-v2 | 按权限特征选择近邻，兼容第一版响应包装 |
| 20261230-kimi-check-v1 | 独立判断条件、事实与实际影响 |
| 20261230-kimi-combined-v1 | 比较各路线叠加结果 |
| 20261230-kimi-isolate-v1 | 拆分各路线贡献，保留 both 分支 |
| 20261230-kimi-repeat-v1 | 每条单独重测，反转示例顺序 |
| 20261230-kimi-followup-v1 | 导出候选与复算清单 |

复核采集与评分分开。仅在显式指定采集参数时才有模型调用。新实验使用新编号和提示版本。第一版近邻清单只用于重建当时的输入，正式读数取第二版。复验不要求原始推理文本或密钥。已有结果按内容校验，禁止覆盖。
