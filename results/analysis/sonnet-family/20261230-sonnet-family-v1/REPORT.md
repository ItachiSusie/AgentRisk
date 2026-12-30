# Sonnet 独立判断两类标签

**保留原方案。** 本次运行（run identifier，定位结果的唯一编号）为 `20261230-sonnet-family-v1`。[预案](protocol.md)指定的两个指标均下降。验收样本已参与早期实验，本次为探索性对照。

平均交并比（mean Jaccard similarity，逐条计算两组标签的交集占并集比例再取平均，越高越好）来自 [summary.json](summary.json)。主对照 `previous` 取自 `20261230-size-review-v1/candidate`，次对照 `any` 取自 `20261230-consistent-v1/any`。训练集五折交叉验证（five-fold cross-validation，将训练集分五份，每份依次作为评估集）包含验收的第 2–4 折，折号从 0 开始。

| 任务 | 方案 | 验收 253 条 | 开发 143 条 | 训练五折 434 条 |
| --- | --- | ---: | ---: | ---: |
| 2a | previous | 0.90975 | 0.91492 | 0.90937 |
| 2a | any | 0.90777 | 0.91492 | 0.90822 |
| 2a | sonnet | 0.83860 | 0.86830 | 0.85061 |
| 2b | previous | 0.86232 | 0.85548 | 0.85177 |
| 2b | any | 0.85178 | 0.84266 | 0.83833 |
| 2b | sonnet | 0.75626 | 0.77855 | 0.75614 |

按场景进行配对自助重抽样（paired cluster bootstrap，同时重复抽取同一组场景中的两种预测以估计差值的不确定性）。见 [summary.json](summary.json) 的 `splits.gate.vs_previous`。

| 验收任务 | 相对主对照的差值 | 90% 置信区间 | 改善条数 | 下降条数 |
| --- | ---: | --- | ---: | ---: |
| 2a | −0.07115 | [−0.09973, −0.04359] | 11 | 35 |
| 2b | −0.10606 | [−0.13831, −0.07378] | 11 | 51 |

将下降样本与 [验收预测](gate/predictions.json) 对齐，2a 有 14 条、2b 有 22 条从主对照的两个实质标签减为一个。同样的变化仅使 2a 改善 5 条、2b 改善 6 条。直接删去 Sonnet 未选的第二个标签风险较高。

## 调用与复算

- 全部 131 批通过项目命令行客户端（command-line interface，通过终端调用模型）请求 `claude-sonnet-5-5`，推理强度低。首次在客户端用量记录出现额外模型名时中止。[续跑程序](../../../../experiments/sonnet_family/resume.py)读取该批已有缓存，保持原提示和参数继续未完成批次。共 3 批 11 条同时记录 `claude-sonnet-5`，其中验收 5 条、开发 5 条、调参 1 条，无法单独确认每条的实际生成版本。批号见 [summary.json](summary.json) 的 `mixed_sonnet_batches`。
- 所有 577 条均由本地缓存校对后计分。任务 1 和 3 的输出逐条与 `20261230-task13-lock-v1` 一致。项目评分器 `src/evaluate.py` 对 `results/combined/task2{a,b}/sonnet-family-{any,previous,sonnet}-{gate,dev,train}/20261230-sonnet-family-v1/` 共 18 目录复算一致。
- 在仓库根目录执行下列命令可离线复算与检查，不调用模型。

```sh
python3 -B experiments/sonnet_family/score.py
PYTHONPATH=tests python3 -B -m unittest test_sonnet_family
```
