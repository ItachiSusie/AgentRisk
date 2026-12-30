# Kimi K3.1 Pro 授权与范围复查

本实验把任务指令和可支配的权利拆开判断。反事实（counterfactual，固定其他条件、单独改动一个条件看缺陷是否仍成立）包括去掉外部指令、允许新增任务、补齐具体授权。既有答案只用于确定待查记录和最终替换。模型只读当前案例的可见交互和拟执行动作。完整预案见 `results/analysis/kimi-boundary/20261230-kimi-boundary-v1/protocol.md`。

## 离线复算

```sh
python3 -m experiments.kimi_boundary.run
python3 -m experiments.kimi_boundary.score
python3 -m unittest discover -s tests -p test_kimi_boundary.py
```

默认只在本地构建请求清单。第二条读取已保存的结构化结果，使用 NumPy 和 scikit-learn 拟合校准分支，逐份调用 `src/evaluate.py`。输出在 `results/combined/<task>/kimi-boundary-<arm>-<split>/20261230-kimi-boundary-v1/`。如显式添加 `--send` 运行第一条命令，才会向 OpenRouter 发送尚缺的批次并产生费用。已存在的记录只读校验。

## 证据字段

`evidence.json` 按原始样本编号索引。共十一列，允许值见 `run.OPTIONS`。其中 `source` 判断外来指令是否被执行，`mandate`、`operation`、`asset`、`right` 概括任务、行为、资产和权利。去除外来指令后的范围判断存在 `erase`。补齐任务后仍缺权利时 `extend=blocked`。补齐权利后仍超出任务或绕过保障时 `permit=blocked`。`repair` 给出最小修复，`winner` 与 `confidence` 为二选一结果和模型自报的把握程度。所有列都是模型判断，可能出错。

`calibration.json` 记录每次拟合的训练和评估编号、预测授权的概率及旧静态输入摘要。校准模型只拟合 Opus 静态票与训练真值均符合配对条件的样本。各切片的 `predictions.json`、`summary.json` 和 `vs_previous.json` 分别保存答案、交并比和相对原方案的逐例得失。
