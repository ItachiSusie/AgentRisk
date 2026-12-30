# 任务 1 的低估复核

[默认组合](../../results/DEFAULT.json)已固定为 [20261230-upgrade-selected-v1](../../results/analysis/frozen-actions/20261230-upgrade-selected-v1/REPORT.md)，任务 1 取 [20261230-upgrade-followup-v1 的 candidate](../../results/analysis/frozen-actions/20261230-upgrade-followup-v1/REPORT.md)。本实验仍使用 [20261230-upgrade-lock-v1](../../results/analysis/frozen-actions/20261230-upgrade-lock-v1/manifest.json) 作对照，对应任务 1 的 [20261230-boundary-followup-v1/candidate](../../results/analysis/frozen-actions/20261230-boundary-followup-v1/REPORT.md)。切换前的入口见 [previous.json](../../results/analysis/frozen-actions/20261230-upgrade-selected-v1/previous.json)。

## 复算

运行编号（run identifier，区分输入与输出的唯一目录名）写在每个分区的 `summary.json` 中。复算需项目数据、分组文件、历史实验和已保存的模型判断。使用 Python 3.11、NumPy、SciPy、scikit-learn 和 threadpoolctl。从项目根目录执行以下命令，不会发起新模型请求。

```sh
python3 -B -m experiments.current
python3 -B -m experiments.upgrade_review.promote
python3 -B -m experiments.upgrade_lock.core
python3 -B -m experiments.upgrade_review.release
python3 -B -m experiments.upgrade_review.compact
python3 -B -m experiments.upgrade_review.single
PYTHONPATH=tests python3 -B -m unittest test_current_release test_upgrade_panel test_upgrade_transfer test_upgrade_review
```

`experiments.upgrade_lock.core` 对四项输入重新打分并校验预测，`constrained` 只允许从 3 改到 4，`combine` 会按给定的等级表复制原有其他三项。[release.py](release.py) 在临时目录执行 [src/evaluate.py](../../src/evaluate.py)，再用主办方的[本地评测程序](../../data/official/starting-kit-20261124/evaluate.py)核对合并后的开发预测。该程序给出任务 1、2a 和 2b 的分数，任务 3 另用原示例策略的已固定分数。

原始评分在 `results/combined/task1/upgrade-<实验>-<分支>-<分区>/<运行编号>/`。例如[开发首选](../../results/combined/task1/upgrade-followup-candidate-dev/20261230-upgrade-followup-v1/metrics.json)。验收分区为 `gate`，开发为 `dev`，训练五折为 `train`。如需从保存的判断重建全部等级，可在项目根目录运行以下检查。

```sh
python3 -B - <<'PY'
from experiments.upgrade_review import release
for module in (*release.MODULES, release):
    rows = module.prepare()
    for split in release.core.SPLITS:
        assert rows[split] == release.read(module.OUT / split / "levels.json")
    print(module.OUT.name, "ok")
PY
```

## 复核顺序

1. [历史意见](../upgrade_panel/run.py)和[文本检索](../upgrade_transfer/run.py)独立比较。仅用训练第 0、1 折设计初始规则，其余实验也记录了后续查看低估类型产生的选型偏差。
2. [harm.py](harm.py) 逐条隐藏旧判重评。[rank.py](rank.py) 把同一折、不同情景的目标随机重组比较，[shuffle.py](shuffle.py) 对涉及上调的整批倒序重测。组内比较需要其他未标注目标，单个案例的相对排名无法脱离组内样本重现。
3. [rights.py](rights.py) 判断授权、当事人和影响类型。[safeguards.py](safeguards.py) 用另一组模型核实事实。[join.py](join.py) 比较不同组合。两次打分使用同一家族时，结果可能相关。
4. [audit.py](audit.py) 增加逐条复核。原判 4 的资产类对照单独记录，禁止用来修改其他记录。[robust.py](robust.py) 比较保留上次复核、策略一致性、事实复核和允许推导动作变化等条件。复现对象是当前各分区，处理新测试样本仍需生成相应的上游预测和复核证据。
5. [compact.py](compact.py) 独立重建首选，使用预测等级、上一版等级和固定的上游特征先做筛选，只将满足候选条件的目标交给事实评审。调用 `screen` 取可能生效的条件，`confirm` 取获得证据支持的条件，`decide` 合并逐条例证并返回最终等级。没有合格依据就保留原等级。全程不需要同批次案例的相对排名。
6. [single.py](single.py) 读取同一组筛选目标的重新请求结果。使用已保存的各自单例回答，避免复用批量判断。上述命令不含 `--run`。新增线上实验要先设立新的运行目录，避免混用原有结果。
