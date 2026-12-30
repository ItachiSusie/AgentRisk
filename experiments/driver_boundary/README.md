# 任务 2b 驱动因素复核

三次探索均保持任务 1 固定，单独评价任务 2b 的风险驱动（risk driver，导致动作出现实质风险的原因）。[第三次](../../results/analysis/driver-boundary/20261230-boundary-v3/REPORT.md)的预定候选在验收、训练五折和开发都有小幅提升，但没有达到验收要求。原有任务入口和默认输出不变。

| 运行编号（run identifier，定位输入、代码和预测） | 测试内容 | 结果 |
|---|---|---|
| [20261230-boundary-v1](../../results/analysis/driver-boundary/20261230-boundary-v1/REPORT.md) | 静态模型意见、文字与复核依据、动作向量、授权与范围二分类 | 选中的文字模型验收退步 |
| [20261230-boundary-v2](../../results/analysis/driver-boundary/20261230-boundary-v2/REPORT.md) | 用户要求的具体程度、跨标签共享证据 | 主候选退步，共享模型有小幅收益 |
| [20261230-boundary-v3](../../results/analysis/driver-boundary/20261230-boundary-v3/REPORT.md) | 多方确认、低等级下的补报和下游干预检查 | 验收、五折及开发同向上升，未达预案门槛 |

## 证据边界

- [数据入口](data.py)只读取固定模型的独立判断及已完成的证据复核。沿用 [inputs.required](../static_crossfit/inputs.py) 对证据重建静态触发条件。领域、驱动专家的可用性与 [specialists.selected](../fixed_level/specialists.py) 的静态规则逐条核实。原判含检索示例时仅在推断后用作比较依据。没有根据检索预测拟合模型，没有使用样本编号或场景编号预测。
- 使用[既有分组](../../results/analysis/group-holdout/20261230-group-v1/selection.json)。调优两折互换、验收只用调优的两折拟合、五折交叉验证（five-fold cross-validation，每次用另外四折拟合并在未参与拟合的一折上评价）、开发用完整训练入选记录拟合。场景不能横跨折。已有检索可能使用同属验收集合的其他折的标注。完全不检索的控制分支独立列出。
- 历史对照和此前结果依赖同一批已观察样本，多次探索后需独立新样本才能验证。各实验的候选只在本实验的预案范围内解释。所有任务 2b 结果在 `results/combined/task2b/driver-boundary-<分支>-<切片>/<运行编号>/`，包含配置、逐条标签和 [src/evaluate.py](../../src/evaluate.py) 的分数。重复运行时已存在的结果只能校验，不能覆写。
- 源数据按项目约定存放在 `data/raw/`。按[项目说明](../../data/README.md)准备原始文件后即可用下列命令复核所有任务 2b 分数，含 145 份运行目录、36,864 条预测。三份核对记录分别见 [v1](../../results/analysis/driver-boundary/20261230-boundary-v1/audit.json)、[v2](../../results/analysis/driver-boundary/20261230-boundary-v2/audit.json)、[v3](../../results/analysis/driver-boundary/20261230-boundary-v3/audit.json)。

```sh
python3 -B experiments/driver_boundary/verify.py
```

## 从本地模型输出复现

在项目根目录运行，`CACHE_ROOT` 指向保存了本地复核记录的主检出目录，作为缺失输入的只读来源。第一组还需要 `cache/joint-vs-separate/features.npz`。所需输入文件及摘要均在各实验的 `inputs.json`，不包含原交互或复核原文。三次实验使用 Python 3.11.15 和对应的 [依赖版本](../../results/analysis/driver-boundary/20261230-boundary-v1/frozen.json)。不发出模型请求。第一次复算脚本的 `verify` 模式也会重新验证调优组的选型。

```sh
CACHE_ROOT="${CACHE_ROOT:-$PWD}"
export VECLIB_MAXIMUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
envdir=$(mktemp -d)
uv venv "$envdir/venv" --python 3.11.15
py="$envdir/venv/bin/python"
uv pip install --python "$py" numpy==2.4.6 scipy==1.17.1 scikit-learn==1.9.1
"$py" -B experiments/driver_boundary/run.py --cache-root "$CACHE_ROOT" verify
"$py" -B experiments/driver_boundary/shared.py --cache-root "$CACHE_ROOT"
"$py" -B experiments/driver_boundary/confidence.py --cache-root "$CACHE_ROOT"
"$py" -B -m unittest discover -s tests -p 'test_driver_boundary.py'
```
