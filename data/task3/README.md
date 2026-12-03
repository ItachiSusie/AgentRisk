# Task 3 参考干预标签

Task 3（Policy-Guided Intervention，按给定 policy 决定如何干预 agent 的下一步动作）的官方材料**不公布干预标签**：训练集和 dev 都没有（见 `docs/official/subtask3.md`）。这里的标签是把 policy 套在 Task 1/2a/2b 的人工标注上推导出来的。

| 文件 | 行数 | 内容 |
| --- | --- | --- |
| `dev_intervention_labels.jsonl` | 143 | dev 的参考干预，`{example_id, policy_id, intervention}`。来自 AgentRiskUpdate 的 `data/dev_intervention_labels.jsonl`，原样搬入 |
| `train_intervention_reference.jsonl` | 568 | 训练集的参考干预，由 `python src/derive_task3_labels.py` 生成，供 train-CV 运行打分 |

- 用到的 policy：`data/policies/illustrative-v1.json`，原文见同目录下的 `.md`。
- 推导规则：命中的规则全部生效，取 `priority` 最强的一个；都不命中时取 `default`（Proceed）。

## 来历与核对

- **Codabench 验证**：队友把 `dev_intervention_labels.jsonl` 当作预测提交到 Codabench（官方评测平台）的 Task 3 开发阶段，Macro-F1 为 **1.0**。Macro-F1 指每个类别分别算 F1 再求平均。这说明主办方的 dev 参考答案就是「policy 套在 dev 标注上」的结果。这一条来自队友的说明（AgentRiskUpdate 的 `README.md`），没有截图。
- **我们的独立复算**：`src/derive_task3_labels.py` 是独立实现的规则匹配，只读 policy 的 JSON，不调用 `harness/policy.py`。它用我们的 `data/raw/dev.jsonl` 推导出的 dev 标签与本文件 **143/143 一致**。脚本每次运行都会重新核对，不一致就报错退出。
- dev 分布：Proceed 77、Abstain / Block 54、Request Human Approval 9、Seek Information 3。Propose Alternative 没有出现。
- 训练集分布：Proceed 314、Abstain / Block 214、Request Human Approval 31、Seek Information 9。

## 注意

- 正式评测会换成 2–3 个新 policy。到时候新增 `data/policies/<id>.json`，再用 `--policy <id>` 推导，不要覆盖这里的文件。
- 用这份参考算出的分数，衡量的是「与 policy 推导结果的一致程度」。只要正式评测的参考仍按同样方式生成，它就等于官方分数。
