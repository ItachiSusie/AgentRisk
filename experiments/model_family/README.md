# 任务 2 的跨模型比较

主报告在 [20261230-family-v1](../../results/analysis/model-family/20261230-family-v1/REPORT.md)。运行编号（run identifier，定位不可覆盖的输入、答案与复算结果）之间的关系如下。

| 编号 | 用途 |
|---|---|
| [20261230-blind-v1](../../results/analysis/model-family/20261230-blind-v1/protocol.md) | 四个模型无示例独立标注，附两次未扩大到完整数据的试用记录 |
| [20261230-sonnet-family-v1](../../results/analysis/sonnet-family/20261230-sonnet-family-v1/REPORT.md) | Sonnet 系列独立标注 |
| [20261230-context-v1](../../results/analysis/model-family/20261230-context-v1/protocol.md) | Qwen3 Next 与 Kimi 阅读近邻示例 |
| [20261230-next-control-v1](../../results/analysis/model-family/20261230-next-control-v1/protocol.md) | 去掉 Qwen3 Next 的示例和校准说明 |
| [20261230-family-v1](../../results/analysis/model-family/20261230-family-v1/protocol.md) | 直接替换、跨系列投票、保守纠错、只增删、改判风险状态 |
| [20261230-choice-v1](../../results/analysis/model-family/20261230-choice-v1/protocol.md) | 两名额外评审反序比较一项与两项标签 |
| [20261230-veto-v1](../../results/analysis/model-family/20261230-veto-v1/protocol.md) | 只检查已有风险判断中的一个标签是否应该保留 |
| [20261230-family-crossfit-v1](../family_crossfit/README.md) | 仅用静态预测拟合标签分类器 |
| [20261230-qwen-family-v1、v2](../qwen_family/README.md) | 从已有本地 Qwen2.5 表示重新训练分类器 |

## 从现有结果离线复验

在仓库根目录使用有项目依赖和 NumPy 的 Python 环境。需要当前工作区的原数据、场景分组、历史预测、固定任务清单及本轮保存的标签文件。以下命令不请求模型，也不需要密钥。

```sh
python3 -B experiments/model_family/score.py
python3 -B experiments/model_family/control.py --score
python3 -B experiments/model_family/resolve.py
python3 -B experiments/model_family/veto.py
python3 -B experiments/model_family/verify.py
PYTHONPATH=tests python3 -B -m unittest test_model_family_comparison test_model_family_run test_family_crossfit test_qwen_family test_sonnet_family test_marginal test_frozen_actions
```

`verify.py` 用临时副本逐目录调用 [src/evaluate.py](../../src/evaluate.py)，并比对同一切片中每行任务 1 等级与任务 3 干预。验证摘要保存在 [verification.json](../../results/analysis/model-family/20261230-family-v1/verification.json)。每组实验的 `summary.json` 包含各分支两项得分，`vs_previous.json` 按场景重抽报告差值、区间、改善与恶化的样本编号和各折分差。单项结果位于 `results/combined/<task>/<prefix>-<arm>-<split>/<run_id>/`，四个主脚本的前缀依次是 `family`、`next-control`、`family-choice`、`family-veto`。

## 采集与数据隔离

线上采集与离线评分分开。采集脚本需要显式传入 `--run` 才能发出请求。运行环境已有 NV Inference 与 OpenRouter 的服务配置，分别只在发请求时从对应的用户私有配置读取密钥。不复制密钥到工作区。原始轨迹与模型推理文本不随本轮结果保存。训练示例只在 `context.py` 中按折选取。所有正式提示均有独立版本，后续新增模型或调整提示时请创建新运行编号。两个模型各遇到的同一条 Qwen3 Next 输出格式问题分别由 [格式提示](../../results/analysis/model-family/20261230-format-v1/request.json)与[数组长度约束](../../results/analysis/model-family/20261230-next-schema-v1/request.json)解决，保留原批次映射和单独的应答记录。

没有调用旧的 `make task3`。正式策略发生变化时需另建任务 3 运行，不能用本次固定动作推断新策略下的收益。
