# 复算 Task 3 干预实验

[项目默认组合](../../results/DEFAULT.json)已固定为 `20261230-all-lock-v1`，其中干预采用 `20261230-action-guard-v1/both`。见[发布核验与开发榜估算](../../results/analysis/leaderboard/20261230-actions-rank-v1/REPORT.md)。本页复算实验使用的[原始对照](../../results/CURRENT.json)仍由 [action_lock/core.py](../action_lock/core.py) 核验。Task 1 取 `20261230-level-support-v1/strict`，2a、2b 与原干预沿用 `20261230-combined-lock-v1`。

[实验结果](../../results/analysis/frozen-actions/20261230-action-followup-v1/REPORT.md)的运行编号（run identifier，用来定位一组输入、预测和评分）为 `20261230-action-followup-v1`。仅适用于 `illustrative-v1`。开发、验收、训练五折用 `dev`、`gate`、`train` 标识。每个分区里 `combined.jsonl` 是首选，`expanded.jsonl` 是扩展。这里每行是一个完整的预测对象。

## 验证锁定值与导出结果

在项目根目录使用本地 Python 3.11 环境以及 NumPy、SciPy、scikit-learn 和 threadpoolctl，需备有官方数据、分组和前几轮预测。以下命令都只读已保存的模型回答。结果若已有文件，只接受与新计算结果一致的内容。

```sh
python3 -B -m experiments.action_lock.core
python3 -B -m experiments.action_review.release
python3 -B -m experiments.action_review.audit
PYTHONPATH=tests python3 -B -m unittest test_action_review test_action_calibration test_action_evidence
python3 -B data/official/starting-kit-20261124/evaluate.py results/analysis/frozen-actions/20261230-action-followup-v1/dev/combined.jsonl --gold data/raw/dev.jsonl --task all
```

`release` 在临时目录逐份运行 `src/evaluate.py`，逐条核对锁定的等级、领域和原因，核对候选与 [selected.py](selected.py) 中精简规则的结果。单个分支的原始评分位于 `results/combined/task3/action-followup-<分支>-<分区>/20261230-action-followup-v1/`，例如 [首选开发评分](../../results/combined/task3/action-followup-candidate-dev/20261230-action-followup-v1/metrics.json)。官方起始包的最后一条命令只核对任务 1、2a 和 2b。

## 从已有模型判断完整重放

```sh
python3 -B -m experiments.action_lock.core --seal
for module in action_evidence.run action_calibration.run action_review.run action_review.confirm action_review.crosscheck action_review.stable action_review.consensus action_review.guard action_review.release action_review.audit
do
    python3 -B -m "experiments.$module" || exit 1
done
```

初始复核见 [collect.py](collect.py)，策略条款见 [boundary.py](boundary.py)，相似标注案例见 [anchors.py](anchors.py)，双选复核见 [duel.py](duel.py)，单条重测见 [repeat.py](repeat.py)。不加 `--run` 时只读已保存的结果。所有在线请求的标识、参数和目标分组见各自目录下的 `requests.json`。旧提示与已生成文件保持不变，新实验应使用新的运行编号。

## 在程序中读取

```python
from experiments import current
from experiments.action_lock import core

previous = core.load("dev")
default = current.load("dev")
assert default.keys() == previous.keys()
assert all(default[i][k] == previous[i][k] for i in default for k in core.FIXED)
```

`selected.predict(row, labels, batch, single)` 只使用锁定预测、五份独立标签按当前等级推导的动作、批量与逐条判断。它不读取目标编号或参考答案。未提供有效复核时保留原判，高等级财务审批另按独立标签判定。三个分区的预测保存方式见 [release.py](release.py)。对其他策略或新的目标数据，需要重新定义适用条款和复核范围。
