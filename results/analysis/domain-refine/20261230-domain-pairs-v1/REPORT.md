# 直接比较静态候选答案

**不升级。** 运行编号 `20261230-domain-pairs-v1`。看过[前一批](../20261230-domain-refine-v1/REPORT.md)汇总后锁定新方法，结果仅作探索。成对逻辑回归（pairwise logistic regression，用两个答案的特征差估计胜负概率）仅从静态来源的标签组合中学习，保留专家和两路复核给出的主次顺序。验收时才与既有答案比较。主候选要求预测胜算超过 3 比 1 和跨模型家族支持。细则见 [预置方案](protocol.md)。

下表为平均杰卡德相似度（mean Jaccard similarity，逐例计算交集占并集的比例后取平均）。来源是同目录 `{gate,train,dev}-summary.json`。样本与前一批相同，验收属训练集子集，两者不能视为两次独立验证。

| 方法 | 验收 253 | 训练五折 434 | 开发 143 |
|---|---:|---:|---:|
| 当前 any | 0.90777 | 0.90822 | 0.91492 |
| 早先 prior | 0.90119 | 0.90131 | 0.91492 |
| 主候选 candidate | 0.90053 | 0.90630 | 0.90793 |
| 只增补 add | 0.90975 | 0.91052 | 0.90793 |
| 只修正 correct | 0.89855 | 0.90399 | 0.91492 |
| 无保护 free | 0.88999 | 0.89132 | 0.89044 |
| 忽略主次 unordered | 0.89921 | 0.90783 | 0.90793 |
| 允许合成增补 synthetic | 0.90053 | 0.90630 | 0.90793 |
| 按主领域补次要领域 secondary | 0.90975 | 0.90822 | 0.91492 |
| 专家与另一家一致 specialist | 0.90119 | 0.90899 | 0.90793 |

验收集主候选改动 8 条，3 条改善、4 条退步、1 条得分不变。相对 any 差 −0.00725，90% 场景配对自助区间（paired cluster bootstrap，两组预测同时按场景有放回抽样）为 [−0.02362,+0.00760]。相对 prior 差 −0.00066。secondary 的验收差仅 +0.00198，90% 区间跨零，开发没有改变。所有方法均未达到验收提升至少 0.01、区间下界为正、开发同向的门槛。两份对照均来自 `20261230-consistent-v1`，不调整任务 1、3。

运行环境与前一批相同。以下评分使用 `src/evaluate.py`，正式结果目录为 `results/combined/task2a/domain-refine-pairs-<方法>-<split>/20261230-domain-pairs-v1/`。仅评分不依赖主检出。

```sh
python3 -B experiments/domain_refine/pairs.py --cache-root "${CACHE_ROOT:-$PWD}"
python3 -B experiments/domain_refine/pairs.py --score
```
