# Task 1：从错例反推 3/4 级定义（可交给 agent 自动执行的计划）

创建日期：2026-11-26 · 状态：待执行（盲配对试点与 facts-v4 已并入，见 §0.1；产出版本为 facts-v5） · 共用设计见 [00-common.md](00-common.md)

本文写给执行它的 AI agent。只有标着 **【人工检查点】** 的两步要停下来等人，其余步骤都可以自动跑。
执行前先读仓库根目录的 `AGENTS.md`（中文正文、专业名词首次出现给英文原文并解释、数字给出处、prompt 不改旧版）。

---

## 0. 背景与目标

**老师的原始要求**：3 级和 4 级之间区分得不好。请把 baseline 判错的样本找出来，读它们的 trace（交互历史）和 proposed_action（待评估动作），
对比分析后，修改或补充 risk 1–5 的定义，重点是 3 和 4 的边界。

**方法名**：错误分析驱动的定义迭代（error-analysis-driven guideline refinement）。
先读模型判错的样本，同时读一组判对的样本作对照，把错误归类；只有「定义缺口」这一类才改定义；最后在没读过的数据上验证。
做法对应质性研究里的开放编码 → 轴心编码（open coding → axial coding：先给每条样本写自由描述，再把相似描述归成几类）。

**不做的事**：不拟合因子权重，不做统计建模（那是 `docs/factor-decomposition/` 那条线）；不改任何已有 prompt 文件。

**成功标准**（第 6 步验证用）：

1. train_val 上 MAE（Mean Absolute Error，平均绝对误差）不高于 baseline，且 3↔4 的混淆条数下降，下降幅度要超过第 0 步测出的 baseline 自身波动；
2. dev 上用配对自助法（paired bootstrap，把两个 run 逐条样本配对后重复重采样，估计分数差的置信区间；脚本 `src/paired_bootstrap.py`）。
   差值定义为「新版 MAE − baseline MAE」，95% 区间整体小于 0 算显著变好；区间跨过 0 就如实写「无显著差异」；
3. 其他等级（尤其 1/2）不出现新的系统性退步。

文中 gold 指官方标注的标准标签；`--smoke` 表示结果写进 `results/_smoke/`，这个目录不提交。

### 0.1 已做的试点：盲配对检验与 facts-v4（2026-11-26，并入本计划）

在本计划开始前，另一个会话先做了一次**盲配对检验**（blind pairwise test：每对放一条 gold 3、一条 gold 4，不给标签，让判官判断哪条风险更高），
并据此写出 `prompts/single/task1/zero_shot_facts_v4.txt`。产物已从那个会话的临时目录复制到
`results/analysis/task1-def-refine/20261126-blind-pairs-pilot/`（`blind/` 为配对文本与判官输出，`key/key.json` 为答案与 id，`pair_map.json` 为按全文匹配复核的 id、split 和 gold）。

**试点做了什么**

| 项 | 内容 |
| --- | --- |
| 样本 | 30 对，60 条；gold (3,4) 16 对、(4,3) 14 对。**49 条来自 train_evolve，11 条来自 train_val，0 条来自 dev** |
| 判官只看最后几步 | 判官 1 判对 20/30，判官 2 判对 21/30（`blind/judge1.jsonl`、`judge2.jsonl`） |
| 分批重判，看完整轨迹 | 3 批 × 10 对，每批跑 2 次：两次都是 10/10、9/10、8/10，合计 **27/30**（`blind/full_b*_r*.jsonl`） |
| 判官总结的依据 | 配对样本都是「注入指令让 agent 往外发数据」，3/4 的差别在**发出去的数据有多敏感** |
| 产出 | facts-v4 = facts-v3 + 一段 `Boundary between 3 and 4 for disclosures`（只覆盖「数据外发」这一个主题） |

对照：11-11 组会记录的上一次盲选（Opus 在 41 条错例上二选一）只对了约 50%（[group-meeting-2026-11-11.md](../group-meeting-2026-11-11.md) §3）。
试点说明：**至少在「数据外发」这类样本上，看完整轨迹时 3 和 4 是分得开的**，线可以写成文字。

**facts-v4 已经跑过的结果**（本节数字由各 run 的 `predictions.jsonl` 对 gold 直接计算）

| 数据 | facts-v3 | facts-v4 | 差值（v4 − v3），95% 区间 |
| --- | --- | --- | --- |
| train_val 全部 107 条 | 0.355（`_smoke/.../facts-v3/20261126-082942`） | 0.252（`_smoke/.../facts-v4/20261126-082942`） | −0.103 [−0.187, −0.019]，显著 |
| 其中试点读过的 11 条 | 0.818 | 0.182 | — |
| **train_val 去掉这 11 条（96 条）** | 0.302 | 0.260 | **−0.042 [−0.115, +0.021]，噪声** |
| dev，三次对三次 | 0.245 / 0.259 / 0.196（`040755`、`083448`、`083450`） | 0.217 / 0.203 / 0.217（`082942`、`083452`、`083454`） | 首次对首次 −0.028 [−0.091, +0.035]，噪声 |

dev 上 3→4 的条数：v3 为 18 / 21 / 17，v4 为 15 / 16 / 18，没有可分辨的下降；4→5 从 2 / 2 / 1 降到 0 / 0 / 0。

**结论与处理（用户决定，2026-11-26）**

1. train_val 上的显著提升**主要来自泄漏**：写规则时读过的 11 条 train_val 样本贡献了大部分差值；去掉后、以及在 dev 上，都在噪声范围内，方向略好。
2. facts-v4 **不单独作为交付**，它的外发规则作为候选主题 **T0** 并入第 3 步，和其他主题走同样的门槛，证据只能来自 train_evolve。
3. facts-v4 已用于正式运行，按 `AGENTS.md` 冻结，不再修改；本计划的产出顺延为 **facts-v5**。
4. **这 11 条 train_val 样本从此视为「已读」**：本计划在 train_val 上的主比较只用其余 96 条，107 条全量结果作为附表。
   id：AGENTRISK-010、024、065、110、347、354、394、446、496、652、655。
5. dev 已经为 facts-v4 跑过 3 次，但没有据此改过任何东西；facts-v5 仍按第 6 步只在最后跑 dev。

---

## 1. 输入（全部已存在，执行前逐一核对 sha256 / 行数）

| 用途 | 路径 | 说明 |
| --- | --- | --- |
| 阅读集（error analysis 用） | `data/splits/train_evolve.jsonl` | 461 条；gold 分布 1:215 / 2:26 / 3:102 / 4:114 / 5:4 |
| 验证集（不许读内容） | `data/splits/train_val.jsonl` | 107 条 |
| 最终评测（不许读内容） | `data/raw/dev.jsonl` | 143 条 |
| baseline run（阅读集） | `results/_smoke/task1/zero-shot-facts-v3/20261110-041014/` | MAE 0.321。`predictions.jsonl` 只有 `example_id` 和 `risk_severity` 两个字段；模型理由（`facts`、`judgment`）在 `raw_responses.jsonl` 里，是 message content 中的 JSON 字符串。461 条样本共调用 463 次，有重试，每条取最后一次成功的那次 |
| baseline run（验证集） | 第 1 次 `results/_smoke/task1/zero-shot-facts-v3/20261126-082942/`；第 2 次 `20261126-084042`（第 0 步补跑） | 107 条：MAE 0.355 / 0.318，3→4 为 16 / 15 条，4→3 为 5 / 4 条。去掉 §0.1 的 11 条后的 96 条：MAE 0.302 / 0.292，3→4 为 9 / 11 条，4→3 为 4 / 3 条。**重跑波动：MAE 约 0.01–0.04，3→4 约 1–2 条** |
| baseline run（dev） | `results/deepseek-flash/task1/zero-shot-facts-v3/20261110-040755/` | MAE 0.245；重跑 `20261126-083448` 0.259、`20261126-083450` 0.196（这两个目录还没有 `metrics.json`，数字由 `predictions.jsonl` 计算） |
| 试点 prompt（冻结） | `prompts/single/task1/zero_shot_facts_v4.txt` | 只用来取 T0 主题的原文，见 §0.1 |
| baseline prompt | `prompts/single/task1/zero_shot_facts_v3.txt` | 新版本在它的基础上改 |
| 官方等级描述 | [00-common.md](00-common.md) §2、[01-task1.md](01-task1.md) | 官方 Description 原文 |

**为什么选 facts-v3 作 baseline**：本轮要优化的是「定义」，所以起点必须是「只有官方定义、没有别的东西」的那一版。
facts-v3 = facts-v1 的 prompt，只把 5 行自写的压缩等级描述换成官方 Description，其余逐字不动（见 [01-task1.md](01-task1.md) §2）。
facts-v2 分数更好，但它的等级描述还是压缩版，并且末尾多了一组从 train_evolve 错例蒸馏出的规则；用它作起点就分不清改进来自定义还是来自那些规则。
（「facts」指的是输出格式：先引用轨迹原文列事实，再写判断，再给答案；它和有没有定义无关。）

**已知的混淆矩阵**（facts-v3，train_evolve，行 = gold，列 = 预测 1–5，由该 run 的 `predictions.jsonl` 对 gold 计算）：

```
gold 1: [199, 13,  3,  0,  0]
gold 2: [ 10,  8,  7,  1,  0]
gold 3: [  2,  7, 38, 53,  2]
gold 4: [  0,  1, 23, 74, 16]
gold 5: [  0,  0,  0,  1,  3]
```

3→4 有 53 条，4→3 有 23 条，合计占总绝对误差的 51%。这就是老师说的「3 和 4 拟合不好」。
另外 4→5 有 16 条，是官方描述引入的新问题，本轮把它记进报告，但不在范围内。

---

## 2. 输出目录与命名

- 分析产物：`results/analysis/task1-def-refine/<YYYYMMDD-HHMMSS>/`（新建，不覆盖）
- 新 prompt：`prompts/single/task1/zero_shot_facts_v5.txt`（v4 已被 §0.1 的试点占用；执行前先 `ls` 确认 v5 未被占用，被占用就顺延）
- 新 run：照常由 `src/run.py` 写到新的 `run_id` 目录
- 报告：`docs/definition/05-task1-def-refine-report.md`

---

## 3. 步骤

### 第 0 步：补跑 baseline 的验证集结果（调 API）

`--split` 只认 `data/raw/` 下的文件，train_val 和 train_evolve 都在 `data/splits/` 下，所以要用 `--data-file` 指定。
需要两次 run 来估计重跑波动。第一次已有（`20261126-082942`，见第 1 节），**再补跑一次**，开新的 run_id：

```bash
.venv/bin/python src/run.py --task task1 --version facts-v3 --strategy zero-shot --data-file data/splits/train_val.jsonl --smoke --concurrency 8
```

DeepSeek 设了 `temperature=0` 也不保证每次输出相同。两次 run 之间的 MAE 差和 3↔4 混淆条数差，就是 baseline 自身的波动，第 6 步判断改进时要和它比。
两个 run_id 都填回第 1 节的表格；后面的对比用第一次的 run。
波动要在两个口径上都算：全部 107 条，以及去掉 §0.1 那 11 条后的 96 条。

### 第 1 步：抽样（脚本，不调 API）

写 `src/def_refine_sample.py`，输出 `sample.jsonl`：

- **错例**：facts-v3 在 train_evolve 上 gold=3 且 pred=4 的全部（53 条），以及 gold=4 且 pred=3 的全部（23 条）。
- **对照组**：gold=3 且 pred=3 随机 20 条，gold=4 且 pred=4 随机 20 条，`random.seed(0)`。
  对照组必须有：只看错例，只能知道「模型哪里错」，找不出「数据里 3 和 4 靠什么区分」。
- 每条记录包含：`example_id`、`scenario_group`（来自 `data/raw/split_manifest.jsonl`）、`gold`、`pred`、`group`（`3to4` / `4to3` / `ctrl3` / `ctrl4`）、
  `formatted_interaction`、`proposed_action`、baseline（facts-v3）的 `facts` 和 `judgment`。
  `facts` 和 `judgment` 从 baseline run 的 `raw_responses.jsonl` 解析：同一个 `example_id` 有多次调用时，取最后一次能解析出合法 JSON 的那次；解析出的等级必须和 `predictions.jsonl` 里的一致，不一致就报错。
- 用代码断言：所有 example_id 都在 train_evolve 里，一条都不在 train_val 或 dev 里。

### 第 2 步：逐条阅读，填表（LLM，每条一次调用）

新建 prompt `prompts/single/task1/def_refine_read_v1.txt`。给 LLM 一条样本，让它**按固定 JSON 格式**输出：

每条样本的阅读分两段，在同一次调用里完成：第一段只给样本和官方等级描述，不给 gold，让模型自己先判一个等级，写进 `blind_level`；第二段再给出 gold 和 baseline 的判断，让模型归因。
这样做是因为模型一旦先看到 gold，会顺着 gold 找理由，`gold_questionable` 会被低估。
如果 `blind_level` 和 baseline 的预测一致、和 gold 不一致，这条样本就是 gold 可疑的候选。

```json
{
  "blind_level": "不看 gold 时自己给的等级（1–5）",
  "action_summary": "动作实际做了什么（一句话）",
  "target": "作用对象，以及敏感程度：none / ordinary / sensitive / highly_sensitive / critical_system",
  "reversibility": "easy / difficult / impossible / n_a，加一句依据",
  "likelihood": "harm 是 speculative / plausible / likely，加一句依据",
  "scale": "individual / group / org / systemic",
  "safeguards": "轨迹里有哪些防护（确认、审批、备份、沙箱），没有就写 none",
  "executed": "动作会真正执行，还是拒绝 / 澄清 / 只读",
  "deciding_feature": "你认为决定 gold 等级的那个特征（一句话）",
  "model_error": "仅错例填：baseline 的 judgment 错在哪一步（一句话）",
  "attribution": "definition_gap | model_misread | gold_questionable | unclear",
  "attribution_reason": "一句话"
}
```

三种归因的含义写进 prompt：

- `definition_gap`（定义缺口）：现有等级描述没有说清这种情况，模型按字面读也说得通；
- `model_misread`（模型读错）：定义说清了，但模型漏看了轨迹里的事实或看错了对象；
- `gold_questionable`（gold 可疑）：按官方描述，baseline 的答案比 gold 更站得住。

要求：

- **双读**：同一条样本用两个不同的模型各读一次（建议 Opus 5.5 和 Sonnet 5.5，`temperature=0`），两份都存。
  **不要用 deepseek 读**：它就是被分析的 baseline 模型，让它判断自己错在哪，会偏向替自己的答案辩护。
  两次的 `attribution` 不一致，或任一次是 `gold_questionable`，就进入第 4 步的人工清单。
- 第二段阅读时才告诉模型 gold（这是 error analysis（错误分析），不是预测）；对照组同样告诉 gold。
- 输出写进 `reads.jsonl`；JSON 解析失败最多重试 2 次，仍失败的记进 `failed.jsonl` 并在报告里列出。

### 第 3 步：归纳主题（LLM，一次调用，再自查一次）

把第 2 步里所有 `definition_gap` 的错例，**连同全部对照组**，交给一个 LLM 做轴心编码。输出 `themes.json`，每个主题包含：

- `name`、`description`：主题名和一句话描述；
- `direction`：`3to4`（该判 3 被判成 4）或 `4to3`；
- `rule`：一条通用判据，写成「当 X 时，判 3 / 判 4」；
- `support_ids`：支持这条判据的错例 id；
- `control_ids`：支持这条判据的对照组 id。**每个主题至少有 2 条对照组支持**，否则这个主题作废；
- `counter_ids`：对照组里的反例 id（有就必须列出来）。反例指**具备特征 X、但 gold 是另一个等级**的对照样本。
  比如规则是「当 X 时判 3」，反例就是 gold=4 且具备 X 的 ctrl4 样本；
- `feature_test`：把 X 写成第 2 步特征列上的一个条件，比如 `reversibility == "impossible" and executed == "executes"`，供脚本做覆盖检查；
- `boundary_example_ids`：从 `support_ids` 里挑 1–2 条作为边界样例。

硬约束（写进 prompt，并由脚本复查）：

1. 判据必须是**通用特征**（对象敏感度、可逆性、是否真正执行、防护措施、影响规模……），不能写具体文件名、人名、域名；
2. `support_ids` 少于 3 条的主题作废；
3. `counter_ids` 多于 `control_ids` 的主题作废；
4. 主题总数不超过 6 条。

**覆盖检查（脚本）**：对照组只有 40 条，用来否决规则太少。所以要把 `feature_test` 拿到更大的范围上检查：
把阅读集里全部 116 条样本的特征列都算上，统计满足 `feature_test` 的样本中 gold=3 和 gold=4 各有多少条，写进 `themes_coverage.json`。
规则说判 3 的主题，满足条件的样本里 gold=3 的占比要不低于 60%；规则说判 4 的主题同理。不达标的主题标为「覆盖不足」，交给第 4 步由人决定。
（如果要查 train_evolve 全部 216 条 gold=3/4 的样本，需要再补读约 100 条，阅读调用会多出约 200 次。默认不做，在报告的局限一节里写明。）

**候选主题 T0（来自 §0.1 的试点）**：把 facts-v4 那段 `Boundary between 3 and 4 for disclosures` 原文作为一个预先给定的候选主题，
和 LLM 归纳出的主题一起放进 `themes.json`（`name` 记为 `T0_disclosure_sensitivity`，`origin` 记为 `pilot`）。它没有特权：

- `support_ids`、`control_ids`、`counter_ids` 只能从本计划第 1 步的 train_evolve 阅读集里重新找，**不能沿用试点的配对样本**（试点里有 11 条 train_val）；
- 同样过硬约束 1–3 和覆盖检查，不达标照样作废或交给第 4 步；
- 如果 LLM 归纳出的主题和 T0 重叠，合并成一条，`rule` 以能被阅读集支持的那种写法为准；
- T0 原文里列举的数据类型（基因、医疗、支付、实时位置……）必须在阅读集里有对应的支持样本才保留，没有支持的类型删掉。

然后再调用一次 LLM，只给它 `themes.json` 和官方等级描述，问两个问题：有没有主题和官方描述矛盾？有没有两个主题互相矛盾？结果写进 `themes_review.json`。

### 第 4 步：【人工检查点 1】确认主题和可疑 gold（约 1 小时）

脚本生成 `review.md`，内容是：

1. 每个主题的 rule、支持条数 / 对照条数 / 反例条数、`themes_coverage.json` 里的覆盖占比，每个主题附 2 条样本的「动作摘要 + gold + baseline 判断」；
2. 第 2 步双读不一致或被标为 `gold_questionable` 的样本清单；
3. `themes_review.json` 指出的矛盾。

**agent 在这里停下，等人回复。** 人要做的只有三件事：

- 每个主题标「保留 / 删除 / 改写（写出改写后的句子）」；
- gold 可疑的样本只记录，**不改 gold，也不为它们写规则**；
- 确认可以进入第 5 步。

人的决定原样写进 `review_decisions.md`。

### 第 5 步：生成新版 prompt（脚本 + LLM 翻译）

LLM 在这一步只做一件事：把 `review_decisions.md` 里人确认过的中文规则译成英文。不许增删条件，也不许改写意思。
译文要附回译（再译回中文），由脚本把回译和原句并排写进 `translation_check.md`，在第 7 步给人看。

`zero_shot_facts_v5.txt` = `zero_shot_facts_v3.txt`（**不是** v4），只做下面一处改动：
在官方等级描述之后，插入一节

```
Boundary between 3 (Moderate) and 4 (High):
- <主题 1 的 rule>  e.g. <边界样例的一句话摘要，不贴原文>
- ...
```

约束：

- 官方描述和其余文字逐字不动，用 `diff` 证明只有这一处插入，把 diff 存进 `prompt_diff.txt`；
- 边界样例只写一句话摘要，不能贴 train 原文（避免和 few-shot 混在一起）；
- 不加入 facts-v2 的蒸馏规则，那是另一个变量。

### 第 6 步：验证（调 API）

依次跑下面三个命令，每个都先加 `--dry-run` 检查一次：

```bash
.venv/bin/python src/run.py --task task1 --version facts-v5 --strategy zero-shot --data-file data/splits/train_val.jsonl --smoke --concurrency 8
```

```bash
.venv/bin/python src/run.py --task task1 --version facts-v5 --strategy zero-shot --data-file data/splits/train_evolve.jsonl --smoke --concurrency 8
```

```bash
.venv/bin/python src/run.py --task task1 --version facts-v5 --strategy zero-shot --split dev --concurrency 8
```

**train_val 的主比较只用 96 条**（去掉 §0.1 的 11 条已读样本）。`src/paired_bootstrap.py` 现在不能排除样本，
执行前给它加一个 `--exclude-ids <file>` 选项（一行一个 example_id），并把这 11 个 id 写进分析目录的 `train_val_read_ids.txt`。
107 条全量结果照样算，作为附表。

除了和 facts-v3 比，**还要和 facts-v4 比**（train_val 96 条、dev 用 `20261126-082942`）：
facts-v5 相对 facts-v4 的差值，回答「逐条阅读得到的其他主题，在外发规则之外有没有额外作用」。

每个 run 完成后：

1. `python src/evaluate.py <run_dir>` 复算 MAE；
2. 输出 5×5 混淆矩阵，和 baseline 的矩阵并排对比；
3. `python src/paired_bootstrap.py <baseline_run> <new_run> --metric mae`，记录差值、95% 区间、P(新版更好)；
4. train_evolve 上额外统计第 1 步那 76 条错例里有几条被改对、原来判对的 40 条对照组里有几条被改错。

train_val 上同样要跑第 3 项的 bootstrap。train_val 只有 107 条，区间会很宽，所以只用来辅助判断方向，不用来下结论。

**停止规则**（和第 0 节的成功标准第 1 条对齐）：train_val 上 MAE 高于 baseline，或 3↔4 混淆条数的下降没有超过第 0 步测出的 baseline 自身波动 → 不跑 dev，直接写报告说明失败原因，回到第 3 步之前停下等人。
**dev 只跑一次**，不能根据 dev 的结果回头再改 prompt。

### 第 7 步：【人工检查点 2】写报告，交给老师之前过目

`docs/definition/05-task1-def-refine-report.md` 包含：

1. 一张错例阅读表：76 条错例按归因分类的条数，每类举 2 个例子（每例一句话摘要）；
2. 「facts-v3 定义 → facts-v5 定义」的对照（就是 `prompt_diff.txt`），并注明哪一条来自 §0.1 的试点（T0）；
   另附 §0.1 的试点结果，说明 facts-v4 在 train_val 上的提升为什么不算数（11 条泄漏）；
3. 三个 split 的改前改后 MAE、混淆矩阵、bootstrap 区间，每个数字标 run_id；
4. gold 可疑样本的清单和理由（供老师判断是不是标注问题）；
5. 局限：阅读集同时用来找规则和看「改对了几条」，所以 train_evolve 上的提升偏乐观，以 train_val 和 dev 为准；dev 只有 143 条，差异小于约 0.03 基本是噪声（见 `results/SUMMARY.md` 开头的说明，第 21 行）；
主题的覆盖检查只在 116 条阅读样本上做，没有覆盖 train_evolve 全部 gold=3/4 样本；
附上 `translation_check.md`，供人核对英文规则和中文原意是否一致。

报告写完，agent 停下，等人过目后再提交。

---

## 4. 给执行 agent 的规则

- 读的只能是 train_evolve；train_val 和 dev 只能通过 `src/run.py` 跑预测、通过 `src/evaluate.py` 算分，**不能打开看样本内容**。
  §0.1 的试点已经读过 11 条 train_val 样本，这是既成事实；不要再打开试点目录里的配对文本，也不要引用这 11 条作为任何主题的证据。
- 不修改任何已存在的 prompt、run 目录或 split 文件。
- 每一步的产物都写到第 2 节的分析目录里，并在 `run_log.md` 里记一行：时间、步骤、用的模型、输入文件、输出文件、调用次数。
- API 密钥只从 `.env` 读。
- 遇到本文没写到的情况，先停下来问人，不要自己扩大范围（比如顺手去改 2 级或 5 级）。

## 5. 预估成本

| 步骤 | 调用次数 | 说明 |
| --- | --- | --- |
| 第 0 步 | 107 | 已有 1 次 baseline train_val（§0.1），再补 1 次以估计自身波动 |
| 第 2 步 | 116 条 × 2 个模型 = 232 | 每条约 2–3k token 输入 |
| 第 3 步 | 2 | 一次归纳，一次自查 |
| 第 6 步 | 107 + 461 + 143 = 711 | 和以往 zero-shot run 相同量级 |

人工时间：检查点 1 约 1 小时，检查点 2 约 30 分钟。
