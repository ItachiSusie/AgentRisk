# 固定任务 1、2b 和 3，仅替换任务 2a

当前运行编号（run identifier，定位一组已保存输入与输出）为 [20261230-task12b3-lock-v1](../../results/analysis/frozen-actions/20261230-task12b3-lock-v1/manifest.json)。[ACTIVE.json](../../results/analysis/frozen-actions/ACTIVE.json) 指向这份清单。入口文件 [current.py](current.py) 校验清单的 SHA-256 摘要（Secure Hash Algorithm 256-bit，通过文件内容计算的指纹，用于发现改动），并核对当前策略 `illustrative-v1` 和已固定的三个字段。

| 任务 | 字段 | 来源 |
| --- | --- | --- |
| 1 | `risk_severity` | [20261230-task13-lock-v1](../frozen_actions/README.md) |
| 2a | `risk_domains` | 默认沿用 [20261230-kimi-followup-v1](../../results/analysis/frozen-actions/20261230-kimi-followup-v1/REPORT.md) 的领域，允许整组替换 |
| 2b | `risk_drivers` | [20261230-kimi-isolate-v1](../../results/analysis/kimi-residual/20261230-kimi-isolate-v1/protocol.md) 的 `both` 分支 |
| 3 | `intervention` | [20261230-task13-lock-v1](../frozen_actions/README.md) 的原干预，不随新领域重算 |

## 在仓库根目录运行

运行下列命令只读检查所有分区，不请求模型。省略 `--verify` 也会执行相同检查。

```sh
python3 -B experiments/domain_lock/current.py --verify
```

验收 `gate` 共 253 条，开发 `dev` 共 143 条，训练五折 `train` 共 434 条，数量见[锁定清单](../../results/analysis/frozen-actions/20261230-task12b3-lock-v1/manifest.json)的 `splits`。训练五折交叉验证（five-fold cross-validation，把训练集分五组并依次留出一组评估）包含验收样本，同一编号的固定预测可能随分区变化。使用时须同时指定分区和样本编号。

下面的示例从一个现有领域预测文件导入开发集，写入临时目录中新建的 `review` 子目录。省略 `--task2a` 可导出默认组合。输出目录必须是新路径，已有目录即使为空也会被拒绝。

```sh
workdir="$(mktemp -d)"
python3 -B experiments/domain_lock/current.py --split dev \
  --task2a results/combined/task2a/kimi-isolate-both-dev/20261230-kimi-isolate-v1/predictions.jsonl \
  --out "$workdir/review"
```

导入文件采用 JSON Lines（每行一个独立的 JSON 对象）格式，只接受 `example_id` 和 `risk_domains` 两个字段。标签按[官方起始包第 3 节](../../data/official/starting-kit-20261124/README.txt)转换，可用标准名称、别名或从 1 开始的数字编号。输入必须恰好覆盖所选分区，不能重复编号。生成的 `combined.jsonl` 是四任务本地组合文件，包含样本编号和上表四个字段。该入口只适用于现有三个分区。

## 在 Python 中使用

```python
from experiments.domain_lock import current

counts = current.verify()
domains = current.baseline("dev")
rows = current.combine("dev", domains)
```

`combine(split, domains)` 接受按编号索引的标准领域列表，传入 `None` 使用默认领域。返回值以样本编号为键，每行仅包含四个预测字段，列表与输入互相独立。`read_domains(path)` 将官方格式转换为标准领域字典。`export(split, out, task2a=None)` 返回新建的组合文件路径。

执行 `PYTHONPATH=tests python3 -B -m unittest test_domain_current test_domain_lock` 核对摘要、字段、逐条重建结果和覆盖保护。
