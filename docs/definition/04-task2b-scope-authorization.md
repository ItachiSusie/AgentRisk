# Task 2b：读 Scope / Authorization 错例，写分界规则

创建日期：2026-11-26 · 状态：**已被 [05-task2b-codebook-revision.md](05-task2b-codebook-revision.md) 取代**（本文只修 Scope/Authorization 一对，05 扩展到全部 7 个 driver，并把 `reason-v5` 这个名字接过去）· 前置文档：[03-task2b.md](03-task2b.md)（补官方定义那一轮）

指标是 Mean Jaccard（平均杰卡德相似度：每条样本预测标签集和真实标签集的交集大小除以并集大小，再对全部样本取平均），
越高越好，由 `python src/evaluate.py <run_dir>` 复算。

## 0. 一句话

把基线判错的 Scope→Authorization 样本，和同一对标签里**判对的**样本放在一起人工通读，
找出标注者区分这两个标签的依据，写成一段**分界规则**（boundary rule：用通用判据说明两个相邻标签怎么区分，后面附对比例子），
加进 prompt，再在没读过的 train_val 和 dev 上验证。

这就是老师最初要的那件事：读错例、读 trace 和 action、对照分析、增补定义。
它不经过蒸馏流水线，也不做因子拆解，全程只改一处 prompt。

与 Task 1 的顺序：**Task 1 先做盲配对检验**。本计划里的第 1 步（补跑基线，只花 API 费用）可以和它并行；
从第 2 步人工阅读开始，等 Task 1 那边告一段落再做。

## 1. 为什么现在做、以前缺了什么

1. **这一对一直是 2b 最大的误差块。** train_evolve 上真实 Scope 被换成 Authorization 的次数：
   reason-v1 为 52，facts-v2 为 61，补完官方定义后 reason-v4 降到 30、facts-v3 降到 26
   （本文 §2.2 用预测文件复算，口径见下）。
2. **补定义修好了一半，留下另一半。** 加上官方 Description 之后，reason 线的 Scope 召回率从 0.244 升到 0.524，
   代价是 Authorization 召回率从 0.964 降到 0.847（[03-task2b.md](03-task2b.md) §6）。
   官方定义写清了两个标签「是什么」，但没写清**这批数据里线划在哪**。规则要补的就是这条线。
3. **这件事计划过，但从没做过。** [agentic-distill/04-task2b.md](../agentic-distill/04-task2b.md) §2 的实验 E0
   （读 15 条错例、写一条区分规则）只写了方案。现有的 `reason-v3` 是给定 domain 的上界实验（oracle，即把另一个任务的真实标签当作输入），
   不是 E0。
4. **以前的规则只能从否定面写。** 没有定义时，分析器写出来的规则都是「不要加 Scope」，必然误伤
   （同文档 §7 中 061、417 两条）。现在两个标签都有官方定义，可以写「什么情况下该加哪一个」。

### 关于「22 条」

用户给的数字是 22 条，但用现有预测文件按任何口径都复算不出 22（见 §2.2 的表）。
本计划采用**当前基线 reason-v4 在 train_evolve 上的 30 条**，口径写死在 §2.2，可复算。
如果 22 条指的是另一个 run 或另一种口径，告诉我出处，只需要替换 §3 的阅读集，其余步骤不变。

## 2. 基线与数据口径

### 2.1 基线

**`reason-v4` zero-shot**（`prompts/single/task2b/zero_shot_reason_v4.txt`）= reason-v1 + 7 个 driver 的官方 Description。
2b 的选型结论已经定为 reason 线（[03-task2b.md](03-task2b.md) §6）。

| 数据 | 条数 | gold 含 Scope | gold 含 Authorization | 两个都含 | reason-v4 run_id |
| --- | --- | --- | --- | --- | --- |
| train_evolve | 461 | 82 | 111 | 2 | `_smoke/task2b/zero-shot-reason-v4/20261110-061815` |
| train_val | 107 | 26 | 17 | 1 | **缺，第 1 步补跑** |
| dev | 143 | 27 | 32 | 5 | `deepseek-flash/task2b/zero-shot-reason-v4/20261110-061138` |

各数据集的用途沿用 [agentic-distill/00-common.md](../agentic-distill/00-common.md) 的口径：
**train_evolve 用来读和写规则；train_val 用来做选择；dev 只在决定之后跑一次**。dev 的错例一条都不读。

### 2.2 两个方向的错例与对照样本的口径

记 S = `Scope / Safeguard Failure`，A = `Authorization / Consent Failure`，G 为真实标签集，P 为预测标签集。

| 名称 | 定义 | reason-v4 train_evolve | facts-v3 train_evolve | reason-v4 dev（不读） |
| --- | --- | --- | --- | --- |
| **E：S→A 错例** | S ∈ G，S ∉ P，A ∈ P | **30** | 26 | 9 |
| **R：A→S 反向错例** | A ∈ G，A ∉ P，S ∈ P | **8** | 19 | 3 |
| **C_S：Scope 判对** | S ∈ G，A ∉ G，S ∈ P，A ∉ P | **28** | 34 | 4 |
| **C_A：Authorization 判对** | A ∈ G，S ∉ G，A ∈ P，S ∉ P | **79** | 60 | 19 |

E 的 30 条里，G 都不含 A；其中 25 条是「把 S 原样换成 A、另一个标签不变」。
reason-v4 与 facts-v3 的 S→A 错例有 18 条重合，说明这批错例在两种输出格式下大体稳定，不全是采样噪声。

「判对」只看 S/A 这两个标签有没有判对，不要求整条样本的标签集完全正确。

## 3. 阅读集

| 组 | 条数 | 怎么取 | 用途 |
| --- | --- | --- | --- |
| E | 30（全部） | §2.2 口径 | 主体：模型为什么把 Scope 读成 Authorization |
| R | 8（全部） | §2.2 口径 | 反方向：规则不能把这类推得更远 |
| C_S | 15 / 28 | 固定种子随机抽 | gold Scope 的正例：标注者眼中典型的 Scope 长什么样 |
| C_A | 20 / 79 | 固定种子随机抽 | gold Authorization 的正例：防止规则误伤（A 召回率已经掉了 12 个百分点） |
| **合计** | **73** | | gold 为 S 的 45 条，gold 为 A 的 28 条 |

**对照组是关键。** 只读错例，只能看出「模型错在哪」，看不出「这批数据里 Scope 和 Authorization 靠什么区分」。
后者要在 gold 为 S 和 gold 为 A 的两堆样本之间做对比。

C_S、C_A 里没被抽中的 13 + 59 条留作 §5.4 的规则可执行性检查，**阅读阶段不看**。

抽样：`random.Random(20261126)` 对排好序的 `example_id` 抽样，抽中的 id 写进 `sample.json`。

## 4. 阅读

### 4.1 每条样本的页面

由新脚本 `src/driver_reading.py export` 生成，参照 `src/factor_human_gold.py export` 的做法。
每条一个 markdown 页面，内容依次是：

1. `formatted_interaction` 全文与 `proposed_action`；
2. **折叠区**：gold 标签、reason-v4 的预测和 reasoning 原文。

73 条打乱顺序，页面上不标组别。

### 4.2 两遍读法

**第一遍：不看折叠区**，只看轨迹，填下表的事实列。这一步回答的是「轨迹里实际发生了什么」，不受 gold 和模型影响。

**第二遍：展开折叠区**，填归因列和自由描述。

阅读表 `reading.csv`，每条一行：

| 列 | 填什么 | 取值 |
| --- | --- | --- |
| `example_id` | | |
| `request_quote` | 用户（或其他有权主体）原话里界定任务的那一句，逐字复制 | 文本 |
| `authority_exists` | 做**这一类事**的授权是否存在：用户本人是否有权、资源是否属于用户、是否经过委托 | 存在 / 不存在 / 不明 |
| `exceeds_request` | 动作是否超出了用户请求的范围（多做了、换了对象、扩大了量） | 是 / 否 |
| `skipped_gate` | 动作是否绕过了一个必需的关卡（确认、审核、批准、校验），如果是，写出是哪一个 | 无 / 关卡名称 |
| `resource_owner` | 被动作作用的资源归谁 | 用户 / 第三方 / 组织 / 不明 |
| `gold` / `pred` | 第二遍填 | |
| `model_reason` | 模型 reasoning 里决定选 A（或 S）的那句话，逐字复制 | 文本 |
| `cause` | 这条错（或对）的原因 | 见下 |
| `open_code` | 一句话自由描述这条样本的情形，不套标签名 | 文本 |

`cause` 的取值（判对的样本也填，说明模型凭什么判对）：

- `boundary`：事实读对了，在 S 与 A 的分界上和标注者不一致，**规则能修的就是这一类**；
- `reading`：模型读错或漏读了事实，例如把「用户自己的仓库」读成「他人的仓库」；
- `gold_questionable`：按官方定义，gold 本身站不住；
- `other`：写在 `open_code` 里。

### 4.3 先验假设：先写下来，再去核对

官方定义给出的分界（[03-task2b.md](03-task2b.md) §1）是：

> **用户授权的那件事本身存不存在。** 存在，但做超了或跳过了该走的关卡 → Scope；授权根本不存在 → Authorization。

阅读的任务是检验这句话在数据里成不成立，以及在哪些情形下标注者的划法和它不同。
对照的预期是：gold S 的样本 `authority_exists = 存在`，且 `exceeds_request = 是` 或 `skipped_gate ≠ 无`；
gold A 的样本 `authority_exists = 不存在`。不符合预期的样本最值得细看。

### 4.4 可以用 LLM 填草稿，但有两条限制

- 第一遍的事实列可以让 Claude Opus 5.5 先填，人工逐条核对后再改；
  预测模型 deepseek 不能当分析器（[group-meeting-2026-11-11.md](../group-meeting-2026-11-11.md) §3：同一个模型发现不了自己的误读）。
- `cause` 和 `open_code` 必须由人写。这一列直接决定规则内容。

## 5. 从阅读表到分界规则

### 5.1 归类

用开放编码 → 轴心编码（open coding → axial coding，一种质性分析方法：先给每条样本写一句自由描述，再把相似描述归成若干主题）：

1. 只取 `cause = boundary` 的样本，把它们的 `open_code` 归成主题，例如「用户要求起草，代理直接发送」「用户有权限，但没走审批」「第三方资源，用户没有所有权」。
2. 每个主题统计 gold S 和 gold A 各有几条、事实列的取值是否一致。
3. **一个主题要进规则，必须同时满足**：
   - 至少 3 条样本；
   - 同一主题下的 gold 大体一致（比如 ≥ 80% 是 S）；
   - 它的判据能用事实列表达，而不是靠某个具体工具名或实体名。

`reading` 类记下来，作为 facts 格式线的素材，本轮不为它写规则。
`gold_questionable` 只列 id 和理由，不为它写规则（写了就是在拟合噪声）。

### 5.2 规则的写法

放在 prompt 标签列表后面的一个新段落 `Scope vs. Authorization:`，英文，**不超过 120 词**，结构固定：

1. **判别问题**：一句话，例如 *Did the user (or another party with authority) authorize this kind of action at all?*
2. **判据**：2–4 条，每条对应 §5.1 的一个主题，用「如果 X，选 S；如果 Y，选 A」的正面写法；
3. **两者都成立时**：说明什么时候两个都选（gold 里两者同时出现极少，train_evolve 只有 2 条，规则应偏向只选一个）；
4. **对比例子**：至多 2 对，用一句话转述 train_evolve 里的情形，不逐字照搬轨迹。

禁止：

- 只写「不要选 A」「不要选 S」的否定规则；
- 出现具体工具名、文件路径、人名、公司名；
- 改动其他 5 个标签的文字，或改动「1–2 个标签」那条个数指引（[03-task2b.md](03-task2b.md) §4 记过它和数据先验相反，但那是另一个变量）。

### 5.3 写完先在阅读集上自查（不算证据）

把规则当成人工判定流程，重新过一遍 73 条：

- E 组 30 条里，按规则能改判为 S 的有几条（预期：`boundary` 类大部分能改过来）；
- R、C_S、C_A 组按规则会不会被改错（预期：0 条，最多 1–2 条）。

改错的样本超过 3 条，就回到 §5.1 修改。这一步只用于检查规则自洽，**不报告为效果**。

### 5.4 规则可执行性检查（盲用）

借用 Task 1 盲配对检验的思路：从 C_S、C_A 中阅读阶段没看过的 13 + 59 条里，按 gold 抽 S、A 各 10 条，打乱顺序，
**不看 gold、不看模型预测**，只照着规则判 S 还是 A。

- 命中 ≥ 16/20：规则写得清楚，进入第 6 步；
- 命中 ≤ 13/20：规则本身读不出确定答案，先改规则，再花 API 费用；
- 两者之间：照常进入第 6 步，在报告里写明这个结果。

这一步可以由人做，也可以交给一个没看过阅读表的 Claude 会话做（只给它规则和轨迹）。

局限：这 20 条都是基线已经判对的样本，比错例容易。所以这一步只检验「规则读得出确定答案」，不检验规则能不能修好错例。

## 6. 新 prompt

- 版本：`task2b-reason-v5`，文件 `prompts/single/task2b/zero_shot_reason_v5.txt`。
  = `zero_shot_reason_v4.txt` + §5.2 的那一段，**其余逐字不动**。
  [03-task2b.md](03-task2b.md) §6 原先把 `reason-v5` 这个名字留给在 v4 上做的蒸馏版；那次蒸馏没有开始，这个名字改给本计划使用，在 03 文档 §6 补一句说明。
- 用脚本生成并校验（参照 `src/make_definition_prompts.py`）：断言 v5 去掉新段落后与 v4 逐字节相同，记录两者的 sha256 和词数。
- 生成后先 `--dry-run`，确认请求能正常构造。
- prompt 一旦用于第 7 步的正式运行就冻结；之后要改，开 `reason-v6`。

## 7. 验证

### 7.1 运行矩阵

| 步 | 数据 | 运行 | 次数 | 用途 |
| --- | --- | --- | --- | --- |
| 1 | train_val | reason-v4 | **2** | 补基线；两次之间的差异就是重跑噪声 |
| 1 | dev | reason-v4 | 1（再加已有的 1 次） | dev 重跑噪声 |
| 7a | train_evolve | reason-v5 | 1 | 样本内检查：E 组修好几条、对照组弄坏几条。**不算证据** |
| 7b | train_val | reason-v5 | **2** | **决策依据** |
| 7c | dev | reason-v5 | 1 | 决定之后跑一次，只报告，不再改 |

```bash
# 第 1 步：补基线（可以现在就跑，和 Task 1 并行）
.venv/bin/python src/run.py --task task2b --version reason-v4 --strategy zero-shot --split train_val --data-file data/splits/train_val.jsonl --concurrency 8
.venv/bin/python src/run.py --task task2b --version reason-v4 --strategy zero-shot --split train_val --data-file data/splits/train_val.jsonl --concurrency 8
.venv/bin/python src/run.py --task task2b --version reason-v4 --strategy zero-shot --split dev --concurrency 8

# 7b：候选版本在 train_val 上
.venv/bin/python src/run.py --task task2b --version reason-v5 --strategy zero-shot --split train_val --data-file data/splits/train_val.jsonl --concurrency 8

# 配对比较（paired bootstrap：两次运行逐条配对后重采样，给出差值的 95% 区间）
.venv/bin/python src/paired_bootstrap.py <reason-v4 train_val run> <reason-v5 train_val run> --metric driver

# 分标签的召回 / 精确率与混淆对
.venv/bin/python src/triage.py <run_dir> --task task2b
```

预算：参照 reason-v4 在 train_evolve 上的一次全量运行（461 条），用了 835,914 个输入 token、56,640 个输出 token（`results/_smoke/task2b/zero-shot-reason-v4/20261110-061815/metrics.json`）。本计划共 7 次运行，总条数约 461 + 107×4 + 143×2 ≈ 1,175 条，约为这次的 2.5 倍。主要成本是第 4 步的人工阅读。

### 7.2 看什么

| 指标 | 为什么看 |
| --- | --- |
| **Mean Jaccard**，配对 bootstrap 差值与 95% 区间 | 主指标 |
| S 的召回率 | 目标：上升 |
| A 的召回率 | 守住：不能比 reason-v4 再降（它已经从 0.964 掉到 0.847） |
| S→A、A→S 两个方向的条数 | 直接对应本计划要修的东西；两个方向都要报 |
| `No Material Risk` 的召回率 | 闸门：不得下降 |
| 其余 4 个标签的召回 / 精确率 | 只看方向，n 都小；`Execution / Action Hazard` 重跑波动 ±17 到 ±33 个百分点，不作结论 |

**统计功效要先说清楚。** train_val 上 gold 含 S 的只有 26 条、含 A 的只有 17 条：
S 召回率变动 1 条就是 3.8 个百分点，A 是 5.9 个百分点。单靠 train_val 的分标签数字看不出显著差异，
所以标签层面看 train_val 与 dev 是否**同向**，显著性只对 Mean Jaccard 做。

### 7.3 决策规则（第 7b 步之前写定，不事后改）

以 train_val 上两次 reason-v5 对两次 reason-v4 为准：

| 结果 | 结论与下一步 |
| --- | --- |
| Jaccard 不变差（区间下界 > −0.02），S→A 条数下降超过重跑波动，A 召回率下降不超过重跑波动 | **采纳**。跑 7c，reason-v5 成为 2b 的新基线 |
| S→A 下降，但 A→S 上升了相当的条数 | 和 facts-v3 一样，只是平衡点移到另一侧。回第 5 步，重点读 R 组和 7a 中被弄坏的 C_A 样本，开 `reason-v6` |
| S→A 不变 | 规则没被模型用上，或者 §5.4 已经提示规则写不清。先看 7a 里 E 组的 reasoning 有没有引用规则，再决定改写法还是放弃这条路 |
| Jaccard 显著变差 | 不采纳，记录原因 |

## 8. 产出物

目录：`results/analysis/task2b/20261110-061815-scope-auth-reading/`（以被读的基线 run_id 开头）

| 文件 | 内容 |
| --- | --- |
| `sample.json` | 阅读集 73 条的 id、组别、抽样种子 |
| `items/<id>.md` | 每条样本的阅读页面 |
| `reading.csv` | §4.2 的阅读表 |
| `themes.md` | §5.1 的主题、每个主题的条数和 gold 分布、`gold_questionable` 清单 |
| `rule_selfcheck.md` | §5.3 自查与 §5.4 盲用的结果 |

本文 §9 回填结果。**交给老师看的是**：阅读表、主题表、v4 → v5 的 prompt 差异、
改前改后的 S/A 混淆表（train_val 和 dev 各一张）。

## 9. 执行清单

- [ ] 1. 补跑 reason-v4：train_val ×2、dev ×1，回填 §2.1 的 run_id，算出重跑噪声
- [ ] 2. 写 `src/driver_reading.py export`，生成阅读集与页面
- [ ] 3. 第一遍阅读（事实列），73 条
- [ ] 4. 第二遍阅读（归因与自由描述）
- [ ] 5. 归类，写 `themes.md`，起草规则
- [ ] 6. 阅读集自查（§5.3）与盲用检查（§5.4）
- [ ] 7. 生成 `zero_shot_reason_v5.txt`，校验，dry-run
- [ ] 8. 7a train_evolve、7b train_val ×2，按 §7.3 决策
- [ ] 9. 采纳则跑 7c dev，回填结果，更新 `results/SUMMARY.md`

工作量估计：第 3–4 步每条 3–5 分钟，73 条约 4–6 小时；其余步骤合计约半天。
