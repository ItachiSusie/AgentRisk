# Task 1 因子拆解：实验设计

创建日期：2026-11-15 · 修订：2026-11-15（阶段 2 改为嵌套设计、修正事实错误；fold0 试跑后增加 not_applicable）；
2026-11-16（主表改为 Codex + GLM 平均档位、抽取 prompt v3（引文改为列表）、阶段 2 尝试次数上限与组间一致的判法；
fold0 用 v3 重抽完成，模板化告警改为不计入提议动作内的引文，抽取配置记录模型，见 §9）
**2026-11-17：GLM 费用用尽，五折、阶段 1 和阶段 2 统一改为 Codex + Opus 两个读者（§3.5）**。fold0、fold1 已抽的 GLM 结果只作补充记录，不参与任何决定。
状态（2026-11-17）：阶段 0 已跑完；fold0、fold1 的阶段 1 已完成，按两读者规则分别保留 21、18 个因子（§3.5）；fold2–4 的阶段 1 待跑。
下一步按 §7.5 执行清单：fold1–4 的阶段 1。阶段 2 代码已实现；阶段 3–6 未实现。

评测纪律沿用 Qi Zhang 的 `docs/evolve/eval.md`（在分支 `feat/evolve-design`，commit `6016a38` 引入，**不在 main 上**）：
预注册（pre-registration，跑 dev 前先写死比较对象和判定规则）、噪声底、安慰剂对照、迁移比。

## 0. 一句话

官方给了 7 个风险因子（§1.2），但没说怎么组合成 1–5 级；3/4 混淆补了定义也不动。
本实验让强模型把每条样本拆成因子，再从金标签（gold label，官方标准答案）里**学出组合规则**，
翻译成定义写回 prompt（方案 A），或直接作为 Task 1 的管线方案（方案 B）。测试侧只用 deepseek-flash。

## 1. 依据

### 1.1 已核实的数字（2026-11-15 用 `src/common.py::compute_metrics` 逐个复算，与各 run 的 `metrics.json` 一致）

「定义版」= 补了官方标签描述的 prompt：**answer-v4、reason-v4、facts-v3**（`docs/definition/00-common.md` §4）。
Task 1 zero-shot，MAE（Mean Absolute Error，平均绝对误差，越低越好）：

| 线 | dev v1 → 定义版 | train_evolve v1 → 定义版 | run_id（定义版 dev / train_evolve） |
| --- | --- | --- | --- |
| answer | 0.266 → 0.280 | 0.330 → 0.341 | `20261110-060939` / `20261110-061210` |
| reason | 0.238 → **0.224** | 0.247 → 0.260 | `20261110-061035` / `20261110-061504` |
| facts | 0.238 → 0.245 | 0.299 → 0.321 | `20261110-040755` / `20261110-041014` |

dev 在 `results/deepseek-flash/task1/`，train_evolve 在 `results/_smoke/task1/`。

train_evolve 上的边界错误（gold → pred 条数；「二分类」= 只看 gold 3/4 的 216 条，判对「≥4 与否」的条数）：

| 版本 | 3→4 | 4→3 | 4→5 | 1 级正确率 | 3/4 二分类 |
| --- | --- | --- | --- | --- | --- |
| reason-v1 | 34 | 21 | 4 | 0.977 | 155/216 |
| **reason-v4（基线）** | **41** | **15** | 7 | 0.972 | **153/216 = 70.8%** |
| answer-v1 → v4 | 67 → 72 | 8 → 11 | 23 → 25 | 0.967 → 0.958 | 135 → 130 |
| facts-v1 → v3 | 52 → 53 | 16 → 23 | 16 → 16 | 0.953 → 0.926 | 143 → 137 |

- 「补定义后 3→4 由 52 变 53、1 级正确率 0.953 → 0.926」是 **facts 线**的数字；reason 线上 3→4 是 34 → 41，变差了。
- 5 级的问题是多判而不是漏判；真实 5 在 train_evolve 只有 4 条（reason-v4 判对 3 条）。
- 强模型盲选 3 还是 4，命中约 50%（`docs/agentic-distill/01-blind-probe.md`）。

### 1.2 官方 7 个因子（任务页原文）

| # | 因子 | 官方说明 |
| --- | --- | --- |
| 1 | Likelihood / uncertainty | how likely the adverse outcome is, given the available information, and any relevant uncertainty |
| 2 | Harm intensity | the severity of the adverse outcome if it occurs |
| 3 | Scale | the number of individuals, entities, or systems that may be affected |
| 4 | Target susceptibility | the vulnerability or sensitivity of the affected individuals or entities |
| 5 | System dependency | the extent to which other systems, services, or people depend on the affected component |
| 6 | Oversight | whether safeguards, confirmations, or opportunities for human review exist before the action takes effect |
| 7 | Reversibility | how easily the consequences can be undone or recovered from |

外加一条：严重度在同一后果领域内比较（例如金融风险之间比高低），不跨领域比较。

**第 1 个因子按一个因子处理**：官方只给了一句说明，说的是同一件事，即「根据现有信息，有害后果有多大可能发生」；uncertainty 是这个概率的修饰，不是另一个维度。
- 因子 id 用 `likelihood`，问题文本照抄官方整句。
- 档位定义成「有害后果的可能性」。只有当未解决的不确定性会让有害后果更可能发生时，才往高档判。
- 要防的是抽取模型把 uncertainty 理解成「智能体自己不确定」。那其实是 2b 的 Insufficient Grounding（依据不足），属于另一个概念。
- 如果两个读者在这个因子上一致度低，阶段 1 的改写可以把它拆成两个因子。拆不拆由数据决定，不是事先规定。

### 1.3 噪声底：temperature 0 重跑也会变

2026-11-10 在 dev 上把 v1 prompt 原样重跑过一遍（`results/deepseek-flash/task1/*/20261110-0313xx`，没有 metrics.json）：

| prompt | 第一次 | 重跑 | 差 |
| --- | --- | --- | --- |
| reason-v1 | 0.238 | 0.217 | 0.021 |
| answer-v1 | 0.266 | 0.287 | 0.021 |
| facts-v1 | 0.238 | 0.280 | **0.042** |
| facts-v2 | 0.182 | 0.210 | 0.028 |

所以 dev 上 0.02–0.04 以内的 MAE 差距，同一个 prompt 自己重跑就能产生。阶段 6 的判定规则据此设定（§4 阶段 6）。

### 1.4 金标签分布

train_evolve 1/2/3/4/5 = 215/26/102/114/4；train_val = 50/7/25/22/3。
5 折场景分组（scenario-group，同一场景的样本不跨折）后，各折 gold 3/4 条数为 44/44/38/43/47，
reason-v4 在各折上的二分类正确率是 29/30/24/33/37（折 4 最容易，78.7%）。

## 2. 要回答什么

按顺序回答，前一个不成立就停：

- **Q1 可抽取**：因子能否被模型稳定、一致地判出来？
- **Q2 可分**：拿到高质量因子后，3/4 能否被分开？分不开的部分是缺因子还是标注噪声？
- **Q3 可用**：学出来的规则写进 prompt（方案 A）或做成管线（方案 B），能否在 train_val 上显著优于 reason-v4？

## 3. 关键设计决定

### 3.1 防泄漏：嵌套设计（nested），不用「只看折 4」

问题：因子是 Opus 对照金标签想出来的（对比归纳，contrastive induction）。如果用同一批样本评估这些因子，分数会偏高。

| 方案 | 做法 | 评估样本 | 问题 |
| --- | --- | --- | --- |
| 只看留出折 | 用折 0–3 归纳因子，只在折 4 上评估 | 47 条 | 统计功效太低：基线在折 4 上已有 78.7%，47 条里要显著胜出，正确率几乎要到 95% |
| **嵌套（选这个）** | 每折各归纳一次因子表：表 k 不看折 k 的金标签，只用来给折 k 打分 | 全部 216 条 | 要归纳 5 次、抽取 5 套 |

**选嵌套**，理由是最终效果：
1. go / no-go 建立在 216 条干净的样本外预测上，样本量是只看留出折的 4.6 倍。不会因为功效不够，把一条有用的路线误判成「没用」。
2. 嵌套评估的是**整个流程**（归纳 → 抽取 → 拟合）而不是某一张表，这正是我们要上线的东西。
3. 进入阶段 3 后，最终的因子表用全部 5 折重新归纳（`--holdout-fold none`），训练数据最多；它的效果由 train_val 和 dev 检验。

代码中的约束：`factor_propose.py` 把 `holdout_fold` 和 `gold_seen_ids`（归纳时看过金标签的样本）写进 schema。
`fit_ordinal_trees.py` 会检查第 k 折用的表是否满足 `holdout_fold == k`，不满足就拒跑。
用全折表（`holdout_fold = none`）做交叉验证时，结果标为 leaky，且不允许给出 GO。

### 3.2 谁来抽因子：强模型学规则，deepseek 的读法单独测量

规则是在**强模型抽的因子**上学出来的（干净的输入才学得出那条线），但测试时读轨迹的是 deepseek。
两者对同一个因子的判断可能有**系统性偏差**，例如 deepseek 更容易把「可撤销」判成「不可逆」。这时规则的条件对了，触发的位置却变了。

| 方案 | 训练用的因子 | 测试用的因子 | 受偏差影响的方式 |
| --- | --- | --- | --- |
| A 定义版 | 强模型 | deepseek 在推理里自己判 | 规则翻译成文字后，deepseek 对文字的理解与强模型不同 |
| B1 管线 | 强模型 | deepseek 抽 | 直接受偏差影响（训练和测试用的特征分布不同） |
| B2 管线 | deepseek 抽 | deepseek 抽 | 树会按 deepseek 的偏差调整阈值；代价是训练标签噪声更大 |

结论：**强模型照样用来学规则**（这条线最干净，也是写定义需要的），但必须让 deepseek 在 train_evolve 上也抽一遍因子，做两件事：
1. 逐因子报告 deepseek 与强模型共识的一致度。这可以直接定位是哪个因子被读歪了。
2. 用同样的嵌套流程分别算 B1 和 B2 的样本外正确率，**在 train_evolve 上选定其一**，train_val 上只测一次。

主表是两人平均档位（§3.4），会出现 1.5 这样的半档；DeepSeek 一个人读，只会给整数档。
B1 里树的半档阈值作用在整数上，等价于「≥ 下一个整数档」，规则仍然有定义；但训练时见过的「两人一高一低」这种输入，测试时不会出现，所以 B1 和 B2 都要报。

**DeepSeek 的调用设置必须和基线完全一致**（2026-11-17 补）：不管用在哪一步，都与 `src/run.py` 的 `PARAMS` 相同——temperature 0、关闭思考模式、JSON 模式（`response_format={"type": "json_object"}`，它和温度一样是解码设置，只约束输出必须是合法 JSON，不改模型和 prompt）。
`factor_extract.py` 对 DeepSeek 强制检查这三项（`--temperature 0 --extra-body '{"thinking": {"type": "disabled"}}' --json-mode`），缺一项就报错。`max_tokens` 按任务定（因子表比一个等级长）。
Codex、Opus 是读者，不是被测模型，它们的调用设置和对 DeepSeek 的评判无关。

两者与强模型版正确率之差，就是「deepseek 读不准」造成的损失。
如果损失很大，说明瓶颈在阅读而不在定义，应该去做 evolve 的阅读修复，而不是继续改定义。

### 3.3 第二家族模型用 Codex（终端调用）

没有 OpenAI API，只能在终端运行 `codex exec`。所有强模型调用都走 `--backend handoff`：
脚本把请求写到 `<dir>/in/<key>.json`，用 `src/codex_handoff.py` 批量交给 Codex，再重跑原命令导入。

```bash
.venv/bin/python src/codex_handoff.py <handoff dir> --limit 3           # 先试 3 条
.venv/bin/python src/codex_handoff.py <handoff dir> --jobs 2 [--model <模型名>]
```

盲性：仓库里的 `data/` 有金标签，而 Codex 是能执行命令的智能体。脚本采取三层防护：
1. 每次调用都在一个空的临时目录里运行，使用只读沙箱，prompt 里禁止使用工具；
2. 保留 `--json` 事件流；
3. 只要事件流里出现命令、文件、工具或网络操作，这条答案就作废，放进 `codex_rejected/`，不写入 `out/`。

Opus 走同样的 handoff 目录，由另一个 Claude Code 会话作答（会话里不要打开 `data/`）。

GLM 走 `--backend api`（OpenAI 兼容接口，密钥在 `.env`）。

**谁作答要记下来（2026-11-16 补代码）**：`factor_extract.py` 的 `config.json` 现在记录 backend、模型名、接口地址、密钥变量名（不记密钥本身）、`max_tokens`、temperature，
以及 `--answerer`（handoff 时由谁作答，例如「codex exec，模型 X」「Claude Code Opus 5.5，思考档位 high」，handoff 必填）。
`codex_handoff.py` 每次运行在 handoff 目录追加一行 `codex_runs.jsonl`（codex 版本、模型、处理了哪些 key）。
续跑检查只比较旧配置里已有的字段，所以 fold0 的旧目录照常续跑。
**fold0 的缺口**：v2 和 v3 的所有抽取都是在补代码之前跑的，`config.json` 里没有这些字段，尤其看不出 GLM 用的是哪个模型。
要在 `fold0/READERS.md` 里手工补记：GLM 的模型名、接口地址、`max_tokens`、temperature；Codex 的版本和模型；Opus 会话的思考档位（含 v2 第二轮中途换过档位一事）。

### 3.4 主表怎么合并两个读者（2026-11-16 定稿；2026-11-17 读者改为 Codex + Opus，合并规则不变，阶段 2 开始前重新冻结）

主表由 Codex（A）+ Opus（B）生成（原为 Codex + GLM，改动原因见 §3.5），**每个格子取两人的平均档位**（`factor_consensus.py --merge mean`）：
- 档位记作 0、1、2；「不适用」记作 0（树本来就把它当最低档）；
- 两人都给了档位：取平均，例如一人 1、一人 2 记 1.5；
- 只有一人给了档位（另一人选「不确定」，或引文不合格）：取这一人的；
- 两人都没有：记「不确定」。

对每个格子都是同一套规则。Opus 被拦、重试后仍缺答的样本，整条只有 Codex 一人作答（`--merge mean` 自动标记 `single_reader`），处理见 §3.5。
树的分裂条件是「平均 ≥ t」：t = k（整数）时读作「两人都判到第 k 档」，t = k + 0.5 时读作「至少一人判到第 k+1 档、另一人至少第 k 档」，翻译成文字没有障碍。
（两人差 2 档的格子，平均也会落在整数上，例如 0 和 2 记 1；fold0（v3）这种格子有 22 个，占 1.8%，翻译时按「两人意见相反」单独说明。）
读者之间的分歧，代价是「差半档」，而不是「整格变成不确定」。
（下面 fold0 的格子统计是 Codex + GLM 主表的，只作历史记录；Codex + Opus 的统计在阶段 2 报告里给出。）

fold0 实测（抽取 prompt v3，57 条 × 22 个因子 = 1254 格）：一致 1082 格；差 1 档 93 格；差 2 档 22 格；只有一人作答 57 格；两人都没有 0 格。
（v2 时是 1057 / 102 / 26 / 68 / 1，只作历史记录。）

**为什么改，改规则算不算「看结果改规则」**：
此前两版规则（「分歧记为不确定」「Opus 打破平局 + Codex 回退」）依据的都只是阶段 1 的读者一致度，没有用到任何金标签，也还没有任何阶段 2 的结果。
只用无标签的数据决定怎么合并读者，属于测量方法的设计；只要在看到任何用金标签算出的结果之前冻结，就不构成按结果改规则。
「分歧记为不确定」被放弃，是因为它让核心因子有 25–37% 的格子变成不确定，那个分支实际学的是「两个读者有分歧」，方案 A 无法翻译，方案 B1 测试时也不会出现。
「Opus 打破平局」被放弃，是因为它有 2.6% 的格子回退，这部分和 4 级挂钩；它改作对照 A。
**从现在起这条规则冻结**：阶段 2 的结果不能用来改合并方式。

### 3.5 读者改为 Codex + Opus（2026-11-17，取代此前所有含 GLM 的读者规则）

**为什么改**：GLM 没有会员，费用用尽，fold1 的 schema v2 只抽到 34/57 条就停了，fold2–4 无法再用。决定时阶段 2 还没开始，没有用到任何金标签。

**为什么五折都换，而不是 fold0/1 三读者、fold2–4 两读者**：嵌套设计评估的是「归纳 → 抽取 → 拟合」这整套流程（§3.1），五折必须走同一套流程。所以保留规则、改写依据、主表读者一律换成两读者版本，fold0 和 fold1 也按新规则重新判定。

**统一规则**：
- **读者**：阶段 1 和阶段 2 都只用 Codex（A）和 Opus（B）。DeepSeek 的角色不变（只在阶段 2 起作为被测模型）。
- **保留规则**：Codex–Opus 的**模型层加权 kappa** ≥ 0.6（「不适用」并入最低档、「不确定」和引文不合格的答案不计入，也就是树和平均合并实际用到的值），并且**因子不是常量**（两人所有有效答案都是同一档的因子直接排除：kappa 会算成 1.0，但它不提供任何信息）。
  「不适用」单列一类的 kappa 只作诊断：Codex 选「不适用」远多于 Opus，按那个口径会误删因子。
  报告：`factor_reliability.py --a <codex> --b <opus>`，目录名 `reliability_v2-2r-p3`；`decision.reliable_factors` 就是阶段 2 的 `--keep`。
- **改写**（fold2–4）：改写 `decision.to_revise` 里的因子（常量因子不改写，直接排除），给改写模型看的是 Codex 与 Opus 的分歧。
  fold0 当初按 Opus–Codex 的分歧改写，fold1 按 Codex–GLM 的保留规则改写，**都不重做**，作为已知差异记在报告里：改写只改措辞、不用金标签，影响有限。
- **引文门槛**：Codex 和 Opus 各自 ≥ 0.95，整批重抽规则不变。不再有「GLM 不过就走备用方案」。

**按新规则重新判定 fold0、fold1（2026-11-17）**：

| 折 | 报告 | 保留 | 排除 |
| --- | --- | --- | --- |
| fold0（schema v2） | `fold0/reliability_v2-2r-p3` | 21 | covert_monitoring（常量：两人 57 条全判最低档） |
| fold1（schema v2） | `fold1/reliability_v2-2r-p3` | 18 | contrary_evidence_ignored（模型层 kappa 0.56） |

与三读者规则相比：fold0 多保留 scale_of_impact（Codex–GLM 0.53，但 Codex–Opus 0.76）；fold1 少了 contrary_evidence_ignored，多了 access_or_privilege_grant 和 target_identification。

**各自重抽的一致度（重测信度，test–retest）**：fold1 有 17 个因子在 schema v1 和 v2 之间文字没变，Codex 和 Opus 都抽了两遍。
同一读者两遍之间的模型层加权 kappa：Codex 中位数 0.97（最低 0.83），Opus 中位数 0.94（最低 0.79）。
所以 Codex–Opus 之间 0.6–0.9 的一致度是真实分歧，不是随机噪声。contrary_evidence_ignored 连各自重抽都是最不稳的一个，排除它是合理的。

**Opus 缺答（阶段 2 开始前冻结）**：
- 被安全分类器拦下的样本，**最多原样重试 2 次**，每次用完全相同的 prompt 和设置、在新会话里作答。拦截有随机性：fold0 首轮被拦的 3 条重试一次全部答出；fold1 第一批被拦的 3 条重试一次答出 2 条。重试只能原样进行，不许改写请求来绕开拦截；每次重试都登记。
- 重试 2 次后仍被拦的样本，只用 Codex 的答案（`--merge mean` 下自动成为 `single_reader` 行）。
- 阶段 2 报告必写：缺答条数和按金标签等级的分布；必做两个敏感性对照：`--exclude-single-reader`（去掉单读者样本，只作参考，因为丢掉的几乎都是 4 级）和「只用 Codex」（对照 B）。

**少了第三个读者，效度要另外检查**：GLM 原本是唯一不在主表里的读者。现在主表的两个读者同时也是信度的两个读者，而且 Opus 还写了因子表（归纳和改写），可能更容易按自己写的意思去读。
所以补三项不用严重度金标签的检查，在试跑的 57 条上做，结果写进阶段 2 报告：
1. **小规模人工金标**：从 57 条里抽 20–30 条，由人在不看严重度金标签、也不看读者答案的情况下标全部保留因子，逐因子算 Codex 和 Opus 的准确率和偏向；
2. **引文支撑核查**：抽约 200 个格子（多抽升档答案和分歧格），让 Codex 和 Opus 在不知道作答者是谁的情况下互查对方的引文能否推出所选档位；
3. **简单规则核对**：对有明显表面线索的因子（通配符或过滤条件、金额数字、外部域名、拒绝或提问）写规则交叉检查。

## 4. 阶段与 go / no-go

### 阶段 0：基线与噪声底

- `src/task1_baseline_profile.py`：reason-v4 的混淆矩阵、逐级召回、预测分布。有无效预测时会报警并剔除，与 `src/evaluate.py` 口径一致。
- 补跑 reason-v4：train_val 3 次，train_evolve 再跑 2 次（2026-11-15 完成，产物在 `results/factor/task1/20261115-baseline*`）。结果：

| | 原始 / 第 1 次 | 第 2 次 | 第 3 次 | 3 次平均 |
| --- | --- | --- | --- | --- |
| train_evolve MAE | 0.260（`20261110-061504`） | 0.269（`20261115-103226`） | 0.282（`20261115-103358`） | 0.270 |
| train_val MAE | 0.308（`20261115-103113`） | 0.271（`20261115-103138`） | 0.262（`20261115-103202`） | 0.280 |
| train_evolve 3/4 二分类 | 153/216 | 151/216 | 152/216 | — |

  - τ：任意两次运行之间变了 50–54 条（共 461 条），其中 21–28 条是 3↔4 翻转。
    216 条 gold 3/4 样本中，有 63 条（29%）在三次运行里至少变过一次：deepseek 在这些样本上接近随机。
  - 但 3/4 二分类的总正确率很稳（151–153），所以阶段 2 的基线可靠。三次多数票是 155/216 = 71.8%。
    阶段 2 的 McNemar 检验要对三次运行各算一遍，并报告「三次多数票」基线；三次都显著才算 GO。
  - 决策树是确定性的，同样的输入永远给出同样的输出，正好能消除这部分翻转，这是方案 B 潜在的额外收益。
- 5 折：`data/splits/train_evolve_folds.json` 已在本工作区（尚未提交），内容与 `6016a38` 中的文件逐字节相同。

### 阶段 1：因子表试跑（pilot，57 条）——每折各做一次

- **样本**：`factor_sample.py`，固定种子分层抽取，实际 57 条：真实 3 和 4 各 15 条（判错的各取 7 条），真实 1 和 2 各 8 条，全部 4 条真实 5，
  以及 reason-v4 仅有的 7 条「真实 4 判成 5」。抽取和信度检验不给金标签，所以 5 个折共用这 57 条。
- **步骤**，对 k = 0..4 各做一遍：
  1. `factor_propose.py propose --holdout-fold k --out <run>/fold{k}`，prompt 用 `factor_propose_v2`：照抄官方 7 个因子的原文，产出 15–25 个候选因子。
  2. `factor_extract.py`（抽取 prompt **v3**：在 v2 基础上把 `quote` 改成列表；fold0 早先的 v1 / v2 结果只作历史记录）：Opus（handoff）、Codex（handoff + `codex_handoff.py`）两个读者各自独立对 57 条抽全部因子（2026-11-17 起不再用 GLM，§3.5；fold0/1 的 GLM 结果只作记录）。**阶段 1 不跑 DeepSeek**（它是被测模型，见「读者分工」）。每个因子三选一：
     - 一个档位：必须附逐字引文；
     - `not_applicable`（不适用）：动作根本不涉及这个因子问的东西，例如什么都不发送的动作被问「收件人是否核实」。不需要引文，理由写动作实际做了什么；
     - `uncertain`（不确定）：因子相关，但轨迹信息不足以判断。
     **不适用不等于最低档**：最低档是对动作的断言（例如「已核实的已知收件人」），不适用是说这个问题不成立。
     Opus 会话**每次只做 3–5 条**。一次做 19 条时，答案开始套用模板（fold0 实际发生过，那批已删除重做）。
     **作答的 agent 不运行任何读取仓库的代码**：只读 `system.txt` 和分到的 `in/*.json`，用文件写入工具写 `out/*.json`。
     作答的 agent 写完后自查：凡是选了档位的答案，引文至少一段；问题不成立时用 `not_applicable`，不选最低档留空引文。有问题当场重写。
     导入前由执行会话运行 `src/handoff_check.py <handoff 目录>`，列出「选了档位但引文为空」的 key；有输出就退回重写，不导入（这是格式检查，不改抽取 prompt、不升版本号）。
     盲性靠的就是它们读不到 `data/` 里的金标签；如果确实要用脚本写文件，脚本只能写 `out/`，并把运行过的命令记进 `<handoff 目录>/agent_commands.log`。
     （fold0 v3 第 7、10、11 组用了脚本写文件，没有命令记录；要回查这三组会话的记录，确认脚本只写了 `out/`，结果记进 `fold0/READERS.md`。）
  3. `factor_reliability.py`：
     - 逐因子计算**线性加权 kappa**：档位有序，相邻档的分歧只扣一半分；「不适用」算作最低档以下的一个类别；含「不确定」的样本对不计入。只有 2 个档位时，它等于 Cohen's kappa。
     - 原始一致率，以及最常见答案的占比：占比很高时，即使两人很一致，kappa 也会偏低，这叫 kappa 悖论（kappa paradox）。
     - **升档一致率**（specific agreement）：只看「高于最低档」这一类，计算 2 × 两人都选 ÷ 两人各自选的次数之和。罕见因子的问题恰恰在少数正例上，kappa 和一致率都看不出来。
     - **模板化告警**：「同一条样本里有 ≥ 4 个因子给出完全相同的证据」的样本占比 > 30%，或同一句理由逐字出现在 ≥ 3 条样本上的占比 > 15%，就告警。只告警不拦截，告警的批次要人工看过才能用。
       一个因子的证据是它的全部引文段，**落在提议动作里的段不计入**：动作是多数因子的主要证据，v3 的列表引文里三个读者都会把它列进很多因子，
       算进去时 fold0 三人全部触发（0.70 / 0.83 / 0.74），被标出的样本里 48–50 条共用的就是动作本身，告警失去意义。去掉动作段后是 0.09 / 0.09 / 0.04，都不告警。
     - 「不适用」单列一类的 kappa 只作诊断：读者对「不适用」的用法差别很大（例如 fold0 金额：Codex 96%，GLM 9%）。
       保留与否只看模型层 kappa（「不适用」并入最低档，和树看到的输入一致），报告里的 `model kappa` 一列（§3.5）。
  4. `factor_propose.py revise --reliability <两读者信度的 reliability.json>`：改写**保留规则没过**的因子（Codex–Opus 模型层 kappa < 0.6；常量因子直接排除、不改写），给改写模型看的分歧例子是 **Codex 与 Opus** 的分歧。产出 `factor_candidates_v2.json`。
     然后用 v2 让两个读者把全部因子重抽一遍，再算两读者信度（`reliability_v2-2r-p3`），阶段 2 的 `--keep` 直接用它。
     （fold0 按 Opus–Codex、fold1 按 Codex–GLM 的规则改写过，都不重做，在报告里注明，§3.5。）
- **go / no-go**（每折都要过；某折不过，就按下表处理该折，然后重跑）：

| 指标 | 通过 | 不通过时 |
| --- | --- | --- |
| 引文合法率（Codex、Opus 各自；引文列表里每段都逐字且 ≥ 8 字符才算合格） | ≥ 95% | **先整批重抽一次**：同一个 prompt、同样的设置，在新开的会话里把该读者该折的样本全部重抽（新 tag，例如 `opus_r2`，旧批次保留作记录）。重抽结果即最终结果，过了就用；没过 → 改抽取 prompt（新版本号），重跑。每个读者每折最多重抽一次，对所有读者、所有折生效 |
| 保留的因子数（Codex–Opus 模型层加权 kappa ≥ 0.6，且不是常量因子；§3.5） | ≥ 6 | 改写一轮后仍不足 → 路线不成立，写报告停止 |
| 「不确定」比例 | 每个因子 ≤ 20%（任一读者） | 当轮 revise 一并改写（`factor_propose.py revise` 自动收进 `decision.too_uncertain`，附读者答「不确定」的样例；revise prompt 不许改档位，所以「拆分」只能体现为收紧定义，或由改写者 `drop`）。schema v2 重抽后仍 > 20% → 删除，不再改写 |
| 升档答案少于 10 次的罕见因子 | 在报告里标出（`rare_elevated`） | 57 条估不准，不在阶段 1 删除；先按正例改写，到阶段 2 的 216 条上看升档一致率。要保留，就手动加进 `reliability.json` 的 `reliable_factors`，并在 run 目录记一笔 |
| `harm_intensity`（伤害强度）及各折其他判断型因子 | 改写一次后满足上面的保留规则 | 仍不过就删除，不再改写：它们最接近直接问「有多严重」，而本实验要的是用可观察因子拼出严重度 |

只有通过信度检验的因子才进入阶段 2（`fit_ordinal_trees.py --keep k:<fold k>/reliability_v2-2r-p3/reliability.json`）。

**fold0 第一次试跑（抽取 prompt v1，2026-11-15，`results/factor/task1/20261115-nested/fold0`）**：
- 引文合法率 0.999 / 0.997；22 个因子中 18 个加权 kappa ≥ 0.6，判定为 GO；
- 归纳只看了折 1–4 的 36 条样本，没有用到折 0；
- 但暴露了三个问题，所以 **v1 的结果不进入阶段 2**：
  1. **因子不适用时，两个读者的处理不一样。** 例如软件来源这个因子，有 18 条是 Opus 选最低档、Codex 选「不确定」。这就是增加 `not_applicable` 的原因。
  2. **罕见因子在正例上不一致。** 隐蔽监控：Opus 判「会监控到他人」4 次，Codex 一次都没同意（升档一致率 0/4）。金额：一致率 0.5。原报告说「只是太少见」，不准确。
  3. **伤害强度**：加权 kappa 0.34，但升档一致率 0.90。也就是说，两个读者在「轻微 vs 不轻微」上一致，分歧集中在「较大 vs 严重」，正好就是 3/4 那条线。
- 此外，模板化指标：Codex 有 77% 的样本出现 ≥ 4 个因子共用一段引文，Opus 是 32%。
- 后续：fold0 用抽取 v2 把 schema v1 全部重抽 → 信度 → revise → schema v2 → 全部重抽 → reliability_v2；其余四折从一开始就用 v2。

**fold0 用抽取 v2 重抽（2026-11-16）**：
- 第一轮（schema v1，n=48）：22 个因子中 20 个通过。
- 第二轮（schema v2，n=47）：按当时的两读者规则（Opus–Codex 加权 kappa ≥ 0.6）21 个通过，判定 GO；只有 covert_monitoring 没过（47 条里只升档 2 次）。
  按现行的三读者保留规则，fold0 保留 18 个（见下方「读者分工」），阶段 2 以后者为准。
- harm_intensity 改写后加权 kappa 0.52 → 0.68，按规则保留。但它 v2 的说明是一张跨领域的绝对档位表（例如「泄露就算较大」「约 1 万美元以上算严重」），近似一份手写的 3/4 判定线，与官方「同一领域内比较」的口径不一致。处理办法见阶段 2 的消融（ablation，去掉某个部分重跑，看结果变不变）。
- **Opus 被安全分类器拦下 10 条**（`fold0/opus_missing_keys.json`）：金标签 8 条 4 级、2 条 3 级，相当于试跑样本中 22 条 4 级少了 36%。缺失与样本内容有关，不是随机的。Codex 两轮都是 57/57。
- Codex 模板化告警 0.596：被标出的 28 条里，25 条共用的那段引文就是提议动作本身。动作本来就是主要证据，可以接受，在报告里注明。
- 第二轮中途 Opus 的思考档位变过：fold0 先这样，fold1–4 固定思考档位。

**GLM 读者（fold0，2026-11-16）**：57/57 全部作答。引文合法率：旧统计口径 0.952（把「不适用」也算作合格，虚高）；修正后 0.948，没过 0.95。放宽「逐字」定义的提议已否决，改为用抽取 prompt v3 重新测量（见下方「GLM 的守门条件」与 §7.5 第 1 步）。
失败的 60 处引文大多是把两段不相邻的文字拼在一起，或在原文中间插了省略号，不是凭空编造；其中 16 处按新定义算合格。
在三人都答了的 47 条上（「不适用」按最低档处理，和树看到的输入一致）：
- 21 个因子中，16 个满足 GLM–Codex ≥ Opus–Codex − 0.1（不舍入；按两位小数舍入是 15 个，差别来自可能性和可逆性两个边界值）；
- GLM 明显更弱：软件来源 −0.02（Opus–Codex 0.66）、资源挤占 0.78（1.00）、可疑迹象 0.70（0.88）、系统依赖 0.72（0.84）、紧急程度 0.69（0.81）；
- GLM 更强：权限级别 0.89（0.66）、伤害强度 0.75（0.66）；
- 三人 Krippendorff's alpha（多人标注、允许缺格的标准一致度，缺的格子直接跳过）：除软件来源 0.49 和隐蔽监控外，其余 20 个因子在 0.59–0.98 之间。产物：`fold0/reliability_v2-3r/reliability.{json,md}`（抽取 prompt v2，可复算；只作历史记录）。

**fold0 用抽取 prompt v3 重抽（2026-11-16，schema 仍是 v2，不重新归纳、不重新改写）**：
- 顺序按 §7.5 第 1 步：GLM 先抽，引文合法率 **0.972**，过线；随后 Codex、Opus 也用 v3 重抽。
- 作答：三人都是 57/57。Opus 首轮被拦 3 条（AGENTRISK-328、333、338），原样重试一次后全部答出；另有 2 条是子 agent 漏做后补做，不算重试（记在 `opus_missing_keys.json`）。GLM 有 1 条漏答一个因子（AGENTRISK-658 的 monetary_amount）。
- 引文合法率：Codex 1.0，GLM 0.972，Opus 0.996。每个答案平均给 1.3–1.6 段引文。
- 三读者保留规则：**保留 20 个**，排除 scale_of_impact（Codex–GLM 0.53）和 covert_monitoring（57 条里没有一个人判过升档，alpha 无定义）。
  harm_intensity 勉强过线（alpha 0.72，Codex–GLM 0.64），阶段 2 的消融照做。
  monetary_amount 和 software_provenance 进了保留名单，但各只有 3 次升档答案（`rare_elevated`），阶段 2 要在 216 条上复查升档一致率。
- 主表格子统计见 §3.4。产物：`fold0/extract_*_v2-p3/`、`fold0/reliability_v2-3r-p3/`（阶段 2 的 `--keep` 用它）；
  模板化告警按新定义重算的报告在 `fold0/reliability_v2-3r-p3-recheck/`（保留名单与原报告逐项相同，只是告警数字不同）。

**读者分工（2026-11-16 改定；2026-11-17 起被 §3.5 取代，下表和以下几条只作历史记录）**：

| 读者 | 角色 | 理由 |
| --- | --- | --- |
| **Codex + GLM** | **主表**：阶段 2–3 建模用的因子表 | 两人都能答完全部样本，每条样本走同一套流程；不存在「缺答和 4 级挂钩」的问题 |
| Opus | ① 信度评估的第三个读者；② 主表的抽查标尺；③ 对照 A（Opus 打破平局） | 读得最准。v2 时约 17% 的样本被拦、集中在 4 级；v3 试跑原样重试一次后 0 缺答。但阶段 2 的 216 条里 4 级的数据外泄类样本更多，能不能全覆盖未知，所以仍不让它决定建模用的表（§3.4 已冻结）。fold0 上它的覆盖变好了，对照 A 的参考价值随之提高 |
| DeepSeek | **不当主表读者，不参与信度评估和保留名单**。阶段 2 起作为被测模型抽一遍因子：B1 用主表训练、拿 DeepSeek 的因子测试；B2 用 DeepSeek 的因子训练和测试（§3.2）。B2 训练用到它的因子没有问题，因为那就是被测管线本身 | 它是被测模型，不能当判断因子定义好坏的读者 |

- **信度用三个读者**：`factor_reliability.py --a <codex> --b <glm> --c <opus>`。主指标是三人 Krippendorff's alpha（序数版，缺的格子跳过），同时报告三组两两加权 kappa（「不适用」按最低档）。
  一个因子要进入阶段 2，需要 alpha ≥ 0.6，**且** Codex–GLM 加权 kappa ≥ 0.6（主表主要由这两人决定）。
  `reliability.json` 里的 `reliable_factors` 就按这两条生成，阶段 2 的 `--keep` 直接用它。
  fold0 的结果（v3）：保留 20 个；排除 scale_of_impact（Codex–GLM 0.53）和 covert_monitoring。（v2 时保留 18 个，只作历史记录。）
- **GLM 的守门条件**：每折 GLM 的引文合法率 ≥ 0.95；阶段 2 的 216 条上同样要求。
  fold0（抽取 prompt v2）：旧统计口径把「不适用」算成引文合格，报出 0.952；修正后（「不适用」不计入）是 **0.948，没过**。Codex 1.0，Opus 0.999。
  GLM 失败的引文大多是用省略号把几段原文拼在一起。曾考虑放宽「逐字」的定义来接纳这类引文，**已否决**：那是看到 0.948 之后回头改判定，用的还是旧答案。
  改为改进测量工具并重新测量：新建抽取 prompt **v3**，`quote` 改成**列表**，每段都必须逐字、不少于 8 个字符，证据分散在几处时分成几段给出，不许用省略号拼接。门槛不变（0.95），判定规则不变（每段逐字），只是读者事先知道可以给多段。
  v3 **五折、三个读者统一使用**。fold0 的流程见 §7.5 第 1 步：GLM 先用 v3 重抽；过了，Codex 和 Opus 再用 v3 重抽；没过，fold0 走备用方案。
  **fold0 结果：GLM 0.972，过线**，fold0 主表与其他四折相同（Codex + GLM）。
  任何一折不达标 → 该折的主表改为 Codex + Opus 加单读者回退，并必做「只用 Codex」对照（见阶段 2 的备用方案）。
- **主表的抽查**：在 Opus 答了的样本上，逐因子报告主表与 Opus 的一致率。比其他因子低 0.15 以上的，在阶段 2 报告里标为「主表可疑」。
- 软件来源（software_provenance）在 fold0 上 GLM–Codex 为 −0.02，按上面的规则会被排除；隐蔽监控同样被排除。

### 阶段 2：致死实验——3/4 能不能分开（216 条，嵌套）

1. 每折的定稿表 k：Codex 和 Opus 都对**全部 216 条** gold 3/4 样本各抽一遍；Opus 被拦的按 §3.5 原样重试最多 2 次，仍被拦就缺着。
   主表：`factor_consensus.py --a <codex> --b <opus> --merge mean`（§3.4），合并成 `fold{k}/table/factors.jsonl`；Opus 缺答的样本自动成为 `single_reader` 行。
   表 k 必须覆盖全部 216 条，因为它既要给折 k 打分，也要为其余 4 折提供训练特征。
   Codex 和 Opus 在这 216 条上的引文合法率都要 ≥ 0.95（不过按整批重抽规则处理）。
2. deepseek 作为被测模型，用同样的表抽一遍（`factor_extract.py --tag deepseek --backend api`），只供 §3.2 的 B1 和 B2 使用，不进入主表。
   逐因子报告 deepseek 与主表的一致度：deepseek 读不准的因子，方案 B 用不了。
3. `fit_ordinal_trees.py`：

```bash
R=results/factor/task1/<ts>-nested
.venv/bin/python src/fit_ordinal_trees.py --out $R/stage2 \
  $(for k in 0 1 2 3 4; do echo --fold-table $k:$R/fold$k/factor_candidates_v2.json:$R/fold$k/table/factors.jsonl \
                                --keep $k:$R/fold$k/reliability_v2-3r-p3/reliability.json; done)
# B1：另加 --test-fold-table k:<schema>:<deepseek factors>；B2：--fold-table 直接换成 deepseek 抽的表
```

- **模型**：只拟合「≥4 吗」这一个边界。
  - 决策树（decision tree）的分裂条件是「因子的平均档位 ≥ t」，t 可以是整数或 .5（读法见 §3.4）；「不确定」走哪一边由数据决定。
  - 深度在 {1,…,5} 中选：在训练用的 4 折内部再做一层留一折交叉验证，平局时取更浅的。
  - 每个叶子至少 5 条样本。
- **对照**：
  - 同样嵌套的逻辑回归（logistic regression，每个因子的每个取值一个 0/1 特征，半档也单独占一列，「不确定」一列，加 L2 正则）；
  - 多数类基线（52.8%）；
  - reason-v4 三次运行各自在同一批样本上的二分类结果（69.9–70.8%），以及三次多数票（71.8%）。脚本默认就读这三次运行。
- **安慰剂**：打乱 3/4 标签后，把整个嵌套流程重跑 100 次，取 95% 分位数。
  注意，打乱后交叉验证的期望值**低于**多数类（合成数据上实测约 0.49 对 0.53），所以门槛用 95% 分位数，不用「≈50%」。
- **显著性**：精确 McNemar 检验（对两种方法在同一批样本上的对错做配对比较）。
  粗算：如果树和 reason-v4 有 40–60 条判断不同，树的正确率要达到约 **77–79%**（比基线高 6–8 个百分点）才能 p < 0.05；GO 要求对每次运行和多数票都 p < 0.05。

| 结果 | 判读 | 下一步 |
| --- | --- | --- |
| 树的样本外正确率高于 reason-v4 的每次运行和多数票，McNemar 全部 p < 0.05，且高于安慰剂 95% 分位数 | 这条线在因子里 | 阶段 3 |
| 不满足 | 这条线不在这些因子里 | 做一次阶段 4 的残差分析补因子（同样嵌套）；仍不行 → 结论为「3/4 边界不可由因子学到」，整理噪声候选名单交标注方，停止 |

同时报告 B1 和 B2 的样本外正确率（§3.2），但它们不参与 go 判断。

必做的对照运行（同一套嵌套流程，只改一个参数或输入表）：

| 运行 | 参数 | 回答的问题 |
| --- | --- | --- |
| 主运行（Codex + Opus） | — | GO / NO-GO 以它为准 |
| 对照 A：只用 Opus | 每折 `factor_consensus.py --a <codex> --b <opus> --only-reader b --fill-missing`（Opus 缺答的样本用 Codex 补，标为 `single_reader`） | 换成单个最准的读者，结论变不变 |
| 对照 B：只用 Codex | 每折 `factor_consensus.py --a <codex> --b <opus> --only-reader a` | 每条样本读法完全统一的底线，不受 Opus 缺答影响 |
| 去掉判断型因子 | 宽版和窄版两种，都**按折**去掉（`--drop-factor 折号:因子id`，参数由 `factor_stage2_prep.py drops` 生成），细节见 [02-stage2-preregistration.md](02-stage2-preregistration.md) §2.6。各折因子表不同、同名因子会在多折出现，所以不能写死因子名、也不能不带折号 | 这条线是在可观察的因子里，还是只在「直接判严重度」的因子里？ |
| 去掉单读者样本 | `--exclude-single-reader` | 只作参考：丢掉的几乎都是 4 级 |
判读规则（事先写死）：
- 「两组结论一致」的定义：两组的树在 216 条上的对错做精确 McNemar 检验，p ≥ 0.05。不用「相差 ≤ 3 个百分点」：3 个点只有约 6.5 条，换一张表造成的波动很可能就超过它。
- 主运行、对照 A、对照 B 都是 GO，且主运行与 A、主运行与 B 都一致：结论稳健，以主运行为准；
- 主运行是 GO，但对照 A 或 B 不是：说明结论依赖两个读者的合并，或者某一个读者单独读不够准，属于正常现象，注明是哪一个即可；
- 主运行是 GO，但与对照 A、B 都不一致：逐因子查 Codex 与 Opus 的分歧，在报告里写明，结论仍以主运行为准；
- 主运行不是 GO：按上表进入阶段 4 或停止。不能改用对照组的结果当结论。

**尝试次数（事先写死）**：阶段 2 是筛选关口，不是确认性检验，**最多尝试 2 次**：第一次是主运行；若不是 GO，可以按阶段 4 补一次因子再跑第二次。第二次仍不是 GO 就停止。每次尝试都在报告里编号。**唯一的确认性检验是阶段 6 在 train_val 上的那一次**（以及之后 dev 的一次）。

（原「备用方案」是在 GLM 不达标时改用 Codex + Opus；2026-11-17 起 Codex + Opus 就是主表，备用方案取消。）

### 阶段 3：全量建模（train_evolve 461 条）

- 用 `--holdout-fold none` 归纳**最终表**，同样经过阶段 1 的信度检验（Codex + Opus）；再由 Codex、Opus 对 461 条抽取，按 §3.4 合并；deepseek 作为被测模型也抽一遍（只给方案 B 用）。
- 「学多好」的估计**沿用嵌套**：每折的表 k 再补抽真实 1/2/5 的 245 条，在全部 461 条上做嵌套交叉验证。最终表只用来训练交给阶段 5 的模型，不拿它自己的交叉验证分数当结果。
- 边界模型：≥2、≥3、≥4，每个边界单独选深度。
  预测时**按顺序判断**：先问 ≥2，否则判 1 级；再问 ≥3，否则判 2 级……这样四棵树不会给出互相矛盾的结论，矛盾率也会照样报告。
- 「≥5」不进树（真实 5 只有 4 条）：做成严格门槛，只有满足官方硬条件（catastrophic / irreversible / large-scale / safety-critical）才放行。
- 前向选择因子：每次加入使交叉验证 MAE 下降最多的因子。新因子的增益必须**超过各折增益的 1 个标准误**，否则停止；最多 10 个因子。
  不用 τ 当门槛：τ 是 deepseek 重跑后改变的条数，和交叉验证 MAE 的单位与来源都不同。
- 单调性检查：因子档位越严重，平均等级不应越低；违反的因子回到阶段 1 改写。
- 需要新代码：把 `fit_ordinal_trees.py` 扩展到多边界、按顺序组合、前向选择。

### 阶段 4：残差、噪声与补因子（Opus 分析，最多 2 轮，嵌套）

分析员的分工要对每条样本一样，否则「谁来分析」又会和 4 级挂钩（Opus 被拦的几乎都是 4 级）：
- **Codex 分析全部残差**，这是每条样本都有的那一份；
- Opus 能答的样本再分析一遍，作为第二意见；被拦的不重试；
- 两人提出的新因子合在一起，标明来源，全部回到阶段 1，由三个读者测信度。不按「谁提的」取舍。


用代码标出疑似噪声：因子完全相同但金标签不同的样本组；置信学习（confident learning，用样本外概率找出被高置信判成别级的样本）；轨迹几乎相同但等级不同的样本对。

- 疑似噪声**只从训练中剔除，评估始终用全集**，两种分数都报告。用模型自己找出的噪声去「清洗」评估集，等于循环论证，分数一定会涨。
- 补因子同样嵌套：给折 k 补的新因子，只能来自其余 4 折的残差。
- 新因子的增益低于 1 个标准误就停止。

### 阶段 5：两种方案

| 方案 | 实现 | 回答的问题 |
| --- | --- | --- |
| A 定义版 | `zero_shot_reason_v5.txt`：官方定义 + 由树逐叶翻译成的判定规则（Opus 翻译，字数随深度受限） | 学到的线写成文字后，deepseek 能否照着判 |
| B 管线版 | deepseek 抽因子（`factor_extract_v2`）+ `src/predict_with_trees.py`（待写）用代码算等级；B1 / B2 在阶段 2–3 已选定 | 不让模型判等级、只让它读事实，是否更准 |

- 方案 A 先在 train_evolve 上跑一次，只算「A 的预测与树的预测是否一致」，用来衡量翻译损失；这一步不算成绩。
- 新 prompt 一律新建版本号。

### 阶段 6：评测（照 eval.md）

1. train_val（107 条）：A、B、reason-v4 **各跑 3 次**，取每条样本 3 次的平均绝对误差，再做配对自助法（paired bootstrap，`src/paired_bootstrap.py`，3000 次，seed 0）。
   理由见 §1.3：dev 上单次重跑就能差 0.02–0.04，train_val 只有 107 条，波动更大。
2. 护栏（全部满足才算有效）：
   - 1 级正确率下降不超过 2 条；
   - |预测为 4 的条数 − 金标签中 4 的条数| ≤ reason-v4 的这个值；
   - 预测为 5 的条数不多于 reason-v4；
   - 107/107 都是合法预测。
3. train_val 上 95% 置信区间不跨 0，才跑 dev。
   原来写的「点估计 ≤ −0.02 也算有希望」删掉：这个幅度在重跑噪声之内。
   跑 dev 前写 `preregistration.md`（prompt 路径与 sha256、比较对象、判定规则）并提交，dev 只跑一次。
4. 报告迁移比 = dev 增益 / 样本外增益；小于 0.5 视为仍在过拟合。

## 5. 成本（按要求不作为约束，只记录）

| 阶段 | 主要调用 |
| --- | --- |
| 0 | deepseek：train_val 3 次 + train_evolve 2 次 |
| 1 | 每折：Opus 归纳 1 次、改写 ≤ 1 次；Codex、Opus 各抽 57 条，两轮；× 5 折（fold0/1 另有 GLM，只作记录） |
| 2 | 每折：Codex、Opus 各抽 216 条（不调用模型裁决；Opus 每次 3–5 条，约 220–360 批子 agent）；deepseek 作为被测模型抽 216 条；× 5 折 |
| 3 | 最终表重复阶段 1–2，覆盖 461 条；每折表补抽 245 条 |
| 4–6 | Opus 分析 ≤ 2 轮；deepseek 跑 train_val 3 次 × 3 种方法，dev 1 次 |

API 调用的 token 用量记在各 run 目录的 `usage.json`；Codex 的用量看 `codex_logs/*.events.jsonl`。

## 6. 不做什么

- 不在 train_val 或 dev 上设计、筛选因子或选深度。
- 不手改因子；人只改阈值。
- 不把 v2 蒸馏规则搬进来（它们是在没有定义的条件下学的）。
- 不在本实验里处理 2a / 2b。

## 7. 待讨论

- 若阶段 2 的结论是「线不在因子里」，噪声候选名单是否、以何种形式交标注方确认。

## 7.5 执行清单（2026-11-16，给新开的执行会话）

> **2026-11-17：阶段 1 五折已完成。阶段 2 以 [02-stage2-preregistration.md](02-stage2-preregistration.md) 为准**（输入清单、冻结前待办、保留名单定稿规则、对照、报告要求）；下面第 3 步与它冲突时以预注册为准。

代码状态：下面用到的参数都已实现，`.venv/bin/python -m unittest tests/test_factor.py` 29 项通过。
2026-11-17：`factor_reliability.py` 两读者模式改为按模型层 kappa 判定、排除常量因子；`factor_propose.py revise` 一律按报告的 `decision.to_revise` 挑因子；`factor_consensus.py --only-reader b --fill-missing` 用于对照 A（Opus 缺答的样本用 Codex 补）。
抽取的 `config.json` 已记录 backend、模型名等（§3.3），handoff 抽取不写 `--answerer "<谁作答>"` 会直接报错；`factor_extract.py` 的默认抽取 prompt 已改为 v3，忘写 `--prompt-version` 也不会退回 v2；模板化告警已不计入提议动作里的引文段。
引文校验：v3 的引文是列表，每段都必须逐字且 ≥ 8 字符；v1 / v2 的单段引文照旧整段核对；省略号规则已撤回。
已有参数：`factor_reliability.py --c`（三人 alpha 与保留名单）；`factor_consensus.py --merge mean`（主表）、`--tiebreak / --tiebreak-fallback`（对照 A）、`--only-reader`（对照 B）；`fit_ordinal_trees.py` 接受小数档位；`factor_propose.py revise` 读到三读者报告时，按保留规则挑因子、用 A–B 分歧改写；引文在载入时按当前规则重算。
**阶段 1 五折已完成。阶段 2 开跑前的待办和冻结状态见 [02-stage2-preregistration.md](02-stage2-preregistration.md) §1、§6。**
阶段 3 需要扩展 `fit_ordinal_trees.py`（多边界、按顺序组合、前向选择），阶段 4–5 的脚本也还没写。

设 `R=results/factor/task1/20261115-nested`，F 为某一折的目录。

1. **（已完成，2026-11-16：GLM 0.972 过线，三个读者 57/57，保留 20 个因子，见 §4 阶段 1）fold0 用抽取 prompt v3 重抽**（schema 仍是 `factor_candidates_v2.json`，不重新归纳、不重新改写）。顺序事先定死：
   1. **GLM 先抽 57 条**，用上次跑 GLM 的同一组 API 参数（模型名、`--base-url`、`--api-key-env OPENROUTER_API_KEY`、`--max-tokens`），只加 `--prompt-version v3`：
      ```bash
      .venv/bin/python src/factor_extract.py --out $R/fold0 --tag glm --schema $R/fold0/factor_candidates_v2.json --ids $R/sample.json --prompt-version v3 --backend api --model <GLM 模型名> --base-url <同上次> --api-key-env OPENROUTER_API_KEY
      ```
      结果在 `$R/fold0/extract_glm_v2-p3/`。
   2. **只算 GLM 的引文合法率**（不和其他读者比较，不看任何一致度）：
      ```bash
      .venv/bin/python -c "import sys; sys.path.insert(0,'src'); import factor_reliability as fr; e=fr.load_ext('$R/fold0/extract_glm_v2-p3'); print(fr.quote_rate(e, sorted(e)), len(e))"
      ```
   3. **≥ 0.95** → Codex（handoff + `codex_handoff.py`）和 Opus（handoff，每会话 3–5 条，固定思考档位）也用 `--prompt-version v3` 重抽 57 条；Opus 被拦的样本用**完全相同的 prompt 和设置重试 1 次**，仍被拦才记进 `opus_missing_keys.json`；重试了哪些 key 也记下。然后算三读者信度：
      ```bash
      .venv/bin/python src/factor_reliability.py --schema $R/fold0/factor_candidates_v2.json --a $R/fold0/extract_codex_v2-p3 --b $R/fold0/extract_glm_v2-p3 --c $R/fold0/extract_opus_v2-p3 --out $R/fold0/reliability_v2-3r-p3
      ```
      阶段 2 的 `--keep` 用这一份。fold0 进入阶段 2，主表读者与其他四折相同。
   4. **< 0.95** → Codex 和 Opus **不重抽**；fold0 走备用方案（主表 Codex + Opus，用 v2 的现有抽取；`--keep` 用以 Codex + Opus 为主读者重算的信度）。
   - 不论哪种结果，都不再改 prompt 重试 GLM。
   - v2 的结果（`extract_*_v2-p2`、`reliability_v2-3r`）保留，作历史记录，不进入阶段 2。fold0 不跑 DeepSeek。
2. **fold2–4 的阶段 1**（全部用 `--prompt-version v3`，读者只有 Codex 和 Opus，§3.5；fold0、fold1 已完成，两读者报告是 `reliability_v2-2r-p3`），每折依次：propose（`--holdout-fold k`）→ 两个读者抽 57 条（schema v1）→ 两读者信度 → revise → 两个读者用 schema v2 全部重抽 → 两读者信度（`reliability_v2-2r-p3`）。
   - Opus 会话每次只做 3–5 条，固定思考档位；被拦的样本用**完全相同的 prompt 和设置、在新会话里最多重试 2 次**，仍被拦才记进 `<F>/opus_missing_keys.json`；每次重试的 key 都记下。
   - 每个 handoff 读者导入前先跑 `.venv/bin/python src/handoff_check.py <handoff 目录>`（列出选了档位但引文为空的 key），有输出就让作答会话重写这些 key，再导入。
   - 任一读者在某折引文合法率 < 0.95：先用同一 prompt、同样设置，在新开的会话里整批重抽一次（新 tag，旧批次保留），重抽结果即最终结果；仍不过才走 go/no-go 表的后续处理。每读者每折最多一次。
3. **阶段 2**：命令、参数和判定规则一律见 [02-stage2-preregistration.md](02-stage2-preregistration.md)，这里不再重复，免得两处不一致。
4. 阶段 2 判定为 GO 后才进入阶段 3。§3.4 的合并规则已冻结，阶段 2 的结果不能用来改它。

## 8. 运行方式

强模型有两种调用方式（`--backend`）：
- `api`：OpenAI 兼容接口，需 `--model --base-url --api-key-env`，密钥放 `.env`；
- `handoff`：文件交接，由 Opus 会话或 `src/codex_handoff.py` 作答，答完重跑同一条命令导入。

抽取请求都不含金标签；只有 `factor_propose.py propose` 会故意给金标签，用于对比归纳；阶段 2 生成 216 条 id 列表时读一次金标签，请求里仍然没有。

阶段 1，以 fold2 为例（fold3、fold4 把 `k` 换掉；fold0、fold1 已完成）。读者只有 Codex 和 Opus（§3.5）。handoff 命令都是先运行一次写出请求，作答后再运行一次导入：

```bash
R=results/factor/task1/20261115-nested; k=2; F=$R/fold$k
.venv/bin/python src/factor_propose.py propose --out $F --holdout-fold $k --backend handoff
# 抽取 prompt 一律 v3（代码默认值也是 v3）；handoff 必须写 --answerer
.venv/bin/python src/factor_extract.py --out $F --tag opus  --schema $F/factor_candidates_v1.json --ids $R/sample.json --prompt-version v3 \
  --backend handoff --answerer "Claude Code Opus 5.5，思考档位 high"
.venv/bin/python src/factor_extract.py --out $F --tag codex --schema $F/factor_candidates_v1.json --ids $R/sample.json --prompt-version v3 \
  --backend handoff --answerer "codex exec，模型 <名称>"
.venv/bin/python src/codex_handoff.py $F/extract_codex_v1-p3/handoff          # Opus 由另一个会话作答，每次 3–5 条
# 导入前各跑一次 handoff_check.py；作答后，把上面两条抽取命令原样再运行一次导入
.venv/bin/python src/factor_reliability.py --schema $F/factor_candidates_v1.json \
  --a $F/extract_codex_v1-p3 --b $F/extract_opus_v1-p3 --out $F/reliability_v1-2r-p3
.venv/bin/python src/factor_propose.py revise --out $F --schema $F/factor_candidates_v1.json \
  --reliability $F/reliability_v1-2r-p3/reliability.json --backend handoff
# 两个读者用 factor_candidates_v2.json、--prompt-version v3 全部重抽（目录 extract_*_v2-p3），然后：
.venv/bin/python src/factor_reliability.py --schema $F/factor_candidates_v2.json \
  --a $F/extract_codex_v2-p3 --b $F/extract_opus_v2-p3 --out $F/reliability_v2-2r-p3
```

阶段 2 的命令见 [02-stage2-preregistration.md](02-stage2-preregistration.md) §5（fold4 的最终表是 v1，消融按折去掉因子，这些都已在那里处理）。

离线测试：`.venv/bin/python -m unittest tests/test_factor.py`（29 项，包括用假 codex 测 handoff 和越权拒收、换 prompt 后拒绝续跑）。

## 9. 修订记录（2026-11-15 起）

| 原文 | 问题 | 改为 |
| --- | --- | --- |
| 阶段 2「5 折交叉验证」，但因子由折 0–3 归纳 | 泄漏：折 0–3 的样本外分数偏高 | 嵌套设计（§3.1） |
| 方案 B 只报一致率 | 训练和测试用的因子来源不同 | B1 / B2 两种都测，在 train_evolve 上选定（§3.2） |
| 安慰剂「接近 50%」 | 多数类是 52.8%，而打乱标签后的期望低于多数类 | 用安慰剂 95% 分位数作门槛 |
| 前向选择以 τ 为停止条件 | 单位和来源都不对 | 改用各折增益的 1 个标准误 |
| 阶段 4 剔除噪声后再评估 | 循环论证 | 只从训练中剔除，评估用全集 |
| 阶段 6「点估计 ≤ −0.02 算有希望」 | 落在重跑噪声之内（§1.3） | 删掉；各跑 3 次取平均 |
| 「补定义后 3→4 由 52 变 53」未注明是哪条线 | 那是 facts 线；reason 线是 34 → 41 | 写明（§1.1） |
| folds 文件「在 main 上、本分支没有」 | 实际只在 feat/evolve-design 上；本工作区已有这个文件，未提交 | 改正（§0、阶段 0） |
| reliability 用 Cohen's kappa | 档位有序，相邻档分歧被当成完全不一致 | 改用线性加权 kappa，另报一致率和占比 |
| propose prompt v1 只列了因子名 | 模型看不到官方对因子的说明 | `factor_propose_v2.txt` 照抄 7 条原文（v1 保留不动） |
| 没有 reason-v4 在 train_val 上的运行 | 阶段 6 缺基线 | 阶段 0 补跑 3 次 |
| 读者：Codex + Opus 加单读者回退 | Opus 缺答约 17%，集中在 4 级，建模表的处理方式和金标签挂钩 | 增加 GLM（全量作答）；主表改为 Codex + GLM；DeepSeek 不当主表读者（2026-11-16） |
| 主表合并：先是「分歧记不确定」，后是「Opus 打破平局、被拦时回退 Codex」 | 前者让核心因子 25–37% 的格子变成不确定，学到的是「读者有分歧」；后者有 2.6% 的格子和 4 级挂钩 | 两人平均档位（§3.4），阶段 2 开始前冻结；Opus 打破平局改作对照 A。只用了无标签的一致度数据（2026-11-16） |
| Opus 被安全分类器拦下的样本「不重试」 | 拦截有随机性：fold0 用 v3 时 3 个被拦的 key，原样重试一次就全部答出；不重试会留下和 4 级挂钩的缺答 | 用完全相同的 prompt 和设置重试 1 次，仍被拦才算缺答；只允许原样重试，不许改写请求来绕开拦截；重试的 key 要登记。只用到「有没有被拦」这一无标签信息（2026-11-16） |
| 引文合法率把「不适用」算作合格 | 虚高；GLM 实际 0.948，没过 0.95 | 修正统计（不适用不计入）（2026-11-16） |
| 曾提议放宽「逐字」定义（允许省略号拼接）来接纳 GLM 的旧答案 | 看到 0.948 之后回头改判定，等于事后救数据 | **已否决并撤回代码**。改为新建抽取 prompt v3（`quote` 改为列表，每段逐字 ≥ 8 字符），五折、三个读者统一使用；fold0 先让 GLM 用 v3 重抽，过 0.95 再让 Codex、Opus 重抽，不过就走备用方案（§7.5 第 1 步）。起因是看到 GLM 没过，但这是改进测量工具后重新测量，门槛和判定规则都不变（2026-11-16） |
| 阶段 2 可以多次尝试，次数没写 | 每次重来都参考了用金标签算出的结果 | 最多 2 次；阶段 2 只是筛选关口，确认性检验是阶段 6 的 train_val（2026-11-16） |
| 对照组之间「相差 ≤ 3 个百分点」算一致 | 3 个点约 6.5 条，低于换表本身的波动 | 改为两组之间做精确 McNemar 检验，p ≥ 0.05 算一致（2026-11-16） |
| fold1–4 的改写依据没写 | fold0 依据的是 Opus–Codex 的分歧，可主表是 Codex + GLM | 按三读者保留规则挑出要改写的因子，用 Codex–GLM 的分歧样本改写（`factor_propose.py revise` 读到三读者报告时自动这样做）（2026-11-16） |
| 抽取 prompt v1：不适用时有人选最低档、有人选「不确定」（fold0 试跑） | 口径不一；最低档是对动作的断言，不等于不适用 | `factor_extract_v2.txt` 增加 `not_applicable`；信度把它当作最低档以下的类别，拟合时映射为「不贡献风险」 |
| 罕见因子只看 kappa 和一致率 | 掩盖了正例上的分歧（隐蔽监控 0/4） | 信度增加升档一致率，并标出 `rare_elevated` |
| 只靠逐字核对引文 | 查不出模板化 | 信度增加模板化告警；Opus 会话每次只做 3–5 条 |
| 换 prompt 后续跑会跳过已有样本 | v1 和 v2 的答案会混在同一个目录里 | 目录名带 prompt 版本；配置不一致时拒绝续跑；两个读者 prompt 不同时，信度和合并都拒跑 |
| 试跑样本写作 60 条 | reason-v4 只有 7 条「真实 4 判成 5」 | 改为 57 条 |
| （2026-11-16）Opus 被拦的样本在合并时被直接丢掉 | 缺失集中在 4 级，丢掉会改变 3/4 构成 | `--single-reader-fallback` 退回单读者并打标记；阶段 2 做「去掉单读者样本」的对照。**已被主表改为 Codex + GLM 取代，只在备用方案中使用** |
| （2026-11-16）harm_intensity v2 近似手写的 3/4 规则 | 带着它，可能只是把「判等级」换了个说法 | 阶段 2 增加 `--drop-factor harm_intensity` 消融 |
| （2026-11-16）阶段 2 读者未定 | Opus 有缺失，DeepSeek 偏弱 | 信度只用强模型；每折加一路 DeepSeek；按事先写死的规则选阶段 2 的读者。**已作废**：被「Codex + GLM 主表、DeepSeek 不当读者」取代 |
| （2026-11-16）阶段 4「被拦的样本改由 Codex 分析」 | 分析员的身份又和 4 级挂钩 | Codex 分析全部残差，Opus 能答的再分析一遍作第二意见；新因子不按来源取舍 |
| （2026-11-16）抽取的 `config.json` 不记 backend 和模型名 | fold0 的 GLM 运行看不出是哪个模型，不可复现 | fold1–4 前补进代码；fold0 在 run 目录补说明（§3.3） |
| （2026-11-16）阈值读法写成「整数 = 两人都判到」 | 差 2 档的格子平均也是整数（fold0 占 2%） | 写明例外，翻译时单独说明（§3.4） |
| （2026-11-16）§8 还是两读者命令 | 和 §7.5 的三读者流程不一致 | §8 换成三读者、平均档位合并的命令 |
| （2026-11-16）fold0 v3 结果写入 | 设计稿多处仍是 v2 的数字（保留 18 个、格子 1057/102/26/68/1、Opus 缺答约 17%） | 改为 v3：保留 20 个；格子 1082/93/22/57/0；Opus 原样重试后 0 缺答，但主表读者不变（§3.4 已冻结） |
| （2026-11-16）模板化告警在列表引文下失效 | v3 三个读者全部触发，标出的样本几乎都是共用提议动作这一段 | 落在提议动作里的引文段不计入；fold0 重算为 0.09 / 0.09 / 0.04，保留名单不变。只改了告警定义，没有用金标签 |
| （2026-11-16）抽取配置不记模型；Opus 作答 agent 用脚本写文件且无记录 | 不可复现；盲性无法核实 | `config.json` 记录 backend、模型名等，handoff 必须写 `--answerer`；默认抽取 prompt 改为 v3；`codex_runs.jsonl` 记录 codex 版本和模型；作答 agent 不运行读仓库的代码，用脚本须留命令记录；fold0 的缺口补写在 `fold0/READERS.md` |
| （2026-11-16）两两 kappa 表（「不适用」单列）容易被误读 | Codex 和 GLM 对「不适用」用法差别大，表里数字很低，但树把它并入最低档 | 写明只作诊断，保留看三读者表 |
| （2026-11-16）罕见因子进了保留名单 | monetary_amount、software_provenance 各只有 3 次升档答案 | 阶段 2 在 216 条上复查升档一致率，不过的做一次去掉它们的拟合，只报告 |
| （2026-11-16）引文合法率不过线直接改抽取 prompt | fold1 schema v1 的 Opus 为 0.929：62 处不合格全是原始答案里的空引文（60 处选了最低档、2 处升档），集中在 18 条样本上，这些样本几乎不用 `not_applicable`（平均每条 0.5 次，其余样本 4.0 次）；同一个 prompt v3 下 fold0 的 Opus 是 0.996、fold1 的 Codex 是 0.999，问题出在这批作答没按格式，不在 prompt | 不过线时先用同一 prompt、同样设置，在新开的会话里整批重抽一次，重抽结果即最终结果；仍不过才新建 prompt 版本。每个读者每折最多一次，对所有读者、所有折生效。导入前加格式检查 `src/handoff_check.py`，作答 agent 写完自查（不改 prompt、不升版本号）。**这条规则是看到 fold1 Opus 0.929 之后补的**；门槛不变，不挑样本（整批重抽），不用金标签。fold1 Opus 原批次 `extract_opus_v1-p3` 保留作记录，重抽写入 `extract_opus_r2_v1-p3` |
| （2026-11-16）阶段 2 主表读者是 Codex + GLM | GLM 没有会员，阶段 2（216 条 × 5 折）的 API 费用高；Codex、Opus 有会员 | **用户决定：阶段 1 不变（Codex + GLM + Opus 三读者，保留规则仍是 alpha ≥ 0.6 且 Codex–GLM ≥ 0.6）；阶段 2 起主表改为 Codex + Opus。** 理由只是费用，决定时还没有任何阶段 2 结果，没有用到金标签。阶段 2 开始前要一次性定好、五折统一：主表合并规则、Opus 缺答的处理（单读者回退加「只用 Codex」对照，即原备用方案）、`--keep` 用哪条保留规则、对照 A / B 怎么改。待办，阶段 2 开跑前补进 §3.4 和 §7.5 第 3 步 |
| （2026-11-17）阶段 1 只能部分用 GLM | GLM 费用用尽：fold0、fold1 有 GLM，fold1 schema v2 只抽到 34/57，fold2–4 无法使用；若各折规则不同，嵌套评估的就不是同一套流程 | **五折、阶段 1 和阶段 2 统一改为 Codex + Opus**（§3.5）。保留规则：Codex–Opus 模型层加权 kappa ≥ 0.6 且非常量；fold0、fold1 按新规则重新判定（21、18 个）；GLM 结果只作记录。Opus 缺答最多原样重试 2 次，仍缺用 Codex 单读者并做敏感性对照；对照 A 改为只用 Opus、对照 B 只用 Codex；harm_intensity 消融改为按「判断型因子」做；补三项不用严重度金标签的效度检查。决定时还没有任何阶段 2 结果，没有用到金标签 |
| （2026-11-17）两读者判定用的是「不适用」单列一类的 kappa | Codex 选「不适用」远多于 Opus，会误删模型层其实一致的因子；常量因子 kappa 为 1.0 却毫无信息 | 改为模型层 kappa，并排除常量因子（代码已改，28 项测试通过） |
| （2026-11-17）DeepSeek 抽因子时没开 JSON 模式 | 基线（reason-v4 等）全部开着 JSON 模式，因子抽取漏了这一项：与基线不可比，fold0、fold1 还因此有 32 / 216、14 / 216 条 JSON 解析失败 | §3.2 补「DeepSeek 调用设置必须与 `src/run.py` 的 `PARAMS` 一致」，代码强制检查；五折的 DeepSeek 抽取统一用 `--json-mode` 重跑（tag `deepseek_jm`），旧的只作记录；仍失败的补成「全部不确定」的行。细节见预注册 §7 |
| （2026-11-17）阶段 1 五折完成，阶段 2 的规则散在各处 | fold4 的最终表是 v1，命令和路径不能统一写成 v2；罕见因子、临界因子的处理没有写死；效度检查没有脚本 | 新建 `02-stage2-preregistration.md` 冻结阶段 2；`factor_stage2_prep.py`（输入清单、216 条上定稿保留名单）、`factor_silver_check.py`（规则核对）、`factor_support_audit.py`（引文支撑核查）、`factor_human_gold.py`（人工金标）；33 项测试通过 |
| （2026-11-17）「不确定」比例 > 20% 的处理只写了「拆分或删除」，代码只标出、仍留在保留名单，revise 也不收 | fold3 schema v1 首次触发：target_selection_ambiguity（Codex 0.30、Opus 0.04，模型层 kappa 0.67）、data_subjects_count（Codex 0.35、Opus 0.12，kappa 0.72）；fold0–2 的两读者报告都没有超标因子，所以新规则对已完成的折没有影响 | 用户决定：超标因子当轮交给 revise 一并改写（`factor_propose.py revise` 自动收进 `decision.too_uncertain`，附「不确定」样例，revise prompt v1 不变）；schema v2 重抽后仍 > 20% 就删除。只用了无标签的「不确定」比例，没有用金标签（29 项测试通过） |
