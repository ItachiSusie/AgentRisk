# 逐领域判断是否改判

**保留原方案。** 本次运行 `20261230-domain-refine-v1` 的主候选和后续 [成对比较](../20261230-domain-pairs-v1/REPORT.md) 都没过预设门槛。任务 2a 单独评分，任务 1 等级只在末端限制改判，未读取参考干预作判断，也未重算任务 1 或 3。

下表是平均杰卡德相似度（mean Jaccard similarity，逐条计算标签交集占并集的比例后取平均）。验收集（gate，调优 181 条后评剩余 253 条）和训练五折交叉验证（five-fold cross-validation，每次留一折验证）有样本重叠。开发集（development set，单独提供的 143 条）使用 434 条训练样本拟合。历史验收结果此前可见，结论属探索。

| 方法 | 验收 253 | 训练五折 434 | 开发 143 |
|---|---:|---:|---:|
| 当前 any | 0.90777 | 0.90822 | 0.91492 |
| 早先 prior | 0.90119 | 0.90131 | 0.91492 |
| 主候选 candidate | 0.89789 | 0.90438 | 0.88695 |
| 只增补 add | 0.90777 | 0.91052 | 0.90443 |
| 只修正 correct | 0.89789 | 0.90207 | 0.89744 |
| 要求完整答案支持 exact | 0.90119 | 0.90899 | 0.89044 |
| 无保护 free | 0.89065 | 0.89094 | 0.88228 |
| 去掉近邻 no-text | 0.89789 | 0.89977 | 0.89044 |
| 原五路拟合 original | 0.89460 | 0.90015 | 0.89161 |
| 旧版补金融或隐私 finance | 0.90777 | 0.91052 | 0.90793 |
| 旧版补任意领域 broad | 0.90975 | 0.91283 | 0.90443 |

分数取自同目录 `{gate,train,dev}-summary.json` 的 `arms`。两份对照来自 `results/analysis/cross-task/20261230-consistent-v1/<split>/predictions.json`。本次主候选相较 any 在验收集改 17 条，8 条改善、8 条退步、1 条得分不变。平均差 −0.00988，90% 场景配对自助区间（paired cluster bootstrap，每次整组重抽并比较同批预测）为 [−0.02872, +0.00818]。相对 prior 差 −0.00329。原门槛要求相对 any 增加至少 0.01、区间下界为正、开发方向一致。旧版补报 broad 的验收增益只有 0.00198，开发下降 0.01049。

## 限制与误差

此前五路静态判断之外，本次补入相同提示词的 Opus v1 无示例预测（zero-shot，不提供训练示例）及无示例修复判断，运行编号为 `20261202-160700`、`20261202-182900` 和 `20261230-repairs-v1`。静态触发的专家、后果与授权判断仍归同一模型家族。相似场景只在拟合集检索，排除同场景全部样本。any 继承已有检索结果，只用于最终决策和对照，不能将整体称为完全隔离检索的测试。

验收 any 漏报金融 7 个、安全 7 个、运营 6 个、法律 5 个、隐私 2 个、健康 1 个。误报金融 6 个、安全 5 个，简单放宽这两项也会引入错误。详见 `gate-summary.json` 的 `arms.any.by_label`。

[验收后覆盖诊断](coverage.json) 对照 37 条错误样本。24 条有静态来源给出完整正确答案，另 3 条正确标签均在各来源的并集中。剩余 10 条即使合并所有静态结果也找不齐。以漏报的 28 个实质危害标签为单位，11 个没有任何来源命中，10 个只有一个模型家族命中，仅 7 个有两个或以上家族支持。该诊断只用于解释已有结果。

## 复算

工作树根目录用 Python 3.12.14、NumPy 2.6.0、scikit-learn 1.10.0 验证。拟合需要含 `cache/joint-vs-separate` 的本地主检出；仅评分无需缓存。模型文件哈希、每次拟合与验证的编号见 `frozen.json`。核对已保存的预测后才评分，运行不会覆盖不同内容。两个实验共 63 份正式结果均已重复复算。对每个方案按 163、272、95 个场景组无条件配对重抽 5,000 次，随机种子 731。

```sh
python3 -B experiments/domain_refine/run.py --cache-root "${CACHE_ROOT:-$PWD}"
python3 -B experiments/domain_refine/run.py --score
python3 -B experiments/domain_refine/diagnose.py
python3 -B -m unittest discover -s tests -p test_domain_refine.py
```

评分调用 `src/evaluate.py`，正式目录为 `results/combined/task2a/domain-refine-<方法>-<split>/20261230-domain-refine-v1/`。其中 `split` 为 gate、train 或 dev。scikit-learn 1.10 对旧参数 C 提示将来弃用，复跑结果一致。
