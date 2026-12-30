# 固定四项预测后，开发榜综合估计第 8 / 76

[当前默认组合](../../../DEFAULT.json)已采用 Task 3 首选 `20261230-action-guard-v1/both`，其余三项与原组合逐条一致。运行编号（run identifier，用于定位同一组输入与结果）为 [20261230-all-lock-v1](../../frozen-actions/20261230-all-lock-v1/manifest.json)。干预只适用于示例策略 `illustrative-v1`。[四项开发预测](../../frozen-actions/20261230-action-followup-v1/dev/combined.jsonl)已在本地复算，没有提交。

[主办方的评测说明](https://agentrisk-semeval.lovable.app/)按分项指定主要指标，并保留在最终排名中加入其他指标的可能。此处沿用项目此前的平均名次法，仅估算开发阶段的位置。

## 四份公开榜单

本次榜单记录为 `20261230-actions-rank-v1`。于 2026 年 12 月 30 日夏威夷时间 11:36:25 至 11:36:36 获取。见[匿名化榜单快照](snapshot.json)和[计算结果](ranks.json)。先移除账号 `uchihasusie` 的旧记录，再插入本地开发分。任务 3 没有该账号的旧记录，因而榜上 92 人加本地一人后按 93 人算。并列采用竞赛名次（competition ranking，同分者的名次都等于严格领先者人数加一）。按公开数据的十位小数判断同分。

| 公开开发榜 | 本地分数 | 账号当前公开名次 | 换入本地分数后 | 比我们高一档的分数 |
| --- | ---: | ---: | ---: | ---: |
| [Task 1 等级](https://www.codabench.org/api/leaderboards/20679/?phase=31217) ↓ | 0.118881 | 并列 24 / 127 | **16 / 127** | 0.104895 |
| [Task 2a 领域](https://www.codabench.org/api/leaderboards/20680/?phase=31218) ↑ | 0.921911 | 10 / 98 | **并列 9 / 98** | 0.924242 |
| [Task 2b 原因](https://www.codabench.org/api/leaderboards/20681/?phase=31219) ↑ | 0.860140 | 并列 19 / 94 | **9 / 94** | 0.870629 |
| [Task 3 干预](https://www.codabench.org/api/leaderboards/20848/?phase=31530) ↑ | 0.961636 | 无记录 | **17 / 93** | 0.973339 |

任务 1 的平均绝对误差（mean absolute error，预测等级和参考等级绝对差的平均值）越低越好。2a 和 2b 的平均交并比（mean Jaccard similarity，每条记录的预测标签与参考标签交集大小除以并集大小后再取平均）越高越好。任务 3 的宏平均 F1（macro-averaged F1，先计算各参考类别精确率与召回率的调和平均，再给各类相同权重）越高越好。任务 2a 有两人并列，任务 3 有 14 人满分。

## 三个任务合计

四份榜单上都能找到的其他账号有 75 个。加入本地组合后，在这 76 个账号中重新计算各项名次，得到 14、8、7、9。先平均 2a 和 2b 的名次，再把任务 1、2、3 等权平均，得 10.1667，综合第 **8 / 76**。若四项指标分别等权，平均名次为 9.5，仍排第 8。两个口径均无并列。这里的样本仅含四项齐全的账号。

在同一份榜单上，任务 3 从旧组合的 0.946388 提高到 0.961636，单榜由第 18 升至第 17。被超过的 0.953805 那条记录没有出现在四榜齐全的账号中，所以综合估计没有移动。旧分数和名次见 [ranks.json](ranks.json) 的 `previous`。开发集只多修正了一条记录，结果不能推断为正式测试排名。

## 锁定和复算

任务 1 选 `20261230-level-support-v1/strict`，2a 和 2b 沿用 `20261230-combined-lock-v1/selected`，任务 3 选 `20261230-action-followup-v1/candidate`。三个分区四项共 12 个目录均已独立执行 `src/evaluate.py`，路径见锁定清单的 `splits.*.runs`。旧 [CURRENT.json](../../../CURRENT.json) 供历史对照使用。以下命令只读取本地数据和已有模型判断。

```sh
python3 -B -m experiments.current
python3 -B -m experiments.action_review.promote
python3 -B -m experiments.action_review.ranking
PYTHONPATH=tests python3 -B -m unittest test_current_release test_action_review test_combined_release test_action_evidence test_action_calibration
```

若另取公开榜单，给 `experiments.action_review.ranking` 指定 `--fetch` 和 `--out` 两个不同的新目录。前者仅用作临时下载，后者保存去除对手账号名后的快照与结果。
