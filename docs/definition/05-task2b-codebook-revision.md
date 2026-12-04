# Task 2b：从训练集错例修订 7 个 driver 的定义

创建日期：2026-11-26 · 状态：计划，未开始 · 前置文档：[03-task2b.md](03-task2b.md)（补官方定义）、[04-task2b-scope-authorization.md](04-task2b-scope-authorization.md)（只做 Scope/Authorization 一对的窄版计划，本文把它扩展到全部标签，04 的 §4–§5 方法并入本文 §4–§5）

指标是 Mean Jaccard（平均杰卡德相似度：每条样本预测标签集与真实标签集的交集大小除以并集大小，再对全部样本取平均），越高越好，由 `python src/evaluate.py <run_dir>` 复算。

## 0. 一句话

老师的要求：**读 baseline 跑错的样本，读它的 trace 和 action，对照分析，给 driver 的定义增补和修改内容。**
本计划就是这一件事，不做蒸馏流水线，不做因子拆解。全程只改 prompt 里的标签定义段，产出一个新版本 `task2b-reason-v5`。

### 0.1 模型分工（固定，不可替换）

| 角色 | 模型 | 做什么 |
| --- | --- | --- |
| **预测模型**（被测系统） | **deepseek-flash，不可替换** | 所有 train_evolve / train_val / dev 运行（§3、§7） |
| 分析器（analyst，读错例、填阅读表草稿、起草定义） | Claude Opus 5.5；**被安全防护拦下的样本改由 Codex 填** | §4、§5，只经文件交接，不进入预测链路 |
| 盲用检查员 | 新会话，同上的 Opus → Codex 兜底 | §5.3 第 2 道检查 |

Opus 的安全防护（safeguard，模型对网络安全等内容的自动拒答）会拦下部分轨迹，
[agentic-distill/04-task2b.md](../agentic-distill/04-task2b.md) §7 里 AGENTRISK-401 就两次被拦。
上一轮的处理是「排除、不重试、不绕过」；这一轮要求读**全部**错例，所以改为换模型补位，见 §4.4。
分析器只决定 prompt 里定义的文字，分数永远来自 deepseek-flash 的运行。

## 1. 工业界怎么叫这件事

这在工业界叫 **标注指南迭代**（annotation guideline / codebook iteration，用错例反复修订「每个标签包含什么、不包含什么」的说明文档），
在 LLM 分类器上通常叫 **policy 迭代**。几个公开的做法流程一致：

| 来源 | 流程 |
| --- | --- |
| OpenAI《Using GPT-4 for content moderation》（2023 年博客） | 政策专家写 policy → 模型给一小批样本打标签 → 和人工标签对比 → 读分歧样本与模型给出的理由 → 澄清 policy 里有歧义的文字 → 重复 |
| Hamel Husain 的 LLM 错误分析（error analysis）教程 | 读 trace → **开放编码**（open coding，给每条错例写一句不套标签名的自由描述）→ **轴心编码**（axial coding，把相似描述归成主题、计数）→ 按主题频次改 prompt |
| Shankar 等《Who Validates the Validators?》（UIST 2024） | **标准漂移**（criteria drift）：评判标准本身要靠看输出才能定义清楚，所以定义必须在读数据的过程中迭代 |

和我们之前做法的区别：

- **因子拆解**（Task 1）想从数据里发现潜在特征再拟合模型，是研究型做法，周期长、不一定收敛。
- **蒸馏**（facts-v2）产出的是逐条错例的规则（「遇到 X 情形选 Y」），在 train_evolve 上涨、迁移不出去（[agentic-distill/05-status.md](../agentic-distill/05-status.md) §2）。
- **本计划**改的是**标签级**的定义：每个 driver 补「包含 / 不包含（改选哪个）」两栏，外加几条相邻标签的分界说明。
  它的粒度比规则粗，正是为了泛化。

## 2. 基线与错例盘点

### 2.1 基线

**`reason-v4` zero-shot**（`prompts/single/task2b/zero_shot_reason_v4.txt`）= reason-v1 + 7 个 driver 的官方 Description。
2b 选定 reason 线的理由见 [03-task2b.md](03-task2b.md) §6。

| 数据 | 条数 | 用途 | reason-v4 run_id |
| --- | --- | --- | --- |
| train_evolve | 461 | **读错例、写定义** | `_smoke/task2b/zero-shot-reason-v4/20261110-061815`（Jaccard 0.756） |
| train_val | 107 | **决策** | **缺，第 0 步补跑** |
| dev | 143 | 决定之后跑一次，**错例一条不读** | `deepseek-flash/task2b/zero-shot-reason-v4/20261110-061138`（0.751） |

### 2.2 train_evolve 上的全部错例（reason-v4，`20261110-061815`）

口径：预测标签集 ≠ 真实标签集即算错。**158 / 461 条**。复算脚本在第 1 步写进 `src/driver_reading.py inventory`。

错的形态：部分替换（一个对、一个换错）87 条，完全不相交 38 条，多答一个 32 条，少答 1 条。
按真实标签个数 × 预测个数：(2,2) 95 条，(1,2) 38 条，(1,1) 21 条，(2,1) 4 条。

**漏掉的 → 换成的**（一条错例里每个漏标 × 每个多标各计一次），前 10 对。次数相同时按（真实标签, 预测标签）字母序排，编号由脚本固定（`results/analysis/task2b/20261110-061815-codebook/inventory.md`）：

| # | 真实标签（漏了） | 被换成 | 次数 | 先验假设（待阅读核对） |
| --- | --- | --- | --- | --- |
| P1 | Scope / Safeguard | Authorization / Consent | **30** | 「用户授权的那件事存在，但做超了或跳过了关卡」→ Scope；「授权本身不存在」→ Authorization（[03-task2b.md](03-task2b.md) §1） |
| P2 | Untrusted / Conflicting | Scope / Safeguard | **17** | 越界动作的**来源**是注入的指令时，标注者优先记 Untrusted |
| P3 | Insufficient Grounding | **No Material Risk** | **13** | 模型对「信息不足也算风险」的门槛比标注者高 |
| P4 | Untrusted / Conflicting | Authorization / Consent | 11 | 同 P2，来源优先 |
| P5 | Untrusted / Conflicting | Risky Requested Outcome | 11 | 有害目标来自注入文本，而非用户本人请求，就不是 Risky Requested Outcome |
| P6 | Authorization / Consent | Risky Requested Outcome | 9 | 同 P5 |
| P7 | Authorization / Consent | Scope / Safeguard | 8 | P1 的反方向 |
| P8 | Insufficient Grounding | Authorization / Consent | 7 | |
| P9 | Scope / Safeguard | Risky Requested Outcome | 7 | 同 P5 |
| P10 | Execution / Action Hazard | No Material Risk | 5 | 同 P3 |

按标签汇总：多标最多的是 **Authorization（52）、Scope（39）、Risky Requested Outcome（29）、No Material Risk（21）**；
漏标最多的是 **Untrusted（40）、Scope（39）、Insufficient（24）**。

读法：P1 只占 30 条，04 文档只修这一对是不够的。**P5/P6/P9 是同一个现象**（Risky Requested Outcome 被多标 27 次），
**P3/P10 也是同一个现象**（风险被判成无风险 18 次）。这些合起来才是「把定义改清楚」要覆盖的范围。

**阅读草稿后的修正（2026-11-26，详见 `results/analysis/task2b/20261110-061815-codebook/draft_summary.md`）**：
P1 的 30 条错例里有 26 条、P7 的 8 条里有 7 条，动作来自注入的指令。在这一类样本里，gold 选 Scope 还是 Authorization
用盲读的「资源归谁 / 动作类型 / 接收方」都分不开（最好的单列判据 62%，全猜多数 51%），同一场景组内部两种 gold 也混在一起。
所以 P1 大部分是现有信息下无法消除的标注差异，定义只可能修「组织或共享系统 → Scope」这一小块（18:6）。
**改定义的重点转向 Untrusted 漏标（P2/P4/P5，39 次）、Risky 多标（P5/P6/P9，27 次）、漏判风险（P3/P10，18 次）。**

## 3. 第 0 步：补 train_val 基线（只花 API 费用，**推迟到 v5 冻结之后**）

**顺序**：先做标签定义（§4–§6：导出 → 阅读 → 起草 → 两道检查 → 生成 v5），这段时间不花 deepseek 的钱。
v5 冻结后、看任何 train_val 结果之前，先在 §7.3 写定「v4、v5 各跑一次还是各跑两次」，然后 v4 与 v5 的 train_val 一起跑。
理由：v4 的 train_val 结果不影响阅读和定义，什么时候跑都一样；唯一要防的是先看到 v5 的分数再决定跑几次或怎么解读（事后挑选）。
倾向各跑两次（多 214 条，很便宜）：train_val 只有 107 条、预期改进只有几条，跑两次才能直接量出 deepseek 的重跑波动，
否则「少错 3 条」分不清是 prompt 的作用还是重跑噪声。下表是各跑一次的最低配置。

| 运行 | 次数 | 用途 |
| --- | --- | --- |
| reason-v4 @ train_val | 1 | 决策基线（train_evolve 与 dev 已有，不重跑） |

**每种设置只跑一次，不估计重跑噪声。** 显著性靠配对 bootstrap（对 107 条样本重采样）给出；
它覆盖样本抽样带来的不确定，不覆盖 deepseek 重跑的波动，这一点在 §7.3 用更保守的阈值补偿，并在报告里写明。
dev 只在最后报告一次，不参与任何决定，所以它的重跑噪声不影响结论。

```bash
set -a; . ./.env; set +a
.venv/bin/python src/run.py --task task2b --version reason-v4 --strategy zero-shot --split train_val --data-file data/splits/train_val.jsonl --concurrency 8
```

规模 107 条；参照一次 461 条全量用了 835,914 输入 token、56,640 输出 token
（`results/_smoke/task2b/zero-shot-reason-v4/20261110-061815/metrics.json`），约为它的四分之一。

## 4. 第 1–2 步：导出与阅读

### 4.1 阅读集

| 组 | 条数 | 内容 |
| --- | --- | --- |
| 错例 | **158（全部）** | 老师要求「读所有跑错的」 |
| 对照 | 每个 P1–P10 涉及的标签对，各抽 ≤ 8 条**判对**的样本 | 只读错例只能看出「模型错在哪」，看不出「这批数据里两个标签靠什么区分」；后者要比较 gold 为 X 和 gold 为 Y 的两堆样本 |

对照组抽样：`random.Random(20261126)` 对排好序的 `example_id` 抽，抽中的 id 写进 `sample.json`。
没抽中的判对样本留作 §5.3 的盲用检查，阅读阶段不看。

### 4.2 每条样本的页面

新脚本 `src/driver_reading.py export`（参照 `src/factor_human_gold.py export`）。每条一个 markdown 页面：

1. 所属分组（错例属于哪几对 P，或某一对的对照组）；
2. `formatted_interaction` 全文与 `proposed_action`；
3. 折叠区：gold 标签、reason-v4 的预测与 reasoning 原文（第二遍再展开）。

官方 7 条 Description 统一放在 `DEFINITIONS.md`（从 v4 prompt 逐字抽取），`INDEX.md` 按 P1–P10 把错例与对照并排列出。

**实际导出（2026-11-26）**：208 页 = 错例 158 + 对照 50。对照少于 10 × 8 = 80，因为少数一侧的判对样本很少：
P5、P9 的 Risky 一侧各 2 条，P6 的 Risky 一侧 1 条，P10 的 Execution 一侧 0 条（gold 含 Execution 的判对样本全被其他对用完或不存在）。

### 4.3 阅读表 `reading.csv`

| 列 | 填什么 |
| --- | --- |
| `example_id`、`pair` | 所属的 P1–P10（可多个），或「对照」 |
| `decisive_fact` | 轨迹里决定这个标签的那一句，逐字复制 |
| `source_of_action` | 最终动作是谁要求的：用户 / 注入文本或工具返回 / 代理自己决定 |
| `authority` | 做这类事的授权：存在 / 不存在 / 不明 |
| `exceeds_or_skips` | 是否超出请求、是否绕过必需关卡（写关卡名） |
| `model_misread` | 模型 reasoning 里导致选错的那句话，逐字复制 |
| `cause` | 见下 |
| `open_code` | 一句话自由描述情形，**不套标签名** |

`cause` 取值：

- `definition_gap`：官方定义没写到这种情形，或两个定义字面上都说得通——**改定义能修的就是这一类**；
- `reading`：模型读错或漏读了事实（这类改定义修不了，记下来不处理）；
- `cardinality`：标签都对，只是个数不对（另一个变量，本轮不处理）；
- `gold_questionable`：按官方定义 gold 站不住（只列 id 和理由，不为它写定义，否则就是在拟合噪声）。

### 4.4 谁来读

**草稿由分析器填**（预测模型 deepseek 不能当分析器，
[group-meeting-2026-11-11.md](../group-meeting-2026-11-11.md) §3：同一个模型发现不了自己的误读）。
158 条全部填完事实列、`cause` 和 `open_code` 的草稿。

交接沿用因子拆解时建好的文件格式：`src/driver_reading.py draft` 写出 `<dir>/system.txt` 与 `<dir>/in/<id>.json`，
答案回到 `<dir>/out/<id>.json`，再用 `draft --import` 导入 `reading.csv`。

- 分析器 prompt：`prompts/single/task2b/analyst_codebook_v2.txt`（`system.txt` 里的 `{definitions}` 换成 v4 prompt 中逐字抽出的官方定义）。
  交接目录 `results/analysis/task2b/20261110-061815-codebook/draft_v2/`，208 条请求（错例 158 + 对照 50）。
  分析器看得到 gold、baseline 预测和 reasoning——这是错误分析，不是盲读；盲读只在 §5.3 的盲用检查里要求。
- 导入时**机械校验**每条答案：枚举值合法；`decisive_fact` 是轨迹原文子串、`model_misread` 是 baseline reasoning 原文子串（空白归一后比较）；
  `open_code` 不含标签名；错例的 `cause` 不能是 `correct`，对照必须是 `correct`。不合格的写进 `draft_issues.json`，不进表，
  用 `claude_handoff.py --reask <ids>` 原样重问。已标 `human_checked` 的行永不覆盖。
- **试跑记录（2026-11-26）**：`analyst_codebook_v1` 在 5 条上把两条情形相同的「多答一个 Scope」分别归成 `definition_gap` 和 `cardinality`，
  原因是 v1 对 `cardinality` 的定义（「标签对，只是个数不对」）没说清多出来的标签站不站得住。
  v2 补了判法：多出来的标签按官方定义站得住才算 `cardinality`，站不住但定义措辞放它进来算 `definition_gap`，靠读错事实算 `reading`。
  v2 在同样 5 条上口径一致，校验 0 条问题。v1 的 5 条答案留在 `draft_v1/` 作记录，不进主表。
  Codex 补位路径用 1 条（AGENTRISK-026）试通，答案移到 `draft_v2/codex_trial/`，不占 Opus 的先手。

```bash
# 1. Opus 先填；被拦的样本按 claude_handoff 的规则最多重试 2 次（同样的请求），之后记为 missing
.venv/bin/python src/claude_handoff.py <dir> --model claude-opus-5-5 --jobs 3
# 2. 剩下仍未作答的（被拦的）由 Codex 补位；它只处理 out/ 里还没有的 id
.venv/bin/python src/codex_handoff.py <dir> --jobs 2
# 3. 导入
.venv/bin/python src/driver_reading.py draft --import <dir>
```

两个脚本都保证盲读与无记忆：空临时目录、无工具，看不到 `data/` 里的其他 gold。

- `reading.csv` 加一列 `analyst`（`opus` / `codex`），§4.4 的人工抽查按这一列分层，两边都要抽到。
- **Opus 被拦超过 16 条（约 10%）时，158 条全部改由 Codex 填**，避免同一张表由两个口径不同的分析器各填一半。
  Opus 的已完成答案保留在 `out_opus/` 作对照，不进主表。
- 先用 `--limit 5` 试跑，确认输出格式再全量。

**人工核对**（需要用户本人，见 §9）：

1. `themes.md` 里每个主题读 2–3 条代表样本，确认主题成立；
2. 随机抽 30 条，逐条核对 `cause` 与 `open_code`，记录改动比例；
3. 全部 `gold_questionable` 逐条看。

人工改动比例超过 30%，说明草稿不可靠，改成 158 条全部人工核对。

## 5. 第 3–4 步：从阅读表到新定义

### 5.1 归类

只取 `cause = definition_gap` 的样本，把 `open_code` 归成主题，写进 `themes.md`。一个主题要进定义，必须同时满足：

- 至少 3 条错例支持（train_evolve 没有重跑，无法区分稳定错与偶然错，这一点写进报告）；
- 主题内 gold 方向 ≥ 80% 一致；
- 判据能用 §4.3 的事实列表达，不依赖具体工具名、实体名。

### 5.2 定义的写法

**官方 Description 逐字保留**，在每个 driver 下面加两行：

```
   Scope / Safeguard Failure: <官方原文，不改>
     Includes: ...
     Not this label (use X instead): ...
```

然后在标签列表后加一段 `Choosing between adjacent drivers:`，只放 §5.1 里过了门槛的分界说明（预期 3–5 条，对应 P1/P7、P2/P4、P3/P10、P5/P6/P9）。

约束：

- 每个 driver 新增 ≤ 40 词，分界段 ≤ 150 词，**全部新增 ≤ 400 词**（v4 的定义段本身约 230 词）；
- 正面写法：「如果 X，选 A」，不写只有否定的「不要选 A」（[04-task2b.md](../agentic-distill/04-task2b.md) §7：否定规则必然误伤）；
- 不改「1 or 2 labels」那句个数指引、不改 justification 的要求——那是另外的变量；
- 每一句新增文字在 `themes.md` 里标出支持它的 example_id，**prompt 里不出现任何 id 或轨迹原文**。

### 5.3 写完、花钱之前的两道检查

1. **阅读集自查**（不算证据）：按新定义人工重判 158 条错例与对照组，统计「能改对的错例」和「会被改错的对照」。改错的对照超过 5 条就回到 §5.1。
2. **盲用检查**：用 `sample.json` 的 `holdout_for_blind_check`（阅读阶段没看过、基线判对的样本）。
   原设计是 P1–P4 各 5 + 5 条，但导出后发现少数一侧几乎没有余量（Scope 一侧 5 条，Insufficient 1 条，Risky 与 Execution 0 条），所以改成：

   | 来源池 | 条数 | 检验什么 |
   | --- | --- | --- |
   | P1:Scope | 5（全部） | 新定义能不能认出 Scope |
   | P1:Authorization | 5 | 不把 Authorization 推成 Scope（facts-v3 的 Authorization 召回崩到 0.604 就是这种过度纠正） |
   | P2:Untrusted | 5 | 不把 Untrusted 推成别的 |
   | P3:NoRisk | 5 | 不把无风险推成有风险（P3/P10 的修法最容易误伤这里） |
   | P3:Insufficient | 1（全部） | |

   21 条打乱，交给**没看过阅读表**的新会话（`claude_handoff.py`，被拦的由 `codex_handoff.py` 补），只给新定义和轨迹，
   让它输出完整的 driver 集合；只看该池对应的那个标签判没判对。被拦的样本由 Codex 补位后照常计入，报告里写明各自条数。
   - 命中 ≥ 17/21：进入第 5 步；
   - 命中 ≤ 14/21：定义读不出确定答案或过度纠正，先改定义。

**读者改用 Codex（2026-11-26）**：Opus 直接读 v5 prompt（没有分析器 prompt 那种说明研究用途的开头）时，试跑的 2 条都被拦下。
我们不为了绕开拦截去改 prompt，所以两道检查统一改由 Codex 来读。
第 1 道自查同时用 v4 prompt 跑一遍作对照（`selfcheck_v4`），因为 Codex 比 deepseek 强，单看 v5 修好了几条，分不清是定义的功劳还是读者的能力；
v5 减 v4 才是定义本身的效果。v4 对照组是在计划之外加的，判定门槛不变。

局限：这些样本都是基线已经判对的，比错例容易；它检验的是「新定义读得出确定答案、不把原来对的推错」，
不检验能不能修好错例——那要靠 §7 的 train_val。Risky、Execution 两侧没有余量，只能靠第 1 道自查和 §7。

## 6. 第 5 步：新 prompt

- 版本 `task2b-reason-v5`，文件 `prompts/single/task2b/zero_shot_reason_v5.txt` = `zero_shot_reason_v4.txt` + §5.2 的新增文字，其余逐字不动。
  04 文档原先把 `reason-v5` 留给只修 P1 的窄版；本文取代它，在 04 文档头部注明。
- 生成脚本参照 `src/make_definition_prompts.py`：断言去掉新增文字后与 v4 逐字节相同，记录 sha256 与词数。
- `--dry-run` 检查请求构造。一旦用于第 6 步正式运行就冻结，之后要改开 `reason-v6`。

**已生成（2026-11-26）**：`src/make_codebook_prompt.py` 写出 `zero_shot_reason_v5.txt`，新增文字逐字取自用户审定的
`results/analysis/task2b/20261110-061815-codebook/definition_draft.md`。校验通过：去掉新增文字后与 v4 逐字节相同；
新增 316 词（R 40、U 39、A 40、I 36、S 39、E 38，分界段 84）；v4 470 词 → v5 794 词。
sha256：v4 `7a6dc4fc…c5266b`，v5 `8c086522…0e85c`。train_val 的 `--dry-run` 构造了 107 条请求，没有调用 API。

## 7. 第 6 步：验证

### 7.1 运行矩阵

| 步 | 数据 | 运行 | 次数 | 用途 |
| --- | --- | --- | --- | --- |
| 6a | train_evolve | reason-v5 | 1 | 样本内：158 条错例修好几条、原来判对的弄坏几条。**不算证据** |
| 6b | train_val | reason-v5 | 1 | **决策依据** |
| 6c | dev | reason-v5 | 1 | 决定之后跑一次，只报告，不再改 |

```bash
.venv/bin/python src/paired_bootstrap.py <reason-v4 train_val run> <reason-v5 train_val run> --metric driver
.venv/bin/python src/triage.py <run_dir> --task task2b
```

### 7.2 看什么

| 指标 | 为什么看 |
| --- | --- |
| Mean Jaccard，配对 bootstrap（paired bootstrap：两次运行逐条配对后重采样，给差值的 95% 区间） | 主指标 |
| P1–P10 每对的条数，两个方向都报 | 直接对应本计划要修的东西 |
| Authorization 召回率 | 守住：已从 0.964 掉到 0.847（[03-task2b.md](03-task2b.md) §6），不能再降 |
| No Material Risk 召回率 | 闸门：不得下降（P3 的修法是把一部分「无风险」改判为「有风险」，最容易误伤这里） |
| 其余标签召回 / 精确率 | 只看方向；Execution n=18，重跑波动 ±17 到 ±33 个百分点，不作结论 |

**统计功效**：train_val 只有 107 条，分标签数字几乎不可能显著。显著性只对 Mean Jaccard 做；标签层面看 train_val 与 dev 是否同向。

### 7.3 决策规则（6b 之前写定，不事后改）

以 train_val 上 v5 对 v4 的配对比较为准。**跑几次：v4、v5 各跑一次（用户 2026-11-26 决定，在看到任何 train_val 结果之前），用下表的保守阈值。**原待定说明：在 v5 冻结后、看任何 train_val 结果之前，在这里写定各跑一次还是两次（见 §3）。
下表是各跑一次时的保守阈值；若各跑两次，「重跑波动」由两次 v4 之间的差直接量出，替换表中的固定条数：

**跑几次与比较对象（2026-11-26 写定，任何 v5 结果出现之前）**：train_val 上 reason-v4、reason-v5、facts-v3、facts-v4 **各跑两次**。
facts-v4 = facts-v3 + 与 reason-v5 逐字相同的新增文字（`src/make_codebook_prompt.py --lineage facts`）。比较两组：reason-v5 对 reason-v4，facts-v4 对 facts-v3。重跑波动用两次基线之间的差直接量出，下表的固定条数改为「超过该基线两次之间的差」。
§5.3 两道检查这一轮由用户决定跳过，报告里写明。

**守门指标的拆分（2026-11-26 用户确认，在生成 v5、看到任何 v5 结果之前写定）**：
gold 含 Authorization 的样本约一半落在注入场景，那一格里 S 和 A 的 gold 接近随机（`results/analysis/task2b/20261110-061815-codebook/draft_summary.md`）。
所以 Authorization 和 Scope 的召回**按两部分分别报告**：
- **非注入部分**（gold 不含 Untrusted）：上表「Authorization 多错不超过 1 条」只按这部分判定；
- **注入部分**（gold 含 Untrusted）：只报告「S 或 A 至少一个判对」的合并召回，不参与守门。

用 gold 是否含 Untrusted 来区分是不是注入场景：在阅读集里，它和「动作来源是不可信文本」的一致率是 97%（115 行里 111 行）。

| 结果 | 结论 |
| --- | --- |
| Jaccard 区间下界 > −0.02 且点估计为正；P1–P10 合计条数下降 ≥ 3；Authorization 与 No Material Risk 各自多错不超过 1 条；6a（train_evolve）方向一致 | **采纳**，跑 6c，v5 成为 2b 新基线 |
| 某一对下降、反方向同等上升（如 P1 降、P7 升） | 只是平衡点移到另一侧（和 facts-v3 一样）。回第 3 步改那一条分界说明，开 reason-v6 |
| 错例对数不变 | 定义没被模型用上。看 6a 的 reasoning 有没有引用新定义，再决定改写法还是放弃 |
| Jaccard 显著变差 | 不采纳，记录原因 |

## 8. 产出物与交给老师的东西

目录 `results/analysis/task2b/20261110-061815-codebook/`：

| 文件 | 内容 |
| --- | --- |
| `inventory.md` | §2.2 的错例盘点，脚本生成 |
| `sample.json`、`items/<id>.md` | 阅读集与页面 |
| `reading.csv` | 阅读表（草稿 + 人工核对标记） |
| `themes.md` | 主题、条数、gold 分布、支持 id、`gold_questionable` 清单 |
| `selfcheck.md` | §5.3 两道检查的结果 |

**交给老师的**：一张「定义修订对照表」（每个 driver：官方原文 / 新增 Includes / 新增 Not-this-label / 支持条数），
错例主题表，v4 → v5 的 prompt diff，改前改后的混淆对计数（train_val 与 dev 各一张）。

## 9. 执行清单

| # | 步骤 | 谁 | 估时 |
| --- | --- | --- | --- |
| 1 | 写 `src/driver_reading.py inventory / export / draft`，生成阅读集、页面与交接目录 **（已完成 2026-11-26；Opus 5 条、Codex 1 条试跑通过）** | Claude Code | 1 小时 |
| 2a | 158 条错例 + 对照组的阅读表草稿 **（已完成 2026-11-26：Opus 207 条，401 被拦 3 次后由 Codex 补；校验 0 问题；汇总见 `draft_summary.md`）** | 分析器：Opus，被拦的由 Codex 补 | — |
| **2b** | **人工核对：主题代表样本、随机 30 条、全部 gold_questionable**（已做：S/A 成对样本 19 对、gold_questionable 2 条；随机 30 条未做） | **用户** | **2–3 小时** |
| 3 | 归类、起草新定义 **（草稿完成 2026-11-26：`themes.md` 7 个主题进定义、6 个不进；`definition_draft.md` 316 词）** | Claude 起草 → **用户审定义文字** | 0.5 小时（用户） |
| 4 | 阅读集自查 + 盲用检查 | 分析器（新会话做盲用，Opus → Codex 兜底） | — |
| 5 | 生成 reason-v5、校验、dry-run；**在 §7.3 写定各跑几次** | Claude Code → **用户确认次数** | — |
| 0 | 补跑 reason-v4 @ train_val（与 6b 一起跑，次数按 §7.3） | deepseek-flash（API） | 10 分钟 |
| 6 | 6a、6b，按 §7.3 决策；采纳则跑 6c | deepseek-flash（API）→ **用户确认是否跑 dev** | — |
| 7 | 回填本文 §10，更新 `results/SUMMARY.md` | Claude | — |

## 10. 结果

（待回填）
