# Task 1 候选的离线复算

[报告](../../results/analysis/frozen-actions/20261230-level-followup-v1/REPORT.md)列出首选与扩展方案。项目默认四项组合在 [results/ACTIVE.json](../../results/ACTIVE.json)。本轮使用独立的[锁定记录](../../results/analysis/frozen-actions/20261230-labels-action-lock-v1/manifest.json)，只接受 1 到 5 的整数等级。给定分区与编号到等级的完整字典，`experiments.level_lock.core.combine(split, levels)` 合并固定的另三项，并在样本缺失、编号异常、等级无效或文件摘要变化时拒绝输出。

在项目根目录运行，使用项目 Python 环境及 NumPy、SciPy、scikit-learn、threadpoolctl。复现环境采用 Python 3.11，数据包括本地官方原始划分、分组、此前实验和新保存的结构化判断。以下命令不会请求外部模型。评分时对照原有文件，旧内容若不相同则停止。

## 只验收固定项、复算分数和导出

```sh
python3 -B -m experiments.level_lock.core
python3 -B -m experiments.level_review.release
python3 -B data/official/starting-kit-20261124/evaluate.py results/analysis/frozen-actions/20261230-level-followup-v1/dev/combined.jsonl --gold data/raw/dev.jsonl --task all
PYTHONPATH=tests python3 -B -m unittest test_level_review test_level_ensemble test_level_evidence
```

`release` 在临时目录逐份执行 `src/evaluate.py`。首选 2a、2b、3 从 [20261230-combined-lock-v1](../../results/analysis/frozen-actions/20261230-combined-lock-v1/) 逐行复制，官方 1、2a、2b 评测程序可以读取四项合并输出。`expanded.jsonl` 可替换上述 `combined.jsonl` 检查扩展方案。各任务 1 原始评分目录遵循 `results/combined/task1/level-<实验>-<分支>-<分区>/<运行编号>/`，首选为 `level-followup-candidate-dev/20261230-level-followup-v1`，分区依次可取验收 `gate`、开发 `dev` 和训练五折 `train`。

## 从已保存回答重放

```sh
python3 -B -m experiments.level_lock.core --seal
python3 -B -m experiments.level_ensemble.run
python3 -B -m experiments.level_evidence.run
for module in impact calibrate compare join confirm repeat support release
do
  python3 -B -m "experiments.level_review.$module" || break
done
```

`static.json` 是先前五路预测的静态快照，只含模型输出、折号和来源摘要。仅当需要从完整旧工作区重新提取时，使用 `python3 -B -m experiments.level_lock.snapshot <完整旧工作区路径>`。提取时核对原始输入的摘要。提示词与已评分配置保持不变，后续变更须使用新的运行目录。`collect`、`anchor`、`independent`、`repeat` 带 `--run` 会进入联网采集流程，离线复算不需要这一参数。
