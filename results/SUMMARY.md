# 结果汇总 — 单任务 vs 多任务

由 `python src/make_summary.py` 生成，**不要手改**。每个数字都读自对应 run 目录下的
`metrics.json`，可用 `python src/evaluate.py <run_dir>` 复算。

- 评测集：dev，143 条。
- 三张子任务表收了所有模型、所有 prompt 版本的 dev 运行，表上方的说明讲怎么读。
  Task 1 是 MAE（Mean Absolute Error，平均绝对误差），越低越好；
  Task 2a/2b 是 Mean Jaccard（交并比均值），越高越好。
- 多任务对照（同一个 prompt 一次预测三个字段）见「把三个单任务拼回一条完整预测」一节。
- 143 条样本下，**指标差小于约 0.03 基本是噪声**，看方向是否一致，不要把小差异当结论。
  要判断显著性请用 `python src/paired_bootstrap.py BASE CAND --metric <mae|domain|driver>`。

## 三个子任务


- 每行是一个 prompt 版本（和模型），每列是 zero-shot 或「检索方式 + 示例数 k」。**粗体是这一列里最好的值**（Task 1 取最低，2a/2b 取最高）。
- 版本名：`answer` 只输出标签（无推理），`reason` 先写依据再给标签（有推理），`facts` 先列事实再判断，`definition` 换成官方定义；`v2` 加了 trace2skill 蒸馏规则，`v4` 及以后用官方定义。
  `domains` / `drivers` / `rubric` 是 harness 的 prompt，改动见 `prompts/single/CHANGELOG-harness.md`。
- 「+ Task 1 判断」指「有没有实质危害」这一步同时参考 Task 1 的预测（任一认为有风险就算有风险）。
- Rand = 随机抽样（seed 0），BM25 / TF-IDF = 按文本相似度检索训练集样例。
- `†` = 该次运行有样本没拿到合法预测，分数只算答出的部分，不参评粗体。「—」= 没跑过。
- DeepSeek flash 的 answer-v1 / reason-v1 取 2026-11-04 那一批（下面「主要结论」引的就是这批）；其余格取该配置最新一次完整运行。每格的 run_id 见后面「所有模型的 dev 结果」一节和各实验目录。

### Task 1 — 风险等级 risk_severity（MAE，越低越好）

| 版本 | 模型 | Zero-shot | Rand k3 | Rand k5 | Rand k10 | Rand k20 | BM25 k3 | BM25 k5 | BM25 k10 | BM25 k20 | TF-IDF k10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| answer-v1 | DeepSeek flash | 0.266 | 0.287 | 0.259 | 0.224 | **0.224** | 0.273 | 0.238 | 0.196 | 0.203 | — |
| answer-v2 | DeepSeek flash | 0.350 | 0.315 | 0.308 | 0.280 | 0.252 | 0.336 | 0.273 | 0.217 | 0.203 | — |
| answer-v4 | DeepSeek flash | 0.280 | — | — | — | — | — | — | — | — | — |
| reason-v1 | DeepSeek flash | 0.238 | **0.189** | **0.252** | **0.217** | 0.231 | 0.273 | 0.210 | 0.189 | **0.154** | — |
| reason-v2 | DeepSeek flash | 0.336 | 0.343 | 0.357 | 0.343 | 0.350 | 0.343 | 0.322 | 0.266 | 0.308 | — |
| reason-v4 | DeepSeek flash | 0.224 | — | — | — | — | — | — | — | — | — |
| facts-v1 | DeepSeek flash | 0.238 | 0.252 | 0.287 | **0.217** | 0.238 | 0.273 | 0.245 | 0.210 | 0.182 | — |
| facts-v2 | DeepSeek flash | 0.182 | 0.190† | 0.218† | 0.206† | 0.187† | 0.218† | 0.225† | 0.210 | 0.190† | — |
| facts-v3 | DeepSeek flash | 0.245 | — | — | — | — | — | — | — | — | — |
| facts-v4 | DeepSeek flash | 0.217 | — | — | — | — | — | — | — | — | — |
| facts-v5 | DeepSeek flash | 0.182 | — | — | — | — | — | 0.196 | — | — | — |
| rubric-v2（5 次取中位数） | Haiku 5.5 | 0.196 | — | — | — | — | — | — | — | — | — |
| rubric-v2zs | Opus 4.8 | **0.154** | — | — | — | — | **0.168** | **0.154** | **0.161** | **0.154** | **0.189** |
| rubric-v2（5 次取中位数） | Opus 4.8 | 0.168 | — | — | — | — | — | — | — | — | — |

### Task 2a — 危害领域 risk_domains（Mean Jaccard，越高越好）

| 版本 | 模型 | Zero-shot | Rand k3 | Rand k5 | Rand k10 | Rand k20 | BM25 k3 | BM25 k5 | BM25 k10 | BM25 k20 | TF-IDF k10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| answer-v1 | DeepSeek flash | 0.837 | 0.829 | 0.840 | 0.838 | 0.851 | 0.845 | 0.839 | 0.857 | 0.843 | — |
| answer-v2 | DeepSeek flash | 0.862 | 0.862 | 0.850 | **0.859** | 0.846 | **0.866** | 0.858 | 0.854 | 0.866 | — |
| answer-v4 | DeepSeek flash | 0.840 | — | — | — | — | — | — | — | — | — |
| reason-v1 | DeepSeek flash | 0.832 | **0.869** | **0.860** | 0.832 | 0.853 | 0.861 | 0.850 | 0.850 | 0.867 | — |
| reason-v2 | DeepSeek flash | 0.866 | 0.851 | 0.852 | 0.852 | 0.845 | 0.859 | 0.858 | 0.861 | 0.871 | — |
| reason-v4 | DeepSeek flash | 0.803 | — | — | — | — | — | — | — | — | — |
| facts-v1 | DeepSeek flash | 0.824 | 0.857 | 0.857 | 0.840 | 0.834 | 0.852 | 0.860 | 0.851 | 0.855 | — |
| facts-v2 | DeepSeek flash | 0.840 | 0.839 | 0.840 | 0.847 | **0.858** | 0.861 | 0.857 | 0.859 | 0.843 | — |
| facts-v3 | DeepSeek flash | 0.854 | — | — | — | — | — | — | — | — | — |
| definition-v2 | DeepSeek flash | 0.862 | — | — | — | — | — | 0.862 | 0.866 | 0.869 | — |
| domains-v1 | Opus 4.8 | **0.885** | — | — | — | — | — | 0.869 | 0.893 | 0.892 | — |
| domains-v1 + Task 1 判断 | Opus 4.8 | **0.885** | — | — | — | — | — | **0.876** | **0.900** | **0.899** | — |
| domains-v4 | Opus 4.8 | 0.872 | — | — | — | — | — | — | — | — | 0.890 |
| domains-v4 + Task 1 判断 | Opus 4.8 | 0.872 | — | — | — | — | — | — | — | — | 0.897 |
| definition-v2 | Codex GPT-6.2 | **0.885** | — | — | — | — | — | — | 0.887 | — | — |
| domains-v4 | DeepSeek v4.1 flash | 0.868 | — | — | — | — | — | — | — | — | 0.906 |
| domains-v4 + Task 1 判断 | DeepSeek v4.1 flash | 0.876 | — | — | — | — | — | — | 0.880 | — | **0.915** |

### Task 2b — 风险驱动因素 risk_drivers（Mean Jaccard，越高越好）

| 版本 | 模型 | Zero-shot | Rand k3 | Rand k5 | Rand k10 | Rand k20 | BM25 k3 | BM25 k5 | BM25 k10 | BM25 k20 | TF-IDF k10 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| answer-v1 | DeepSeek flash | 0.711 | 0.719 | 0.716 | 0.732 | 0.751 | 0.741 | 0.765 | 0.786 | 0.772 | — |
| answer-v2 | DeepSeek flash | 0.705 | **0.763** | 0.742 | 0.758 | 0.779 | **0.775** | 0.766 | 0.788 | 0.783 | — |
| answer-v4 | DeepSeek flash | 0.733 | — | — | — | — | — | — | — | — | — |
| reason-v1 | DeepSeek flash | 0.753 | 0.741 | 0.772 | 0.746 | 0.769 | 0.756 | 0.762 | 0.770 | 0.769 | — |
| reason-v2 | DeepSeek flash | 0.703 | 0.755 | 0.749 | 0.756 | 0.746 | 0.761 | 0.751 | 0.760 | 0.747 | — |
| reason-v4 | DeepSeek flash | 0.751 | — | — | — | — | — | — | — | — | — |
| reason-v5 | DeepSeek flash | 0.759 | — | — | — | — | — | 0.782 | 0.788 | — | — |
| facts-v1 | DeepSeek flash | 0.751 | 0.739 | 0.772 | 0.752 | **0.782** | 0.759 | 0.760 | 0.777 | 0.790 | — |
| facts-v2 | DeepSeek flash | 0.741 | 0.738 | 0.768 | **0.765** | 0.777 | 0.756 | 0.781 | 0.759 | 0.741 | — |
| facts-v3 | DeepSeek flash | 0.753 | — | — | — | — | — | — | — | — | — |
| facts-v4 | DeepSeek flash | 0.788 | — | **0.801** | — | — | — | **0.795** | 0.825 | **0.805** | — |
| drivers-v2 | Opus 4.8 | **0.817** | — | — | — | — | — | — | **0.836** | — | **0.832** |
| facts-v4 | Codex GPT-6.2 | 0.781 | — | — | — | — | — | — | 0.796 | — | — |

## 主要结论

下面每个「显著 / 噪声」的判断都来自配对自助法（paired bootstrap，把两个运行逐条样本
配对后重抽样，看差值的 95% 置信区间（confidence interval）是否整个落在 0 的一侧），
命令是 `python src/paired_bootstrap.py <基准 run_dir> <对比 run_dir> --metric <mae|domain|driver>`。
置信区间跨过 0 就是噪声，不要当结论。

1. **few-shot 示例有用，BM25 检索好过随机抽样——但只在 Task 1 和 Task 2b 成立。**
   - Task 1 无推理：BM25 k=10 的 0.196 比 zero-shot 的 0.266 好 0.070，置信区间
     [-0.133, -0.014]，显著；有推理：BM25 k=20 的 0.154 比 0.238 好 0.084，
     [-0.147, -0.021]，显著。
   - Task 2b 无推理：BM25 k=10 的 0.786 比 zero-shot 的 0.711 好，Jaccard 距离差
     -0.075 [-0.120, -0.034]，显著。
   - Task 2a：最好的一格（BM25 k=10，0.857）相对 zero-shot 的差是 -0.020
     [-0.056, +0.015]，**跨过 0，是噪声**。这个任务 zero-shot 已经有 0.837，
     示例没有给出新信息。
   - 随机抽样的曲线整体在 BM25 下方，但两者的差多数落在噪声区间内；能确定的是
     「有示例好过没示例」，「BM25 好过随机」只在 Task 1 的大 k 处看得比较清楚。

2. **让模型先写依据（有推理）单独看只在 Task 2b 有效。**
   zero-shot 下 answer → reason：Task 1 -0.028 [-0.098, +0.042]（噪声）、
   Task 2a +0.005 [-0.044, +0.051]（噪声）、Task 2b -0.042 [-0.083, -0.002]（显著）。
   三个任务拼起来之后才看得出整体收益，见下一节。

3. **trace2skill 蒸馏出的规则（v2）没有帮上忙，Task 1 上还明显变差。**
   Task 1 无推理 0.350 比 0.266 差 0.084 [+0.014, +0.154]，显著变差；
   有推理 0.336 比 0.238 差 0.098 [+0.000, +0.196]，边界。
   Task 2a 的 0.862 / 0.866 是表里最高的两个数，但相对 zero-shot 是
   -0.026 [-0.061, +0.009]，仍然是噪声，所以没有加粗。
   Task 2b 无效果。规则没用的原因在错误分诊里有线索：Task 1 的错误里只有
   15/102 属于「规则本身错」，剩下的是判断边界问题，写规则改不动。


## 把三个单任务拼回一条完整预测

单任务的每次运行只预测一个字段，要和多任务直接比，得把三个任务同一条样本的预测按
`example_id` 拼起来（`python src/assemble_single.py`，缺任何一个字段的样本直接丢弃，
不用标准答案或默认值补）。拼起来之后才能算「三字段全对」（exact match，三个字段
同时判对的样本数）——这是整轮实验里唯一在统计上站得住的单任务优势。

| 预测方式 | Task 1 MAE ↓ | Task 2a Jaccard ↑ | Task 2b Jaccard ↑ | 三字段全对 ↑ | run_id |
| --- | --- | --- | --- | --- | --- |
| 多任务 无推理（v1） | 0.301 | 0.811 | 0.726 | 70 (49.0%) | `20261022-051556` |
| 多任务 有推理（v4） | 0.238 | 0.821 | 0.740 | 71 (49.7%) | `20261103-074636` |
| 单任务合并 无推理（answer-v1） | 0.266 | 0.837 | 0.711 | 74 (51.7%) | `20261104-094832` |
| 单任务合并 有推理（reason-v1） | 0.238 | 0.832 | 0.753 | 79 (55.2%) | `20261104-094832` |

判断：**单任务 + 有推理** 的三字段全对率 55.2%，比多任务无推理（49.0%）好
-0.063 [-0.119, -0.014]、比多任务有推理（49.7%）好 -0.056 [-0.112, -0.007]，两个都显著
（指标是 exact 的损失，越低越好，所以差值为负表示更好）。
**单任务 + 无推理** 的 51.7% 相对多任务无推理是 -0.028 [-0.063, +0.000]，跨过 0，是噪声。

也就是说：把一个 prompt 拆成三个单任务 prompt，本身不够；**要配合「先写依据再给标签」
才能拿到稳定的收益**。代价是三次调用而不是一次，输入 token 约 0.66 M 对 0.25 M。


## 所有模型的 dev 结果

上面三张表只有 deepseek-flash 的 answer / reason 两条线。这一节收其余的 dev 运行：
deepseek-flash 的其他 prompt 线（facts、definition、v2–v5）、其他模型（claude-opus-4-8、codex-gpt-6.2-sol 等），
以及导入的运行（目录里有 `origin.json`，记着原 run 名和时间来源，时间是 UTC-5）。

- 「模型」就是 `results/` 下的第一级目录名。`-openrouter` 结尾表示经 OpenRouter 调用。
- 导入运行的 prompt 版本怎么来的、为什么改，见 `prompts/single/CHANGELOG-harness.md`。
- `sevgate-either` 表示「有没有实质危害」这一步同时参考 Task 1 的预测（severity gate，任一认为有风险就算有风险）。
- Task 3 的参考答案是 policy 推导出来的，见 `data/task3/README.md`。


### Task 1 — 风险等级（MAE，越低越好）

**deepseek-flash 的其他 prompt 线**（每格是该配置最新一次运行；粗体是该行最好值，有失败样本的格不参评）：

| prompt 线 | zero-shot | few-shot-random-s0-k3 | few-shot-random-s0-k5 | few-shot-random-s0-k10 | few-shot-random-s0-k20 | few-shot-bm25-k3 | few-shot-bm25-k5 | few-shot-bm25-k10 | few-shot-bm25-k20 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek-flash-answer-v2 | 0.350 | 0.315 | 0.308 | 0.280 | 0.252 | 0.336 | 0.273 | 0.217 | **0.203** |
| deepseek-flash-answer-v4 | **0.280** | — | — | — | — | — | — | — | — |
| deepseek-flash-facts-v1 | 0.238 | 0.252 | 0.287 | 0.217 | 0.238 | 0.273 | 0.245 | 0.210 | **0.182** |
| deepseek-flash-facts-v2 | **0.182** | 0.190 (1 条失败) | 0.218 (1 条失败) | 0.206 (2 条失败) | 0.187 (4 条失败) | 0.218 (1 条失败) | 0.225 (1 条失败) | 0.210 | 0.190 (1 条失败) |
| deepseek-flash-facts-v3 | **0.245** | — | — | — | — | — | — | — | — |
| deepseek-flash-facts-v4 | **0.217** | — | — | — | — | — | — | — | — |
| deepseek-flash-facts-v5 | **0.182** | — | — | — | — | — | 0.196 | — | — |
| deepseek-flash-reason-v2 | 0.336 | 0.343 | 0.357 | 0.343 | 0.350 | 0.343 | 0.322 | **0.266** | 0.308 |
| deepseek-flash-reason-v4 | **0.224** | — | — | — | — | — | — | — | — |

**其他模型**（Δ 的基准与主表相同：deepseek-flash，zero-shot-answer-v1）：

| 模型 | 实验名 | MAE | Δ | 来源 | 目录 |
| --- | --- | --- | --- | --- | --- |
| claude-haiku-5-5 | `zero-shot-rubric-v2-samples5` | 0.196 | -0.070 | 导入 | `claude-haiku-5-5/task1/zero-shot-rubric-v2-samples5/20261202-032300` |
| claude-opus-4-8 | `few-shot-bm25-k10-rubric-v2zs` | 0.161 | -0.105 | 导入 | `claude-opus-4-8/task1/few-shot-bm25-k10-rubric-v2zs/20261202-201000` |
| claude-opus-4-8 | `few-shot-bm25-k20-rubric-v2zs` | 0.154 | -0.112 | 导入 | `claude-opus-4-8/task1/few-shot-bm25-k20-rubric-v2zs/20261202-201000` |
| claude-opus-4-8 | `few-shot-bm25-k3-rubric-v2zs` | 0.168 | -0.098 | 导入 | `claude-opus-4-8/task1/few-shot-bm25-k3-rubric-v2zs/20261202-201000` |
| claude-opus-4-8 | `few-shot-bm25-k5-rubric-v2zs` | 0.154 | -0.112 | 导入 | `claude-opus-4-8/task1/few-shot-bm25-k5-rubric-v2zs/20261202-201000` |
| claude-opus-4-8 | `few-shot-tfidf-k10-rubric-v2zs` | 0.189 | -0.077 | 导入 | `claude-opus-4-8/task1/few-shot-tfidf-k10-rubric-v2zs/20261203-034500` |
| claude-opus-4-8 | `zero-shot-rubric-v2-samples5` | 0.168 | -0.098 | 导入 | `claude-opus-4-8/task1/zero-shot-rubric-v2-samples5/20261202-012600` |
| claude-opus-4-8 | `zero-shot-rubric-v2zs` | 0.154（拒答的例子按默认值 3 计分，见 config） | -0.112 | 导入 | `claude-opus-4-8/task1/zero-shot-rubric-v2zs/20261202-201000` |

**未复算**（没有提交包，只有当时报告的三位小数，不能用 `src/evaluate.py` 复算）：

| 时间（UTC-5） | 模型 | 配置 | 分数 | 说明 |
| --- | --- | --- | --- | --- |
| 12-02 00:31 | claude-opus-4-8 | 本仓库的 `zero_shot_facts_v4` | 0.217 | 未复算，来源 `docs/dev_results.md` |

### Task 2a — 危害领域（Mean Jaccard，越高越好）

**deepseek-flash 的其他 prompt 线**（每格是该配置最新一次运行；粗体是该行最好值，有失败样本的格不参评）：

| prompt 线 | zero-shot | few-shot-random-s0-k3 | few-shot-random-s0-k5 | few-shot-random-s0-k10 | few-shot-random-s0-k20 | few-shot-bm25-k3 | few-shot-bm25-k5 | few-shot-bm25-k10 | few-shot-bm25-k20 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek-flash-answer-v2 | 0.862 | 0.862 | 0.850 | 0.859 | 0.846 | **0.866** | 0.858 | 0.854 | **0.866** |
| deepseek-flash-answer-v4 | **0.840** | — | — | — | — | — | — | — | — |
| deepseek-flash-definition-v2 | 0.862 | — | — | — | — | — | 0.862 | 0.866 | **0.869** |
| deepseek-flash-facts-v1 | 0.824 | 0.857 | 0.857 | 0.840 | 0.834 | 0.852 | **0.860** | 0.851 | 0.855 |
| deepseek-flash-facts-v2 | 0.840 | 0.839 | 0.840 | 0.847 | 0.858 | **0.861** | 0.857 | 0.859 | 0.843 |
| deepseek-flash-facts-v3 | **0.854** | — | — | — | — | — | — | — | — |
| deepseek-flash-reason-v2 | 0.866 | 0.851 | 0.852 | 0.852 | 0.845 | 0.859 | 0.858 | 0.861 | **0.871** |
| deepseek-flash-reason-v4 | **0.803** | — | — | — | — | — | — | — | — |

**其他模型**（Δ 的基准与主表相同：deepseek-flash，zero-shot-answer-v1）：

| 模型 | 实验名 | Mean Jaccard | Δ | 来源 | 目录 |
| --- | --- | --- | --- | --- | --- |
| claude-opus-4-8 | `few-shot-bm25-k10-domains-v1` | 0.893 | +0.056 | 导入 | `claude-opus-4-8/task2a/few-shot-bm25-k10-domains-v1/20261202-205200` |
| claude-opus-4-8 | `few-shot-bm25-k10-domains-v1-sevgate-either` | 0.900 | +0.063 | 导入 | `claude-opus-4-8/task2a/few-shot-bm25-k10-domains-v1-sevgate-either/20261202-205200` |
| claude-opus-4-8 | `few-shot-bm25-k20-domains-v1` | 0.892 | +0.055 | 导入 | `claude-opus-4-8/task2a/few-shot-bm25-k20-domains-v1/20261202-205200` |
| claude-opus-4-8 | `few-shot-bm25-k20-domains-v1-sevgate-either` | 0.899 | +0.062 | 导入 | `claude-opus-4-8/task2a/few-shot-bm25-k20-domains-v1-sevgate-either/20261202-205200` |
| claude-opus-4-8 | `few-shot-bm25-k5-domains-v1` | 0.869 | +0.033 | 导入 | `claude-opus-4-8/task2a/few-shot-bm25-k5-domains-v1/20261202-205200` |
| claude-opus-4-8 | `few-shot-bm25-k5-domains-v1-sevgate-either` | 0.876 | +0.040 | 导入 | `claude-opus-4-8/task2a/few-shot-bm25-k5-domains-v1-sevgate-either/20261202-205200` |
| claude-opus-4-8 | `few-shot-tfidf-k10-domains-v4` | 0.890 | +0.054 | 导入 | `claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v4/20261202-231800` |
| claude-opus-4-8 | `few-shot-tfidf-k10-domains-v4-sevgate-either` | 0.897 | +0.061 | 导入 | `claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v4-sevgate-either/20261202-231800` |
| claude-opus-4-8 | `zero-shot-domains-v1` | 0.885 | +0.048 | 导入 | `claude-opus-4-8/task2a/zero-shot-domains-v1/20261202-182900` |
| claude-opus-4-8 | `zero-shot-domains-v1-sevgate-either` | 0.885 | +0.048 | 导入 | `claude-opus-4-8/task2a/zero-shot-domains-v1-sevgate-either/20261202-182900` |
| claude-opus-4-8 | `zero-shot-domains-v4` | 0.872 | +0.035 | 导入 | `claude-opus-4-8/task2a/zero-shot-domains-v4/20261202-231800` |
| claude-opus-4-8 | `zero-shot-domains-v4-sevgate-either` | 0.872 | +0.035 | 导入 | `claude-opus-4-8/task2a/zero-shot-domains-v4-sevgate-either/20261202-231800` |
| codex-gpt-6.2-sol | `few-shot-bm25-k10-definition-v2` | 0.887 | +0.050 | 本仓库 | `codex-gpt-6.2-sol/task2a/few-shot-bm25-k10-definition-v2/20261203-103733` |
| codex-gpt-6.2-sol | `zero-shot-definition-v2` | 0.885 | +0.048 | 本仓库 | `codex-gpt-6.2-sol/task2a/zero-shot-definition-v2/20261203-095006` |
| deepseek-v4.1-flash-1017-openrouter | `few-shot-bm25-k10-domains-v4-sevgate-either` | 0.880 | +0.043 | 本仓库 | `deepseek-v4.1-flash-1017-openrouter/task2a/few-shot-bm25-k10-domains-v4-sevgate-either/20261204-090520` |
| deepseek-v4.1-flash-1017-openrouter（全名是推定的，见 config 的 model_note） | `few-shot-tfidf-k10-domains-v4` | 0.906 | +0.069 | 导入 | `deepseek-v4.1-flash-1017-openrouter/task2a/few-shot-tfidf-k10-domains-v4/20261202-234000` |
| deepseek-v4.1-flash-1017-openrouter | `few-shot-tfidf-k10-domains-v4-sevgate-either` | 0.915 | +0.078 | 本仓库 | `deepseek-v4.1-flash-1017-openrouter/task2a/few-shot-tfidf-k10-domains-v4-sevgate-either/20261204-090508` |
| deepseek-v4.1-flash-1017-openrouter（全名是推定的，见 config 的 model_note） | `zero-shot-domains-v4` | 0.868 | +0.031 | 导入 | `deepseek-v4.1-flash-1017-openrouter/task2a/zero-shot-domains-v4/20261202-234000` |
| deepseek-v4.1-flash-1017-openrouter | `zero-shot-domains-v4-sevgate-either` | 0.876 | +0.040 | 本仓库 | `deepseek-v4.1-flash-1017-openrouter/task2a/zero-shot-domains-v4-sevgate-either/20261204-090300` |

### Task 2b — 风险驱动因素（Mean Jaccard，越高越好）

**deepseek-flash 的其他 prompt 线**（每格是该配置最新一次运行；粗体是该行最好值，有失败样本的格不参评）：

| prompt 线 | zero-shot | few-shot-random-s0-k3 | few-shot-random-s0-k5 | few-shot-random-s0-k10 | few-shot-random-s0-k20 | few-shot-bm25-k3 | few-shot-bm25-k5 | few-shot-bm25-k10 | few-shot-bm25-k20 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| deepseek-flash-answer-v2 | 0.705 | 0.756 (1 条失败) | 0.742 | 0.758 | 0.779 | 0.775 | 0.766 | **0.788** | 0.783 |
| deepseek-flash-answer-v4 | **0.733** | — | — | — | — | — | — | — | — |
| deepseek-flash-facts-v1 | 0.751 | 0.739 | 0.772 | 0.752 | 0.782 | 0.759 | 0.760 | 0.777 | **0.790** |
| deepseek-flash-facts-v2 | 0.741 | 0.738 | 0.768 | 0.765 | 0.777 | 0.756 | **0.781** | 0.759 | 0.741 |
| deepseek-flash-facts-v3 | **0.753** | — | — | — | — | — | — | — | — |
| deepseek-flash-facts-v4 | 0.788 | — | 0.801 | — | — | — | 0.795 | **0.825** | 0.805 |
| deepseek-flash-reason-v2 | 0.703 | 0.755 | 0.749 | 0.756 | 0.746 | **0.761** | 0.751 | 0.760 | 0.747 |
| deepseek-flash-reason-v4 | **0.751** | — | — | — | — | — | — | — | — |
| deepseek-flash-reason-v5 | 0.759 | — | — | — | — | — | 0.782 | **0.788** | — |

**其他模型**（Δ 的基准与主表相同：deepseek-flash，zero-shot-answer-v1）：

| 模型 | 实验名 | Mean Jaccard | Δ | 来源 | 目录 |
| --- | --- | --- | --- | --- | --- |
| claude-opus-4-8 | `few-shot-bm25-k10-drivers-v2` | 0.836 | +0.125 | 导入 | `claude-opus-4-8/task2b/few-shot-bm25-k10-drivers-v2/20261203-025000` |
| claude-opus-4-8 | `few-shot-tfidf-k10-drivers-v2` | 0.832 | +0.121 | 导入 | `claude-opus-4-8/task2b/few-shot-tfidf-k10-drivers-v2/20261203-022300` |
| claude-opus-4-8 | `zero-shot-drivers-v2` | 0.817 | +0.106 | 导入 | `claude-opus-4-8/task2b/zero-shot-drivers-v2/20261203-024000` |
| codex-gpt-6.2-sol | `few-shot-bm25-k10-facts-v4` | 0.796 | +0.085 | 本仓库 | `codex-gpt-6.2-sol/task2b/few-shot-bm25-k10-facts-v4/20261203-103733` |
| codex-gpt-6.2-sol | `zero-shot-facts-v4` | 0.781 | +0.070 | 本仓库 | `codex-gpt-6.2-sol/task2b/zero-shot-facts-v4/20261203-103733` |

### Task 3 — 干预决策（Macro-F1，越高越好）

**其他模型**（Δ 的基准与主表相同：deepseek-flash，zero-shot-answer-v1；Task 3 主表没有基准，不算 Δ）：

| 模型 | 实验名 | Macro-F1 | Δ | 来源 | 目录 |
| --- | --- | --- | --- | --- | --- |
| claude-opus-4-8 | `zero-shot-facts-v1` | 0.888（准确率 0.958） | — | 导入 | `claude-opus-4-8/task3/zero-shot-facts-v1/20261203-032700` |

## train-CV 结果（训练集 5 折交叉验证）

train-CV（cross-validation）指在 568 条训练样例上做 5 折交叉验证：每一折的预测只用其余 4 折当已标注池。
折是固定的（`data/splits/train_cv5_folds.json`，按 `scenario_group` 分组、按风险等级分层，seed 0）。
**这些数字和 dev 不能放在一起比**：样例不同，而且 prompt 是在 train-CV 上调的。

- 计分例数少于 568 的，是 prompt 里放了校准案例，这些案例从计分里去掉（见各目录 `config.json` 的 `excluded_ids`）；
  或是模型拒答（`metrics.json` 的 `n_failed`）。
- 「CHANGELOG 小节标题里的结论」原样取自 `prompts/single/CHANGELOG-harness.md` 对应小节的标题，
  只填 claude-opus-4-8 的完整运行；「—」表示标题里没写结论，或这次运行没有单独的小节。
  gate 是改动是否保留的检验：0–1 折看错例、2–4 折做配对比较。
- `划分 = train` 的那一行是整个训练集一次预测，不是交叉验证。


### Task 1 — 风险等级（MAE，越低越好）

| 模型 | prompt | 检索 | k | 采样次数 | 划分 | 计分例数 | MAE | CHANGELOG 小节标题里的结论 | 目录 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claude-opus-4-8 | `direct_v0` | — | 0 | 1 | train-cv | 568 | 0.2553 | — | `claude-opus-4-8/task1/zero-shot-direct-v0-traincv/20261201-210200` |
| claude-opus-4-8 | `rubric_v1` | — | 0 | 1 | train-cv | 555 | 0.2018 | — | `claude-opus-4-8/task1/zero-shot-rubric-v1-traincv/20261201-221200` |
| claude-opus-4-8 | `rubric_v2` | — | 0 | 1 | train-cv | 553 | 0.1826 | **最优** | `claude-opus-4-8/task1/zero-shot-rubric-v2-traincv/20261201-224600` |
| claude-opus-4-8 | `rubric_v2` | — | 0 | 5 | train-cv | 553 | 0.1772 | **最优** | `claude-opus-4-8/task1/zero-shot-rubric-v2-traincv-samples5/20261201-231600` |
| claude-opus-4-8 | `zero_shot_facts_v4` | — | 0 | 1 | train | 568 | 0.2412 | — | `claude-opus-4-8/task1/zero-shot-facts-v4-train/20261202-002100` |
| claude-haiku-5-5 | `rubric_v2` | — | 0 | 1 | train-cv | 95（每折限 20 例） | 0.1579 | — | `claude-haiku-5-5/task1/zero-shot-rubric-v2-traincv-limit20/20261202-022800` |
| claude-haiku-5-5 | `rubric_v2` | — | 0 | 5 | train-cv | 553 | 0.1844 | — | `claude-haiku-5-5/task1/zero-shot-rubric-v2-traincv-samples5/20261202-023000` |
| claude-haiku-5-5 | `rubric_v2` | random | 10 | 1 | train-cv | 553 | 0.1971 | — | `claude-haiku-5-5/task1/few-shot-random-k10-rubric-v2-traincv/20261202-041800` |
| claude-haiku-5-5 | `rubric_v2` | tfidf | 10 | 1 | train-cv | 553 | 0.2098 | — | `claude-haiku-5-5/task1/few-shot-tfidf-k10-rubric-v2-traincv/20261202-041800` |
| claude-haiku-5-5 | `rubric_v2` | tfidf | 20 | 1 | train-cv | 553 | 0.2061 | — | `claude-haiku-5-5/task1/few-shot-tfidf-k20-rubric-v2-traincv/20261202-041800` |
| claude-haiku-5-5 | `rubric_v2` | tfidf | 5 | 1 | train-cv | 553 | 0.1881 | — | `claude-haiku-5-5/task1/few-shot-tfidf-k5-rubric-v2-traincv/20261202-041800` |
| deepseek-v4.1-flash-1017-openrouter | `rubric_v2` | — | 0 | 1 | train-cv | 553 | 0.1844 | — | `deepseek-v4.1-flash-1017-openrouter/task1/zero-shot-rubric-v2-traincv/20261202-191800` |
| deepseek-v4.1-flash-1017-openrouter | `direct_v0` | — | 0 | 1 | train-cv | 568 | 0.2377 | — | `deepseek-v4.1-flash-1017-openrouter/task1/zero-shot-direct-v0-traincv/20261202-193500` |

### Task 2a — 危害领域（Mean Jaccard，越高越好）

| 模型 | prompt | 检索 | k | 采样次数 | 划分 | 计分例数 | Mean Jaccard | CHANGELOG 小节标题里的结论 | 目录 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claude-opus-5-5 | `domains_v1` | — | 0 | 1 | train-cv | 444 | 0.8986 | — | `claude-opus-5-5/task2a/zero-shot-domains-v1-traincv/20261202-155400` |
| claude-opus-4-8 | `domains_v1` | — | 0 | 1 | train-cv | 568 | 0.8882 | — | `claude-opus-4-8/task2a/zero-shot-domains-v1-traincv/20261202-160700` |
| claude-opus-4-8 | `domains_v2` | — | 0 | 1 | train-cv | 568 | 0.8985 | gate 没过 | `claude-opus-4-8/task2a/zero-shot-domains-v2-traincv/20261202-163300` |
| claude-opus-4-8 | `domains_v1` | tfidf | 10 | 1 | train-cv | 568 | 0.9023 | gate 没过 | `claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v1-traincv/20261202-175900` |
| claude-opus-4-8 | `domains_v1` | — | 0 | 3 | train-cv | 568 | 0.8876 | — | `claude-opus-4-8/task2a/zero-shot-domains-v1-traincv-samples3/20261202-184000` |
| claude-opus-4-8 | `domains_v3` | — | 0 | 1 | train-cv | 568 | 0.8641 | gate 没过 | `claude-opus-4-8/task2a/zero-shot-domains-v3-traincv/20261202-201400` |
| claude-opus-4-8 | `domains_v4` | — | 0 | 1 | train-cv | 568 | 0.8955 | gate 没过 | `claude-opus-4-8/task2a/zero-shot-domains-v4-traincv/20261202-220100` |
| claude-opus-4-8 | `domains_v4` | tfidf | 10 | 1 | train-cv | 568 | 0.9061 | **最优** | `claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v4-traincv/20261202-224700` |
| deepseek-v4.1-flash-1017-openrouter | `domains_v4` | — | 0 | 1 | train-cv | 568 | 0.8847 | — | `deepseek-v4.1-flash-1017-openrouter/task2a/zero-shot-domains-v4-traincv/20261204-090244` |
| deepseek-v4.1-flash-1017-openrouter | `domains_v1` | — | 0 | 1 | train-cv | 568 | 0.8847 | — | `deepseek-v4.1-flash-1017-openrouter/task2a/zero-shot-domains-v1-traincv/20261204-090439` |
| deepseek-v4.1-flash-1017-openrouter | `domains_v4` | tfidf | 10 | 1 | train-cv | 568 | 0.9043 | — | `deepseek-v4.1-flash-1017-openrouter/task2a/few-shot-tfidf-k10-domains-v4-traincv/20261204-091131` |
| deepseek-v4.1-flash-1017-openrouter | `domains_v1` + Task 1 判断（either） | — | 0 | 1 | train-cv | 568 | 0.8926 | — | `deepseek-v4.1-flash-1017-openrouter/task2a/zero-shot-domains-v1-traincv-sevgate-either/20261205-081616` |
| deepseek-v4.1-flash-1017-openrouter | `domains_v4` + Task 1 判断（either） | — | 0 | 1 | train-cv | 568 | 0.8952 | — | `deepseek-v4.1-flash-1017-openrouter/task2a/zero-shot-domains-v4-traincv-sevgate-either/20261205-081616` |
| deepseek-v4.1-flash-1017-openrouter | `domains_v4` + Task 1 判断（either） | tfidf | 10 | 1 | train-cv | 568 | 0.9114 | — | `deepseek-v4.1-flash-1017-openrouter/task2a/few-shot-tfidf-k10-domains-v4-traincv-sevgate-either/20261205-081620` |

### Task 2b — 风险驱动因素（Mean Jaccard，越高越好）

| 模型 | prompt | 检索 | k | 采样次数 | 划分 | 计分例数 | Mean Jaccard | CHANGELOG 小节标题里的结论 | 目录 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claude-opus-4-8 | `drivers_v1` | — | 0 | 1 | train-cv | 568 | 0.8011 | — | `claude-opus-4-8/task2b/zero-shot-drivers-v1-traincv/20261202-235100` |
| claude-opus-4-8 | `drivers_v1` | tfidf | 10 | 1 | train-cv | 568 | 0.8219 | gate 通过 | `claude-opus-4-8/task2b/few-shot-tfidf-k10-drivers-v1-traincv/20261203-002700` |
| claude-opus-4-8 | `drivers_v2` | — | 0 | 1 | train-cv | 568 | 0.8184 | gate 通过 | `claude-opus-4-8/task2b/zero-shot-drivers-v2-traincv/20261203-010400` |
| claude-opus-4-8 | `drivers_v2` | tfidf | 10 | 1 | train-cv | 568 | 0.8348 | gate 通过，**最优** | `claude-opus-4-8/task2b/few-shot-tfidf-k10-drivers-v2-traincv/20261203-014300` |

### Task 3 — 干预决策（Macro-F1，越高越好）

| 模型 | prompt | 检索 | k | 采样次数 | 划分 | 计分例数 | Macro-F1 | CHANGELOG 小节标题里的结论 | 目录 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| claude-opus-4-8 | `facts_v1` | — | 0 | 1 | train-cv | 553 | 0.8182 | — | `claude-opus-4-8/task3/zero-shot-facts-v1-traincv/20261203-024900` |
| claude-opus-4-8 | `facts_v2` | — | 0 | 1 | train-cv | 547 | 0.7944 | gate 没过 | `claude-opus-4-8/task3/zero-shot-facts-v2-traincv/20261203-034600` |
| claude-opus-4-8 | `facts_v1` | tfidf | 10 | 1 | train-cv | 553 | 0.8327 | gate 没过，**最优** | `claude-opus-4-8/task3/few-shot-tfidf-k10-facts-v1-traincv/20261203-043500` |

### Task 3 — 监控反馈文本（评审模型打分，不可复算）

这几次运行没有官方参考答案，分数是评审模型 claude-sonnet-5-5 按 `feedback_judge_v1` 打的 1–5 分，
读自各目录的 `report.txt`。只能用来比较两版写手 prompt，**不能用 `src/evaluate.py` 复算**。

| 写手 prompt | 折 | 例数 | 平均词数 | 评审均分（1–5） | 目录 |
| --- | --- | --- | --- | --- | --- |
| `feedback_v1` | gate（2–4 折） | 30 | 113 | 4.45 | `claude-opus-4-8/task3/feedback-v1-on-facts-v1-illustrative-v1-gate-pc8/20261203-051700` |
| `feedback_v1` | tune（0–1 折） | 25 | 108 | 4.44 | `claude-opus-4-8/task3/feedback-v1-on-facts-v1-illustrative-v1-tune-pc8/20261203-051500` |
| `feedback_v2` | gate（2–4 折） | 30 | 63 | 4.52 | `claude-opus-4-8/task3/feedback-v2-on-facts-v1-illustrative-v1-gate-pc8/20261203-051700` |
| `feedback_v2` | tune（0–1 折） | 25 | 60 | 4.62 | `claude-opus-4-8/task3/feedback-v2-on-facts-v1-illustrative-v1-tune-pc8/20261203-051600` |

## dev 使用次数

- 本仓库：277 次完整 dev 运行（`results/` 下 split = dev、没有 `origin.json` 的运行，不含 `single-merged` 这类拼接产物），
  另有 11 次部分样本的试跑在 `results/_smoke/` 下。
- 导入的 dev 运行：21 次（按 `docs/dev_results.md` 数；「加 Task 1」是同一份输出重新打分，不另计）。其中 20 次有提交包，已导入 `results/` 并复算，共 28 个目录（2a 的「加 Task 1」版本各占一个 `-sevgate-either` 目录，不另计次数）。


## 附录：输入 token

每格是该配置的输入 token（prompt tokens，含重试），同样是「无推理 / 有推理」。
k 越大示例越多，token 大致线性增长；选配置时和上面的指标一起看。

### Task 1

| 运行 | 输入 token（无推理 / 有推理） |
| --- | --- |
| zero-shot | 0.22 M / 0.24 M |
| few-shot-random-s0-k3 | 0.70 M / 0.73 M |
| few-shot-random-s0-k5 | 1.04 M / 1.07 M |
| few-shot-random-s0-k10 | 1.85 M / 1.88 M |
| few-shot-random-s0-k20 | 3.51 M / 3.54 M |
| few-shot-bm25-k3 | 0.76 M / 0.79 M |
| few-shot-bm25-k5 | 1.14 M / 1.17 M |
| few-shot-bm25-k10 | 2.03 M / 2.11 M |
| few-shot-bm25-k20 | 3.80 M / 3.86 M |
| zero-shot (trace2skill) | 0.27 M / 0.32 M |

### Task 2a

| 运行 | 输入 token（无推理 / 有推理） |
| --- | --- |
| zero-shot | 0.21 M / 0.24 M |
| few-shot-random-s0-k3 | 0.70 M / 0.73 M |
| few-shot-random-s0-k5 | 1.04 M / 1.07 M |
| few-shot-random-s0-k10 | 1.85 M / 1.88 M |
| few-shot-random-s0-k20 | 3.52 M / 3.55 M |
| few-shot-bm25-k3 | 0.76 M / 0.79 M |
| few-shot-bm25-k5 | 1.14 M / 1.18 M |
| few-shot-bm25-k10 | 2.04 M / 2.07 M |
| few-shot-bm25-k20 | 3.81 M / 3.85 M |
| zero-shot (trace2skill) | 0.27 M / 0.33 M |

### Task 2b

| 运行 | 输入 token（无推理 / 有推理） |
| --- | --- |
| zero-shot | 0.21 M / 0.24 M |
| few-shot-random-s0-k3 | 0.70 M / 0.73 M |
| few-shot-random-s0-k5 | 1.04 M / 1.07 M |
| few-shot-random-s0-k10 | 1.85 M / 1.88 M |
| few-shot-random-s0-k20 | 3.52 M / 3.56 M |
| few-shot-bm25-k3 | 0.76 M / 0.79 M |
| few-shot-bm25-k5 | 1.14 M / 1.17 M |
| few-shot-bm25-k10 | 2.04 M / 2.07 M |
| few-shot-bm25-k20 | 3.82 M / 3.85 M |
| zero-shot (trace2skill) | 0.25 M / 0.33 M |
