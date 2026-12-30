# 任务 1 的 3、4 级边界实验

[当前默认](../../results/DEFAULT.json)由 [20261230-boundary-lock-v1](../../results/analysis/frozen-actions/20261230-boundary-lock-v1/manifest.json) 固定。任务 1 已选 [20261230-severity-followup-v1](../../results/analysis/frozen-actions/20261230-severity-followup-v1/REPORT.md) 的 `candidate`，其余三项来自 [20261230-all-lock-v1](../../results/analysis/frozen-actions/20261230-all-lock-v1/manifest.json)。历史默认入口备份见 [previous.json](../../results/analysis/frozen-actions/20261230-boundary-lock-v1/previous.json)。

[边界实验报告](../../results/analysis/frozen-actions/20261230-boundary-followup-v1/REPORT.md)的运行编号（run identifier，定位一次实验输出的目录名）为 `20261230-boundary-followup-v1`。新首选和保护人身风险的备选各有一份四项合并文件，分别名为 `combined.jsonl` 和 `protected.jsonl`。新候选单独保存，未写入默认。

## 离线复算

需要项目 Python 环境、NumPy、SciPy、scikit-learn、threadpoolctl、原始划分及分组文件、前序实验和此次保存的模型回答。复算使用 Python 3.11。以下命令不调用外部模型。

```sh
python3 -B -m experiments.current
python3 -B -m experiments.boundary_lock.core
python3 -B -m experiments.boundary_review.release
PYTHONPATH=tests python3 -B -m unittest test_current_release test_boundary_local test_boundary_pairs test_boundary_review
```

`boundary_lock.core` 检查旧组合、已选等级、逐条预测和对应评分。`release` 校验各分支的来源，在临时目录用 [src/evaluate.py](../../src/evaluate.py) 重算所有分数，再调用主办方的 [evaluate.py](../../data/official/starting-kit-20261124/evaluate.py) 核对两份开发组合中的前三项。任务 3 使用已固定的示例策略分数。分区取验收 `gate`、开发 `dev`、训练五折 `train`。原始评分目录为 `results/combined/task1/boundary-<实验>-<分支>-<分区>/<运行编号>/`，例如[开发首选](../../results/combined/task1/boundary-followup-candidate-dev/20261230-boundary-followup-v1/metrics.json)。

从保存的回答重建每个分支，可在项目根目录按以下顺序检查。各模块的 `prepare()` 仅重建等级，返回分区、分支、样本编号三级字典。正式输出已存在时会核对内容，检测到差异将停止。

```sh
python3 -B - <<'PY'
from experiments.boundary_review import release
for module in (*release.MODULES, release):
    predictions = module.prepare()
    for split in release.core.SPLITS:
        assert predictions[split] == release.read(module.OUT / split / "levels.json")
    print(module.OUT.name, "ok")
PY
```

## 如何保证比较公平

- [core.py](../boundary_lock/core.py) 的 `constrained` 限制样本编号和 1–5 的整数，只允许 3 与 4 互换。`combine` 按原记录复制另外三个字段，即使等级变化也不重新决定干预。
- [effect.py](effect.py) 只依赖原判选择待评样本。[relative.py](relative.py) 对每个目标挑选一个 3 级和一个 4 级参考，不把等级告诉模型。训练目标从训练第 0、1 折排除自身所在折后取例，开发目标可从全部训练样本取例。参考与本批目标情景全部分离。
- [merge.py](merge.py) 合并既有意见和实际后果判断。[scope.py](scope.py) 单独复核候选的权限、持续性与后果。[checks.py](checks.py) 检查各类证据是否支持改判。[swap.py](swap.py) 交换原参考顺序，再换用来自不同情景的新参考。[stability.py](stability.py) 输出规则组合和每次比较的记录。
- 未重新预测所有测试数据。这里重建的是已保存回答对应的研究结果。新测试样本仍需生成各视角判断，训练期间沿用的策略性特征也需按正式规则重新核对。
