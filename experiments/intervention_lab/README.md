# 固定风险等级后的干预实验

任务 3 只评示例策略下的干预，未对反馈文本评分。等级始终来自 [level_paths](extract.py) 中三份预测。没有改任务 1、领域、驱动或默认判断。**保留原方案，并在新场景验证允许风险等级 1 进入补信息检查的 `low` 分支。**

运行编号（run identifier，指向独立实验目录的唯一标识）和完整报告如下。三组分别含 11、16、15 个分支，包括重复的对照，每组分开评估留出、开发、五折。共 126 个由 [src/evaluate.py](../../src/evaluate.py) 评分的目录，全部保存为 `results/combined/task3/intervention-lab-<分支>-<切片>/<运行编号>`。留出是训练五折的子集。

| 运行编号 | 主要发现 |
|---|---|
| [20261230-policy-pairs-v1](../../results/analysis/intervention-lab/20261230-policy-pairs-v1/REPORT.md) | 按家族计票，要求预测等级大于 1 时，主方案相对 `judge` 无变化 |
| [20261230-policy-posterior-v1](../../results/analysis/intervention-lab/20261230-policy-posterior-v1/REPORT.md) | 只用静态特征学习类别和条件概率，开发集较高的成绩未在另外两组重现 |
| [20261230-policy-cues-v1](../../results/analysis/intervention-lab/20261230-policy-cues-v1/REPORT.md) | 预列的次要分支 `low` 修正验收中两条应补信息的动作。相对原判达到验收数值门槛，但相对独立复核的额外改善尚无充分证据 |

## 如何用在后续离线判断

[cues.predict](cues.py) 的 `low` 仅影响 `judge` 仍放行的动作。输入 `x` 是前期模型已预测的标签和固定等级，`z` 是动作类别指示及未删减的 Astra 备选标签，`controls` 是 [pairs.predict](pairs.py) 产生的对照动作。三份来源文件仅保存编号、分类结果及必要的数值或布尔指示。原文、复核摘录和密钥均不入库。完整实验需先有相应历史预测，不能用单条原始交互直接推算。默认不联网、不触发新请求。

## 复现

从仓库根目录执行。第一组、第三组仅需既有预测和原始数据，使用 Python 3.11 与 NumPy。第二组另需与 [设计快照](../../results/analysis/intervention-lab/20261230-policy-posterior-v1/design.json) 相同版本的 NumPy、SciPy 和 scikit-learn，以及主目录本地缓存的 Qwen 向量。该版 scikit-learn 会对旧逻辑回归参数 C 给出弃用警告，固定参数以复现实验。以下均默认复核，评分器在临时目录运行后逐文件比对。没有写入旧结果的选项。

```sh
MAIN="${MAIN:-$PWD}"
PY311="$MAIN/cache/joint-vs-separate/venv/bin/python"
PY312="${PY312:-python3.12}"
"$PY311" -B experiments/intervention_lab/run.py
"$PY311" -B experiments/intervention_lab/latent.py
OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 "$PY312" -B experiments/intervention_lab/learn.py --cache "$MAIN/cache/joint-vs-separate"
"$PY312" -B -m unittest discover -s tests -p 'test_intervention_lab*.py'
```

额外核验本地记录需要主目录已存的原始复核、模型预测和训练划分。最后一条重建检索请求并核对样本隔离，另算逐组删除和精确置换检验（exact permutation test，逐一枚举有变化的场景内两组预测的交换情况）。

```sh
OUT=results/analysis/intervention-lab
"$PY311" -B experiments/intervention_lab/extract.py "$MAIN" "$OUT/20261230-policy-pairs-v1/sources.jsonl"
"$PY311" -B experiments/intervention_lab/learning_inputs.py "$MAIN" "$OUT/20261230-policy-posterior-v1/sources.jsonl"
"$PY311" -B experiments/intervention_lab/cue_inputs.py "$MAIN" "$OUT/20261230-policy-cues-v1/sources.jsonl"
"$PY312" -B experiments/intervention_lab/audit.py "$MAIN"
```
