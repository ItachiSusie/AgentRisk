# 多模型标签分类器

运行编号（run_id，固定同一组输入、输出和方法）为 `20261230-family-crossfit-v1`。本预案在四家独立票齐备前确定。输入只有 Kimi、Gemini、GLM、Sonnet 的盲标结果，以及 Opus、DeepSeek 的既有零样本（zero-shot，不提供已标注示例）预测。DeepSeek 只提供领域票。固定标签词表，排除原始文本、样本编号、旧动态检索结果和旧候选的对错。Task 1、3 沿用 `20261230-task13-lock-v1`。

## 评分前约定

- 主实验 `coupled` 使用条件逻辑回归（conditional logistic regression，在一条输入的全部合法标签集合中分配概率），综合各家的标签、集合大小、两项任务间的共现与无风险判断。用预测分布计算期望交并比（Jaccard，两个集合交集与并集的大小之比），选择期望最高的答案。
- 同法对照 `blind` 只给四家新票，`separate` 去掉另一任务的信息，`static` 只给原有零样本票。所有训练固定二次正则强度 1，不以切片得分定超参数。
- 分类器输出冻结后才读取 `20261230-label-followup-v1` 作为主对照 previous，另复评 any。单列 `guard` 模拟谨慎修正，至少三家新票完全赞同 coupled 且其预期交并比比 previous 高出至少 0.35 才替换。guard 继承旧答案的局限，不能用来判断新分类器的独立表现。
- 严格隔离场景。验收集（gate，253 条）只用剩余 181 条拟合。开发集（development set，143 条）使用训练集 434 条。训练集按原五折交叉验证（cross-validation，每条只用该条所在折之外的训练样本）。验收集是训练集的一部分。
- 按任务分别比较，沿用 `20261230-blind-v1` 的标准，验收集平均交并比提升至少 0.01 且按场景重采样 5,000 次的 90% 区间下界为正，再看开发集是否同向。已有切片曾用于选型，不能代替新数据验证。
- 逐份调用 `src/evaluate.py`，结果位于 `results/combined/<task>/family-crossfit-<arm>-<split>/20261230-family-crossfit-v1/`。

## 本地复算

```sh
python3 -m experiments.family_crossfit.run
python3 -m experiments.family_crossfit.run --score
python3 -m unittest discover -s tests -p test_family_crossfit.py
```

首条命令只读落盘预测，使用 NumPy 和 SciPy 训练，不会发起在线请求。第二条跳过训练，复算冻结结果。
