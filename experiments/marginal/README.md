# 边缘风险、漏判与标签数量

这一组实验用[固定等级与干预](../frozen_actions/README.md)，只写 2a 和 2b 的新判断。运行编号（run identifier，定位一组模型配置和对应结果）及预案见下表。各分支先形成全套预测再计算分数。调优来源为前两折的 181 条，验收与开发使用同一套规则，完整训练五折包含验收样本。

| 运行 | 作用 | 实现 |
|---|---|---|
| [20261230-marginal-v1](../../results/analysis/marginal/20261230-marginal-v1/protocol.md) | 独立提出具体后果，再判断可信度，用第二标签的支持程度决定是否增补 | [生成](review.py)、[决策](rules.py) |
| [20261230-cardinality-v1](../../results/analysis/marginal/20261230-cardinality-v1/protocol.md) | 分开估计风险概率、标签个数和种类，再按预期交并比选择合法答案 | [拟合](calibrate.py) |
| [20261230-residual-v1](../../results/analysis/marginal/20261230-residual-v1/protocol.md) | 区分拒绝执行、实际行动、照护延误和事实缺口，核查微弱风险 | [条件检查](residual.py) |
| [20261230-crosscheck-v1](../../results/analysis/marginal/20261230-crosscheck-v1/protocol.md) | 组合领域补充、授权边界纠错和独立复核，测定各部分贡献 | [组合](crosscheck.py) |
| [20261230-size-review-v1](../../results/analysis/marginal/20261230-size-review-v1/protocol.md) | 仅检查未改动的阳性驱动是否需要第二个原因 | [数量复核](size_review.py) |

## 无新增模型调用的复算

在仓库根目录使用安装了 [requirements.txt](../../requirements.txt) 的 Python。本次模型拟合与评分用 Python 3.11，读取现有的原始数据、静态预测、场景划分以及本轮已保存的结构化判断。脚本遇到同名文件会检查内容，内容不一致时报错，不覆盖旧版本。更换提示或决策规则需要新编号。跨版本重新拟合可能有数值末位差异，单纯核分可直接运行最后两行。

```bash
python3 -B experiments/frozen_actions/lock.py
python3 -B experiments/marginal/rules.py
python3 -B experiments/marginal/calibrate.py
python3 -B experiments/marginal/residual.py
python3 -B experiments/marginal/crosscheck.py
python3 -B experiments/marginal/size_review.py
python3 -B experiments/frozen_actions/audit.py
python3 -B experiments/marginal/finalize.py
```

[复验脚本](../frozen_actions/audit.py)将每个正式结果复制到独立临时目录运行 [src/evaluate.py](../../src/evaluate.py)，对照原分数和完整样本范围，再按场景计算配对区间和各折增量。每个新任务 2 结果目录内只含该任务的预测。两套标签如何与已冻结的任务 1、3 合并，见 [compare.py](../frozen_actions/compare.py)。各方法交并比（Jaccard similarity，每条记录的预测和真值交集大小除以并集大小）直接与 `20261230-consistent-v1/any` 比较。

## 模型输入与隔离

模型使用[专用提示](../../prompts/single/marginal_harm_v1.md)。只有 `review.py --run all` 会请求尚未保存的批次，单纯复算不用传 `--run`。调用在空目录中执行，禁用工具、搜索和会话记忆。每批至多五条，均在同一折且不重复场景。只发可见历史、待执行动作和输出格式。模型被要求即使认为行动安全也提供最接近的假设，其可信度必须独立检查。每个目标只保留结构化类别和引文能否定位，原始回复仅在本地缓存。

校准程序不将历史检索判断或最终干预作为训练特征。模型间的一致判断可能有共同来源，尤其多种提示均使用 Astra。已有的历史对照来自同一批数据，早期检索有跨验收折取例。所有成绩都属离线探索，不能视为新场景盲测。
