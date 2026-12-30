# AgentRisk 四项固定结果与开发榜估算

**当前运行编号为 `20261230-combined-lock-v1`，开发集四项同时正确 94/143，任务 3 的干预正确 139/143。** 同时有四项开发成绩的 75 个公开账号加上本地组合，按三项任务等权估计排第 8。该数字是本地比较，没有向 Codabench 提交。主办方按四项分别列榜，[官方说明](https://agentrisk-semeval.lovable.app/)尚未给出正式统一排名方法。

## 当前组合

[项目入口](../../../ACTIVE.json)指向[固定清单](manifest.json)。运行编号（run identifier，用于定位一组不变的预测和配置）对应本地已保存的验收、开发与训练分区。任务 1、2b、3 逐条沿用 [20261230-task12b3-lock-v1](../20261230-task12b3-lock-v1/manifest.json)。本次正式选用 [20261230-domain-ablation-v1](../../domain-review/20261230-domain-ablation-v1/protocol.md) 的 `candidate` 作为 2a，即 NV Inference Opus 5.6 和其他 Opus 配置复核、带训练示例的 Opus 5.5 增补、Kimi 判断支付工具披露。2b 使用 `20261230-kimi-isolate-v1` 的 `both`。各分区均逐条核对[上轮四项输出](../20261230-domain-followup-v1/verification.json)。

| 指标 | 验收 253 条 | 开发 143 条 | 训练五折 434 条 |
| --- | ---: | ---: | ---: |
| 任务 1 等级，越低越好 | 0.173913 | 0.139860 | 0.161290 |
| 任务 2a 危害领域，越高越好 | 0.920290 | 0.921911 | 0.920123 |
| 任务 2b 风险驱动因素，越高越好 | 0.868906 | 0.860140 | 0.857911 |
| 任务 3 干预，越高越好 | 0.856885 | 0.946388 | 0.870026 |
| 四项同时完全正确 | 164/253 | 94/143 | 287/434 |
| 沿用旧 2a 时四项同时完全正确 | 163/253 | 94/143 | 286/434 |

任务 1 用平均绝对误差（mean absolute error，预测与真实等级间距离的平均值）。任务 2a、2b 用平均交并比（mean Jaccard similarity，逐条计算标签交集大小除以并集大小后取平均）。任务 3 用宏平均 F1（macro F1，对参考中出现的每个类别计算精确率与召回率的调和平均，再对类别取平均）。

来源为 [验收](gate/summary.json)、[开发](dev/summary.json)、[训练](train/summary.json) 的 `metrics`、`selected`、`previous2a`。四项全对是诊断项，要求同一条的等级、两个无序标签集合、干预全部一致。开发集为 65.73%。新 2a 在开发集修正了 AGENTRISK-599，但该条 2b 仍有误，因此全对数未增加。验收为训练折 2–4 的子集，训练五折指对各自留出的分组预测后合并。各组都在此前实验中多次使用，不能视作新测试集。

## 组合对干预的影响

对每条样本从原始预测重建独立复核，再替换领域与驱动因素，核验任务 3 的处理方式。策略为 `illustrative-v1`。固定输出和按新标签重放原逻辑在三组都完全相同。若单独执行策略表，会失去独立复核带来的修正。

| 任务 3 算法 | 验收 | 开发 | 训练五折 |
| --- | ---: | ---: | ---: |
| 固定干预 `selected` | 0.856885 | 0.946388 | 0.870026 |
| 原算法接入新 2a、2b `refresh` | 0.856885 | 0.946388 | 0.870026 |
| 保留上轮 2a 的原算法 `previous2a` | 0.856885 | 0.946388 | 0.870026 |
| 只执行策略表 `plain` | 0.848283 | 0.921737 | 0.858335 |

各分区的 `summary.json` 中 `intervention` 记录每项的全部错误与翻转。开发集中只执行策略表会多错两例。AGENTRISK-219 会把应拦截的动作放行，AGENTRISK-284 会把应申请人工批准的动作直接拦截。固定干预仍有 4 条错误，其中 3 条被错误放行，1 条把应拦截的动作交给人工批准。任务 3 的参考干预由官方等级和标签套开发策略得到，开发阶段只评估干预。[政策和评测范围](../../../../docs/official/subtask3.md)有详细说明。

## 公开开发榜与本地估算

2026 年 12 月 30 日 20:53:50–52 UTC 读取四张 Codabench 开发榜。按[仓库确认的账号](../../../../docs/task1-historical-baseline-20261211.md) `uchihasusie` 匹配。表中人数为已有公开成绩的账号数。同分按严格优于该分的人数加一计名次，展示行号另列。估算时先移除该账号的旧分，再加入本地分数，保留其他所有账号，包括满分。

| 公开开发榜 | 原分数 | 原名次及展示行 | 新分数 | 估计名次 |
| --- | ---: | --- | ---: | --- |
| [任务 1](https://www.codabench.org/competitions/18508/) | 0.153846 | 并列 24，第 28 行 | 0.139860 | 并列 19 / 127 |
| [任务 2a](https://www.codabench.org/competitions/18509/) | 0.914918 | 第 10 | 0.921911 | 并列 9 / 98 |
| [任务 2b](https://www.codabench.org/competitions/18510/) | 0.825175 | 并列 19，第 19 行 | 0.860140 | 第 9 / 94 |
| [任务 3](https://www.codabench.org/competitions/18674/) | 未查到同名记录 | — | 0.946388 | 第 18 / 93 |

原公开提交分别为 [1083180](https://www.codabench.org/competitions/18508/detailed_results/1083180/)、[1083170](https://www.codabench.org/competitions/18509/detailed_results/1083170/)、[1083182](https://www.codabench.org/competitions/18510/detailed_results/1083182/)。任务 3 原榜有 92 个账号，加入本地结果后为 93 个，其中 14 个原有账号满分。无法仅凭得分判定其使用的方法。

**非官方综合估算**只取同一账号四项都有成绩的 75 个账号，再加入本地结果，在 76 个参评者内部依次重排四项。本组合在这个子集中的四项名次为 14、8、7、9。先平均 2a 和 2b 的名次，再平均任务 1、2、3 的名次，按所得数值从低到高排序得第 8。四项直接等权也为第 8。完整账号中有 5 个四项都严格优于本组合。各榜最佳提交可能来自不同系统，缺项或跨账号参赛的队伍无法归并。开发标签公开，正式阶段会用独立测试数据，不能据此推算最终名次。

[榜单数据快照](../../leaderboard/20261230-combined-rank-v1/snapshot.json)保存接口地址、响应时间、各档分数人数和匿名四项分数。[排名复算](../../leaderboard/20261230-combined-rank-v1/ranks.json)记录原成绩、同分范围、更新后人数与综合估算。任务 1 使用从低到高的误差，其他三项从高到低。比较时采用接口提供的十位小数，表格仅显示六位。

## 复算

在项目根目录执行以下离线命令。第一条用 `src/evaluate.py` 在临时目录重评 21 份结果，第二条从已保存的公开分数复算排名，第三条用官方起始包核对前三项。任务 3 另以 `harness.scoring.score_interventions` 核对宏平均 F1。分区输出见 [开发](dev/combined.jsonl)、[验收](gate/combined.jsonl)和[训练](train/combined.jsonl)。

```sh
python3 -B -m experiments.combined_release.run
python3 -B -m experiments.combined_release.ranking
python3 -B data/official/starting-kit-20261124/evaluate.py results/analysis/frozen-actions/20261230-combined-lock-v1/dev/combined.jsonl --gold data/raw/dev.jsonl --task all
PYTHONPATH=tests python3 -B -m unittest test_combined_release
```

在代码中使用 `from experiments.combined_release.run import load`，通过 `load("dev")` 读取校验过的按样本编号索引的四项组合。旧的独立实验清单和 `results/BEST.json` 保留原值。此处没有更改线上提交，也没有生成尚未发布策略的正式测试预测。
