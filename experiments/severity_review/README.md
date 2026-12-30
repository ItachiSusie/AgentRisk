# 只调整任务 1 的离线复算

[实验报告](../../results/analysis/frozen-actions/20261230-severity-followup-v1/REPORT.md)对应运行编号（run identifier，定位本次输出的唯一目录名）`20261230-severity-followup-v1`。项目当前默认仍由 [results/DEFAULT.json](../../results/DEFAULT.json) 指定。此次输入为 [20261230-task23-lock-v1](../../results/analysis/frozen-actions/20261230-task23-lock-v1/manifest.json)，其中 2a、2b、3 的每条预测都来自已选组合。即使任务 1 等级改变，也不重算任务 3。

## 复算与核验

从项目根目录执行。需本地官方数据、分组、前序实验与已保存的模型判断。复算使用 Python 3.11、NumPy、SciPy、scikit-learn 和 threadpoolctl。以下命令只读已保存的回答，无需模型密钥。已有文件须与生成内容一致，发生差异时会停止。

```sh
python3 -B -m experiments.severity_lock.core
python3 -B -m experiments.severity_review.release
python3 -B -m experiments.severity_review.audit
PYTHONPATH=tests python3 -B -m unittest test_current_release test_severity_policy test_severity_model test_severity_review
```

`release` 从逐条重测的结果导出两组预测，在临时目录中用 [src/evaluate.py](../../src/evaluate.py) 复算所有新分支和已固定的四项对照。评分目录按 `results/combined/task1/severity-<实验>-<分支>-<分区>/<运行编号>/` 排列。首选开发结果为 [severity-followup-candidate-dev](../../results/combined/task1/severity-followup-candidate-dev/20261230-severity-followup-v1/metrics.json)。`audit` 用主办方的 [starting kit](../../data/official/starting-kit-20261124/evaluate.py) 再检查开发集的 1、2a、2b，并核对四项合并文件与固定项。任务 3 只用本地示例策略评分。

## 从已存模型回答重建各组候选

依次执行下列模块。可用各模块的 `prepare()` 仅重建等级，返回分区、分支、样本编号三级字典。若更换提示、阈值或模型，需使用新运行目录，保持现有提示和回答不变。

```sh
set -e
for module in severity_policy.run severity_model.run severity_review.join severity_review.frontier severity_review.adjudicate severity_review.stable severity_review.release severity_review.audit
do
  python3 -B -m "experiments.$module"
done
```

- [match.py](match.py) 每条取四个已标注的相似案例。每个案例来自不同的情景组，排除整批目标所属的情景。训练目标只从第 0、1 折中排除当前折后取例，开发目标可使用全部训练样本。
- [minor.py](minor.py) 检查轻微损失。[frontier.py](frontier.py) 和 [join.py](join.py) 结合旧证据决定何时改判。
- [interval.py](interval.py) 给两名评审相反顺序的选项，允许选择其他等级。[adjudicate.py](adjudicate.py) 将其与不提供选项的判断、相似案例判断结合。
- [repeat.py](repeat.py) 按原始有效回答逐条重测。[stable.py](stable.py) 用第一次与重测结果过滤改判。[independent.py](independent.py) 和 [short.py](short.py) 单独记录 DeepSeek 的盲评与格式补测，不参与选型。

通过 `experiments.severity_lock.core.combine("dev", levels)` 合并开发等级字典和其他三项。分区还可取验收 `gate` 或训练五折 `train`。缺失、额外编号、非整数等级和越界值均会被拒绝。这里的复现范围是已有样本及保存的模型回答，新测试数据仍需生成相应模型输出。
