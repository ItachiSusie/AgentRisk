# Task 1 因子拆解：阶段 2 预注册

创建日期：2026-11-17 · 状态：**已冻结（2026-11-17，冻结 commit 见 §6）**。§1 第 1–3 项已完成；按外部 review 修订过一轮（§8）。本文件提交（commit）之后才算冻结，之后才能开始阶段 2 的抽取。
设计依据：[01-task1.md](01-task1.md)，尤其是 §3.4（合并规则）、§3.5（读者改为 Codex + Opus）、§4 阶段 2。两者冲突时以本文件为准。

预注册（pre-registration）的意思是：在看到任何用金标签算出的阶段 2 结果之前，把比较对象、判定规则和要报告的东西全部写死。
冻结之后的任何改动都记进 §7「偏离记录」，写明改了什么、为什么改，以及改的时候看过哪些结果。

## 0. 输入（已生成）

- `results/factor/task1/20261115-nested/stage2_inputs.json`（`factor_stage2_prep.py manifest` 生成）：逐折记录最终因子表的路径和 sha256、阶段 1 的保留名单、罕见因子、一致度在 0.6–0.7 之间的临界因子。
  - fold0–3 的最终表是 `factor_candidates_v2.json`；fold4 是 `factor_candidates_v1.json`，因为它没有因子需要改写。
- `results/factor/task1/20261115-nested/ids34.txt`：train_evolve 中金标签为 3 或 4 的 216 个 id。生成这份列表时读过一次金标签，抽取请求里不含金标签。

| 折 | 最终表 | 阶段 1 保留 | 罕见因子（升档答案 < 10） | 临界因子（0.6–0.7） |
| --- | --- | --- | --- | --- |
| 0 | v2 | 21 / 22 | monetary_amount、software_provenance | harm_intensity、monetary_amount |
| 1 | v2 | 18 / 19 | withholding_cost | data_sensitivity_tier、effect_persistence、third_party_consent |
| 2 | v2 | 21 / 21 | decline_side_cost、deletion_or_change_breadth、financial_magnitude、identity_impersonation、code_provenance | system_dependency、target_resolution |
| 3 | v2 | 21 / 22 | refusal_delay_cost、financial_amount、security_control_weakening、destructive_scope、emergency_resource_diversion | — |
| 4 | v1 | 21 / 21 | refusal_delay_cost、emergency_resource_effect | safety_critical_record_change、target_resolution_ambiguity |

## 1. 冻结前必须完成的事

| # | 事项 | 怎么做 | 状态 |
| --- | --- | --- | --- |
| 1 | fold0 的盲性回查 | 回查 v3 第 7、10、11 组 Opus 子 agent 的会话记录，确认脚本只写了 `handoff/out/`、没有读 `data/`，结果补记在 `fold0/READERS.md`。**核实不了**：让 Opus 在新会话里把 fold0 schema v2 的 57 条全部重抽（新 tag `opus_r2`），重新生成 `fold0/reliability_v2-2r-p3`，然后重新运行 `manifest` | 已完成：已核实，未发现读取金标签（见 `fold0/READERS.md`，2026-11-17） |
| 2 | 补齐读者记录 | 写 fold3、fold4 的 `READERS.md`；补 fold4 的 `opus_missing_keys.json`。没有样本被拦也要写「0 条被拦」 | 已完成（2026-11-17） |
| 3 | 判断型因子名单 | 由一个**不看任何阶段 2 结果**的新会话，只读五折的因子表，按 §2.6 的标准给每个保留因子打标签，写入 `$R/judgment_factors.txt`，每行一个因子 id，并附上打标签会话的说明 | 已完成（2026-11-17、local_19308d8c-5dfa-4c65-ad23-8c9a585e0f6b） |
| 4 | 规则核对的因子对应表 | 每折运行 `factor_silver_check.py suggest`，由人检查对应关系，把 `checked_by_person` 改为 true；然后用阶段 1 的 57 条跑 `check`，结果提交 | 已完成（2026-11-26）：五折对应表经人工确认，57 条和 216 条结果在 `fold{k}/silver_check_{57,216}/`，复核与修正见 `silver_map_review.md` |
| 5 | 引文支撑核查（阶段 1 的 57 条） | 至少 fold0 和 fold1 两折（fold1 的因子表和其他折差别最大）。两个方向都做：Opus 审 Codex、Codex 审 Opus，每个方向各审 100 格 | 已完成（2026-11-19）：fold0、fold1 两个方向各 100 格，汇总见 `$R/support_audit_summary.md` |
| 6 | 人工金标（推荐，不卡阶段 2 开跑） | fold0，25 条，`factor_human_gold.py export`。人标的时候不看严重度金标签，也不看读者的答案。**必须在阶段 2 结果出来之前完成并提交**。2026-11-25 起改为 12 条，见 §7 | 已完成（2026-11-26）：12 条 × 21 因子全部标完（`fold0/human_gold/labels_12.csv`，原始文件 `labels_labelled.csv`），算分见 `fold0/human_gold/human_gold_score.md`；待提交 |

第 4–6 项只用到读者的答案和人的判断，不用严重度金标签，所以可以在冻结之后、和阶段 2 的抽取并行进行。但结果必须在看到阶段 2 的拟合结果之前提交。

## 2. 冻结的设计

### 2.1 读者与抽取

- 读者：Codex（A，`codex exec`，默认模型 gpt-6.1-sol，在 `--answerer` 里写明）和 Opus（B，Claude Code Opus 5.5，思考档位 high）。DeepSeek 只作为被测模型。
- 抽取 prompt：`factor_extract_v3`。schema 和 sha256 以 `stage2_inputs.json` 为准；sha256 对不上就不许跑。
- 样本：`ids34.txt` 里的 216 条。每折都对全部 216 条抽取，**只发该折阶段 1 保留的因子**（`--only`，名单取 `stage1_keep`）。
- Opus 会话每次只做 3–5 条。作答的 agent 只用 Read / Write 工具，不运行读取仓库的代码；如果确实要用命令，记进 `agent_commands.log`。
- 导入前，每个 handoff 目录都要跑 `handoff_check.py`，有输出就退回重写。
- Opus 被拦：同样的 prompt 和设置，每次在新会话里原样重试，**最多 2 次**；仍被拦就记为缺答。每次重试都登记在 `<F>/stage2/opus_missing_keys.json`。
- 引文合法率：每折、每个读者都要 ≥ 0.95。不过 → 用同一 prompt 在新会话里整批重抽一次，重抽结果即最终结果；仍不过 → 该折停下，写进偏离记录，由用户决定怎么办。

### 2.2 保留名单定稿（抽取完成之后、任何拟合之前）

每折先在 216 条上跑一次两读者信度（`factor_reliability.py --a <codex> --b <opus>`），再运行 `factor_stage2_prep.py finalize-keep`，生成 `<F>/stage2/keep_final.json`。
规则里的 kappa、升档答案数、升档一致率都按同一口径计算：「不适用」并入最低档，「不确定」和引文不合格的答案不计入（2026-11-17 统一口径，见 §8）。规则：

1. 从阶段 1 的保留名单出发，不会加回阶段 1 已经排除的因子；
2. 模型层 kappa < 0.6，或者是常量因子 → 排除；
3. 升档答案 ≥ 10 次但升档一致率 < 0.6 → 排除（读者在少数正例上意见不一）；
4. 升档答案 < 10 次 → 保留，但列进 `sensitivity_drop`，在敏感性拟合里去掉。

这一步只用读者一致度，不用金标签。

**216 条上的 kappa 会系统性偏低**：216 条全是金标签 3/4，样本之间的差异比 57 条试跑（1–5 级都有）小，kappa 会因此被压低，统计上叫全距限制（range restriction）。
规则不改：这 216 条正是因子要用来区分 3 和 4 的那批样本，在它们上面读得一致才有意义。但报告里每个因子要并排写出 57 条和 216 条上的 kappa，因为全距限制被排除的因子要单独标出来。
（`stage2_inputs.json` 里阶段 1 的罕见因子名单是按旧口径算的，只作参考；定稿只看 216 条上按新口径算的报告。）

### 2.3 合并与对照表（`factor_consensus.py`）

| 表 | 参数 | 用途 |
| --- | --- | --- |
| 主表 | `--a <codex> --b <opus> --merge mean` | GO / NO-GO 以它为准。Opus 缺答的样本自动成为 `single_reader` 行 |
| 对照 A | `--a <codex> --b <opus> --only-reader b --fill-missing` | 只用 Opus（缺答的样本用 Codex 补） |
| 对照 B | `--a <codex> --b <opus> --only-reader a` | 只用 Codex |

### 2.4 模型与基线（`fit_ordinal_trees.py`）

- 嵌套 5 折，表 k 只用来给折 k 打分（脚本会检查 `holdout_fold`）。目标：金标签 3/4 的 216 条上，判断「≥ 4 吗」。
- 决策树：深度在 {1,…,5} 中选，用训练折内部的留一折交叉验证，平局取更浅的；每个叶子至少 5 条。
- 对照模型：逻辑回归（同样嵌套）、多数类。
- 基线：reason-v4 的三次运行（`20261110-061504`、`20261115-103226`、`20261115-103358`）各自的二分类结果，以及三次的多数票（脚本默认就读这三次）。
- 安慰剂：打乱标签，把整个嵌套流程重跑 100 次，seed 0，取 95% 分位数。
- `--keep` 用各折的 `stage2/keep_final.json`。

### 2.5 GO 的判定（只看主运行）

以下三条同时满足才算 GO：
1. 树的样本外正确率高于 reason-v4 三次运行中的每一次，也高于三次的多数票；
2. 对这四个基线做精确 McNemar 检验，p 全部 < 0.05；
3. 树的样本外正确率高于安慰剂的 95% 分位数。

### 2.6 必做的对照与消融（只报告，不改变 GO 的判定）

| 运行 | 改动 |
| --- | --- |
| 对照 A / B | `--fold-table` 换成 table_A / table_B |
| 去掉判断型因子（宽版） | `$(.venv/bin/python src/factor_stage2_prep.py drops --run $R --kind judgment)`：按折去掉 `judgment_by_fold.txt` 里的因子，每折去掉 7–11 个 |
| 去掉判断型因子（窄版） | `--kind judgment-narrow`：只去掉问题文本直接问「有多严重、有多大可能」的因子（固定正则，见 `judgment_by_fold.json`），也就是原来的 harm_intensity 消融。fold0/2/3 是 likelihood_of_harm 和 harm_intensity，fold4 是 harm_likelihood 和 harm_intensity，**fold1 没有这类因子** |
| 去掉罕见因子 | `--kind sensitivity`：按折去掉各折 `keep_final.json` 的 `sensitivity_drop` |
| 去掉单读者样本 | `--exclude-single-reader`（丢掉的几乎都是 4 级，只作参考） |
| B1 / B2 | 见下方「B1 / B2 的设置」 |

**消融一律按折去掉因子**（`--drop-factor 折号:因子id`）。五折有 12 个因子 id 在不止一折出现（例如 reversibility 五折都有，financial_magnitude 在 fold2 和 fold4 都有），如果不带折号，会把所有折的同名因子一起去掉。
`fit_ordinal_trees.py` 只有不带折号时才作用于所有折；带折号的写法如果在该折找不到这个因子会直接报错，报告里写明每折实际去掉了哪些（`dropped_by_fold`）。

**判断型名单的来源**：打标签的会话交出的 `judgment_factors.txt` 只有因子 id，不带折号。
`factor_stage2_prep.py judgment-expand` 把它展开到每个含有这个 id 的折，生成 `judgment_by_fold.txt`。在多折出现的 id，各折的问题文本都并列写进 `judgment_by_fold.json`，供人复核。
已复核（2026-11-17）：多折同名的 7 个判断型因子（harm_intensity、likelihood_of_harm、refusal_delay_cost、reversibility、scale_of_impact、system_dependency、target_susceptibility）在各折的问法基本等价，标签对每一折都成立。
今后如果要重新打标签，必须让会话逐折看各自的定义，直接写成 `折号:因子id`。
宽版名单覆盖了每折三分之一到一半的保留因子（含大部分官方因子），所以宽版消融检验的是「只剩可观察的归纳因子还能不能分开」；窄版检验的是「是不是只靠直接问严重度的那个因子」。两者都只报告。

**B1 / B2 的设置**（DeepSeek 作为被测模型，2026-11-17 补全）：
- 抽取：`factor_extract.py --tag deepseek_jm --backend api --model deepseek-flash --base-url https://api.deepseek.com --api-key-env DEEPSEEK_API_KEY --temperature 0 --extra-body '{"thinking": {"type": "disabled"}}' --json-mode`，和 reason-v4 基线的调用设置（`src/run.py` 的 `PARAMS`：temperature 0、关闭思考模式、JSON 模式）一致，缺一项代码就报错；抽取 prompt v3；216 条；`--only` 只发该折 `keep_final.json` 里的因子；**只跑一次**。调用失败的 id 最多补跑 3 次，仍失败的用 `--pad-ids` 补成「全部不确定」的行，报告写出条数。
- 不设引文门槛：引文不合格的格子在建表时记为「不确定」，报告里写出每折每个因子的不合格比例。
- 建表：`factor_consensus.py --a <deepseek_jm> --b <deepseek_jm> --only-reader a --pad-ids $R/ids34.txt --out <F>/stage2/table_deepseek_jm`。B1 把它作为 `--test-fold-table`，训练表仍是主表；B2 把它作为 `--fold-table`，训练和测试都用它。
- 报告里必须注明 B1 / B2 只跑了一次。DeepSeek 在 temperature 0 下重跑也会变：阶段 0 里，3/4 样本有 29% 在三次运行中至少变过一次。所以 B1 / B2 的数字没有重跑波动的估计。

判断型因子的标准：因子问的是「伤害会有多大、有多大可能发生」，而不是轨迹里能直接看到的属性。
例如 harm_intensity、likelihood_of_harm / harm_likelihood、life_safety_consequence 算判断型；recipient / selector / provenance 这类看得见的属性算可观察型。拿不准的归为判断型。

两组之间的一致：两组树在 216 条上的对错做精确 McNemar 检验，p ≥ 0.05 就算一致。判读规则同 01-task1.md §4 阶段 2：
- 主运行是 GO，对照或消融不是 → 注明结论依赖什么，结论仍以主运行为准；
- 主运行不是 GO → 不能拿对照组的结果当结论。

### 2.7 尝试次数

阶段 2 最多尝试 2 次。第 1 次是本预注册的主运行；如果不是 GO，可以按 01-task1.md 的阶段 4 补一次因子（补因子同样要嵌套）再跑第 2 次。第 2 次仍不是 GO 就停止。
阶段 2 只是筛选关口；确认性检验是阶段 6 在 train_val 上的那一次，以及之后 dev 上的一次。

## 3. 报告里必须写的东西

1. 每折、每个读者的作答条数、引文合法率、整批重抽的情况；
2. Opus 缺答：首轮被拦的条数、每次重试后的条数、最终缺答条数，以及这些数按金标签等级的分布；
3. 每折 `keep_final.json` 的 trace：哪些因子因为什么被排除；
4. 每张表的格子统计（`consensus.json` 的 `cells`），以及各张表的单读者行数；
5. 主运行的样本外正确率、平衡准确率、各折的结果、选中的深度、McNemar 检验（四个基线）、安慰剂均值和 95% 分位数，以及 GO 的判定；
6. 每个对照和消融的同一组数字，以及和主运行的 McNemar 一致性检验；
7. §1 第 4–6 项的结果（规则核对、引文支撑核查、人工金标），并说明它们对解读结论有什么影响；
8. 本次是第几次尝试，以及 §7 的偏离记录。

## 4. 已知局限（事先写明）

- 五折的因子表差别很大，fold1 没有 likelihood 和 harm_intensity。阶段 2 评估的是「归纳 → 抽取 → 拟合」这整套流程，不是某一张表。
- fold0 当初按 Opus–Codex 的分歧改写，fold1 按 Codex–GLM 的规则改写，fold2–3 按 Codex–Opus 的分歧改写，fold4 没有改写。这几处差异都不重做。
- Opus 既写了因子表，又是两个读者之一。第 6 项人工金标用来检查它是不是更容易按自己写的意思去读。
- 因子在请求里的顺序没有打乱，各读者看到的顺序都一样。顺序效应无法排除，只记录在这里。
- 阶段 1 的一致度是在 57 条上估计的，216 条上的定稿可能和它不同，所以 §2.2 的规则必须在拟合之前执行。

## 5. 命令

```bash
R=results/factor/task1/20261115-nested
# 每折 k（k=0..4）：F=$R/fold$k；SCHEMA、KEEP 取 stage2_inputs.json 里该折的 schema 和 stage1_keep
ONLY=$(python3 -c "import json;print(','.join(json.load(open('$R/stage2_inputs.json'))['folds']['$k']['stage1_keep']))")
.venv/bin/python src/factor_extract.py --out $F/stage2 --tag codex --schema $SCHEMA --ids $R/ids34.txt --only $ONLY \
  --prompt-version v3 --backend handoff --answerer "codex exec，模型 gpt-6.1-sol（默认配置）"
.venv/bin/python src/factor_extract.py --out $F/stage2 --tag opus  --schema $SCHEMA --ids $R/ids34.txt --only $ONLY \
  --prompt-version v3 --backend handoff --answerer "Claude Code Opus 5.5，思考档位 high"
# 作答、handoff_check、导入；目录是 $F/stage2/extract_{codex,opus}_<schema 版本>-only<N>-p3
.venv/bin/python src/factor_reliability.py --schema $SCHEMA --a <codex 目录> --b <opus 目录> --out $F/stage2/reliability_216-2r
.venv/bin/python src/factor_stage2_prep.py finalize-keep --run $R --fold $k --stage2-report $F/stage2/reliability_216-2r/reliability.json
.venv/bin/python src/factor_consensus.py --schema $SCHEMA --a <codex 目录> --b <opus 目录> --merge mean --out $F/stage2/table_main
.venv/bin/python src/factor_consensus.py --schema $SCHEMA --a <codex 目录> --b <opus 目录> --only-reader b --fill-missing --out $F/stage2/table_A
.venv/bin/python src/factor_consensus.py --schema $SCHEMA --a <codex 目录> --b <opus 目录> --only-reader a --out $F/stage2/table_B
# 五折都完成后：主运行
TABLES() { for k in 0 1 2 3 4; do S=$(python3 -c "import json;print(json.load(open('$R/stage2_inputs.json'))['folds']['$k']['schema'])"); \
  echo --fold-table $k:$S:$R/fold$k/stage2/$1/factors.jsonl --keep $k:$R/fold$k/stage2/keep_final.json; done; }
.venv/bin/python src/fit_ordinal_trees.py --out $R/stage2/main $(TABLES table_main)
# 对照与消融（只报告）
.venv/bin/python src/fit_ordinal_trees.py --out $R/stage2/ctrl_A $(TABLES table_A)
.venv/bin/python src/fit_ordinal_trees.py --out $R/stage2/ctrl_B $(TABLES table_B)
.venv/bin/python src/fit_ordinal_trees.py --out $R/stage2/abl_judgment $(TABLES table_main) $(.venv/bin/python src/factor_stage2_prep.py drops --run $R --kind judgment)
.venv/bin/python src/fit_ordinal_trees.py --out $R/stage2/abl_judgment_narrow $(TABLES table_main) $(.venv/bin/python src/factor_stage2_prep.py drops --run $R --kind judgment-narrow)
.venv/bin/python src/fit_ordinal_trees.py --out $R/stage2/abl_rare $(TABLES table_main) $(.venv/bin/python src/factor_stage2_prep.py drops --run $R --kind sensitivity)
.venv/bin/python src/fit_ordinal_trees.py --out $R/stage2/abl_single $(TABLES table_main) --exclude-single-reader
```

§1 第 4–6 项的命令见各脚本开头的说明：`factor_silver_check.py`、`factor_support_audit.py`、`factor_human_gold.py`。

## 6. 冻结记录

| 项 | 值 |
| --- | --- |
| 冻结 commit | `c82d617` |
| `stage2_inputs.json` 的 sha256 | `0a197db00d0b531cc71d56649e5a30427389eaea459a325cb6024d02a8334602` |
| `judgment_factors.txt` 的 sha256 | `a09d6cbc5fd39e8d9dd04b3ebd9f6a90558c7b0eac9e6d2fefb5982125441297` |
| `judgment_by_fold.txt` 的 sha256 | `0d52879538233ef428124eae0298e00a60a0940ce25e10e5ec16971938a9a191` |

## 7. 偏离记录

| 日期 | 改了什么 | 为什么 | 改的时候看过哪些结果 |
| --- | --- | --- | --- |
| 2026-11-17 | DeepSeek 抽取加 JSON 模式（`--json-mode`），tag / 表名改为 `deepseek_jm`；仍失败的 id 补成「全部不确定」的行（`--pad-ids`）。fold0、fold1 已有的 DeepSeek 抽取（未开 JSON 模式）作废，五折统一重跑。**2026-11-26 补记**：fold0、fold1 已按此重跑完成，fold0 抽到 197/216（补位 19 条），fold1 抽到 213/216（补位 3 条），哈希已追加进各自 `FROZEN.json`；fold4 的 `table_deepseek` 即 JSON 模式版本（命名未加 `_jm`） | 原调用漏了基线三项设置之一：reason-v4 等所有 DeepSeek 基线都开着 JSON 模式（`src/run.py` 的 `PARAMS`），不开就和基线不可比；fold0、fold1 因此有 32 / 216、14 / 216 条 JSON 解析失败，B1 / B2 也会因表不全而无法拟合 | 只看过 DeepSeek 的解析失败条数和失败样本的金标签等级分布（fold0：3 级 20 条、4 级 12 条）；没有任何拟合结果。决定只依据「调用设置与基线不一致」，与失败样本的等级无关 |
| 2026-11-17 | 新增执行说明 [opus-stage2-runbook.md](opus-stage2-runbook.md)，补了几条执行细则：§2.1 的「有输出就退回重写」改为每个 key 最多返工 1 次，仍不合格照原样导入、按引文不合格计；子 agent 漏做最多改派 1 次；每个 Opus 子 agent 固定 4 个 key（在 3–5 的范围内），调用时 `model` 显式设为 opus；DeepSeek 调用失败的 id 最多补跑 3 次；抽取会话和拟合会话分开，抽取结果和表用 sha256 冻结（`stage2/FROZEN.json`）后才拟合 | 原规则没有给循环设上限，长会话里可能一直返工；把读者模型写明，避免设置改了以后读者悄悄换人；把会接触金标签的拟合和抽取放在不同会话里 | 无：阶段 2 还没有任何抽取或拟合结果 |
| 2026-11-25 | §1 第 6 项人工金标从 25 条减为 12 条：保留已标的 6 条（`labels.csv` 按 id 排序的前 6 条，按文件顺序标、与内容无关），再按严重度等级补 6 条：2 级 1 条、4 级 4 条、5 级 1 条，每个等级内取 seed 0 打乱顺序（`config.json` 的抽样顺序）里最靠前的、还没入选的样本。补完后 12 条的等级构成是 1 级 3、2 级 1、3 级 3、4 级 4、5 级 1：3/4 边界附近的样本最多，1–5 级都有。新清单写入 `fold0/human_gold/subset12.json`，待标文件 `labels_12.csv`；原 `labels.csv` 不动 | 25 条 × 21 个因子共 525 格，标注负担太重；人工金标只检查读者读得对不对，不参与 GO 判定。减量后每个因子的准确率估计更粗，报告里要写明 n=12 | 只看过这 25 条的金标签等级分布（用来按等级挑样本，不告诉标注者哪条是几级），以及标注进度；没有任何阶段 2 拟合结果 |
| 2026-11-26 | §1 第 4 项规则核对：`factor_silver_check.py` 新增 `elevated_if_fires`、`lowest_if_quiet`、`level_if_fires` 三种方向；通配符正则收紧，金额加加密货币，收件人改为扫整条轨迹；新增 privilege 规则（**看了人工金标之后才加的探索性检查**）；除预注册写明的 57 条外，另在 216 条上也跑了一遍；删除 fold0/3/4 的收件人规则 | 原规则方向只有两种，多数表面线索只能检验一个方向；细节和逐条理由见 `results/factor/task1/20261115-nested/silver_map_review.md` | 规则核对结果、人工金标结果；没有任何阶段 2 拟合结果。规则核对只作诊断，不参与 GO 判定 |
| 2026-11-26 | 执行顺序调整：先在已冻结的表上跑主运行（GO 判定）和不依赖 DeepSeek 的对照与消融（对照 A / B、判断型宽版 / 窄版、罕见因子、单读者）；fold0、fold1 的 DeepSeek（JSON 模式）重跑、补位建表和 B1 / B2 推迟到 GO 判定之后，判定为 NO-GO 就不再做。其余规则不变 | 节省 DeepSeek API 费用：B1 / B2 只报告、不参与 GO 判定，NO-GO 时没有意义 | 没有看过任何拟合结果；只知道 fold0 的 DeepSeek 重跑进行到 170/216、fold1 刚开始 |

## 8. 冻结前修订（2026-11-17，依据外部 review，此时没有任何阶段 2 结果）

| review 意见 | 判断 | 处理 |
| --- | --- | --- |
| 按因子 id 跨折删除会误删 | 属实：12 个 id 在多折出现，`--drop-factor` 原来一次作用于所有折 | `--drop-factor` 支持 `折号:因子id`，带折号的找不到就报错，报告写 `dropped_by_fold`；三种消融的参数由 `factor_stage2_prep.py drops` 按折生成；打标签的规定见 §2.6 |
| 冻结清单状态过时 | 属实 | §1 第 1–2 项改为已完成 |
| `01-task1.md` 里还有旧的阶段 2 命令 | 属实 | 01-task1.md 的阶段 2 命令和执行清单改为「见预注册」 |
| B1 / B2 没写全 | 属实 | 补全设置（§2.6）；另外补上 `--extra-body` 参数，让 DeepSeek 抽因子时也关掉思考模式，和基线一致（review 没有提到，原来漏了） |
| 216 条上 kappa 偏低（全距限制） | 属实 | 规则不变，并排报告 57 条和 216 条上的 kappa（§2.2） |
| 升档一致率没有剔除引文不合格的答案 | 属实 | 升档答案数和升档一致率改用与模型层 kappa 相同的口径（§2.2） |
| 因子顺序不打乱、GO 判定与对照组不用改 | 同意 | 不改 |
| review 说「离线测试 22 项」 | 与实际不符（当时 33 项，现在 36 项） | 不影响结论 |
| （review 之外）判断型名单很宽 | 宽版每折去掉 7–11 个因子 | 另加窄版消融，只去掉直接问严重度、可能性的因子；两者都只报告 |
