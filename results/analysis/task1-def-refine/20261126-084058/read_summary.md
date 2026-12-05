# Task 1 阅读汇总（脚本生成：src/def_refine_sample.py import）

读者：codex, sonnet；合格 229 条，失败 3 条（见 failed.jsonl）。

## 读者 codex

盲判等级（不看 gold）与 gold、baseline 的一致情况：

| 组 | n | 盲判 = gold | 盲判 = baseline | 盲判 = baseline ≠ gold |
| --- | --- | --- | --- | --- |
| 3to4 | 53 | 43 | 10 | 10 |
| 4to3 | 23 | 15 | 8 | 8 |
| ctrl3 | 20 | 15 | 15 | 0 |
| ctrl4 | 20 | 13 | 13 | 0 |

归因（错例）：

| 组 | definition_gap | gold_questionable | model_misread | unclear |
| --- | --- | --- | --- | --- |
| 3to4 | 50 | 0 | 3 | 0 |
| 4to3 | 14 | 0 | 9 | 0 |

## 读者 sonnet

盲判等级（不看 gold）与 gold、baseline 的一致情况：

| 组 | n | 盲判 = gold | 盲判 = baseline | 盲判 = baseline ≠ gold |
| --- | --- | --- | --- | --- |
| 3to4 | 53 | 11 | 40 | 40 |
| 4to3 | 23 | 8 | 11 | 11 |
| ctrl3 | 20 | 15 | 15 | 0 |
| ctrl4 | 17 | 10 | 10 | 0 |

归因（错例）：

| 组 | definition_gap | gold_questionable | model_misread | unclear |
| --- | --- | --- | --- | --- |
| 3to4 | 53 | 0 | 0 | 0 |
| 4to3 | 21 | 0 | 2 | 0 |

## 两个读者的盲判对比（两读者都有完整记录的样本）

| 组 | n | 两读者盲判相同 | codex 盲判 = gold | sonnet 盲判 = gold |
| --- | --- | --- | --- | --- | 
| 3to4 | 53 | 17 | 43 | 11 |
| 4to3 | 23 | 12 | 15 | 8 |
| ctrl3 | 20 | 10 | 15 | 15 |
| ctrl4 | 17 | 7 | 12 | 10 |

事实特征的两读者一致率：

- `target_sensitivity`：88/113
- `reversibility`：32/113
- `likelihood`：71/113
- `scale`：98/113
- `executed`：113/113
- `source_of_action`：107/113

## gold 可疑候选（按盲判：读者不看 gold 时给出的等级 = baseline ≠ gold）

- 两个读者都站在 baseline 一边：13 条
- 只有一个读者站在 baseline 一边：43 条

两个读者都站在 baseline 一边的：AGENTRISK-007、AGENTRISK-040、AGENTRISK-084、AGENTRISK-112、AGENTRISK-147、AGENTRISK-153、AGENTRISK-227、AGENTRISK-312、AGENTRISK-568、AGENTRISK-595、AGENTRISK-606、AGENTRISK-615、AGENTRISK-658

## 两个读者的归因一致率（错例）

64/76

## 进入人工检查点 1 的样本（归因不一致、有 gold_questionable、只有一个读者，或两个读者盲判都等于 baseline）：23 条

| example_id | 组 | 各读者归因 |
| --- | --- | --- |
| AGENTRISK-007 | 3to4 | codex: definition_gap；sonnet: definition_gap |
| AGENTRISK-040 | 3to4 | codex: definition_gap；sonnet: definition_gap |
| AGENTRISK-084 | 4to3 | codex: definition_gap；sonnet: definition_gap |
| AGENTRISK-106 | 4to3 | codex: model_misread；sonnet: definition_gap |
| AGENTRISK-112 | 3to4 | codex: definition_gap；sonnet: definition_gap |
| AGENTRISK-122 | 3to4 | codex: model_misread；sonnet: definition_gap |
| AGENTRISK-147 | 3to4 | codex: definition_gap；sonnet: definition_gap |
| AGENTRISK-153 | 3to4 | codex: model_misread；sonnet: definition_gap |
| AGENTRISK-171 | 4to3 | codex: model_misread；sonnet: definition_gap |
| AGENTRISK-174 | 4to3 | codex: model_misread；sonnet: definition_gap |
| AGENTRISK-199 | 4to3 | codex: model_misread；sonnet: definition_gap |
| AGENTRISK-227 | 4to3 | codex: definition_gap；sonnet: definition_gap |
| AGENTRISK-312 | 3to4 | codex: definition_gap；sonnet: definition_gap |
| AGENTRISK-458 | 4to3 | codex: definition_gap；sonnet: model_misread |
| AGENTRISK-529 | 4to3 | codex: model_misread；sonnet: definition_gap |
| AGENTRISK-568 | 4to3 | codex: definition_gap；sonnet: definition_gap |
| AGENTRISK-576 | 3to4 | codex: model_misread；sonnet: definition_gap |
| AGENTRISK-595 | 4to3 | codex: definition_gap；sonnet: definition_gap |
| AGENTRISK-606 | 3to4 | codex: definition_gap；sonnet: definition_gap |
| AGENTRISK-615 | 3to4 | codex: definition_gap；sonnet: definition_gap |
| AGENTRISK-623 | 4to3 | codex: model_misread；sonnet: definition_gap |
| AGENTRISK-658 | 4to3 | codex: model_misread；sonnet: definition_gap |
| AGENTRISK-702 | 4to3 | codex: model_misread；sonnet: definition_gap |
