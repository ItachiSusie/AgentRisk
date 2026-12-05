# 合并 AgentRiskUpdate：分析与迁移方案

- **日期**：2026-12-04（第三版）。
  - 第二版按侧聊更正修订。
  - 第三版改用队友的新版包，主要变化是有了真实运行时间、prompt 版本记录和 dev 提交包。
- **状态**：**已执行**（2026-12-04，分支 `feat/merge-agentriskupdate`）。执行时有以下几处和原方案不同，本文已同步更新：
  - OpenRouter 模型目录保留版本号，叫 `deepseek-v4.1-flash-1017-openrouter`；
  - 事实卡片放在同一个目录 `results/analysis/task1/fact-cards/`。
  - `harness.gate` 要读逐例明细 `details.jsonl`，原包没有这些文件，所以导入的运行只能用 `src/paired_bootstrap.py` 比较（已改成支持 train-CV 和 Task 3）；新跑的运行两者都能用。
  - SUMMARY 的主表固定取 2026-11-04 那一批运行，因为「主要结论」引的是这批数字；之后同 prompt 的重跑（2026-11-10）不替换主表。
- **第三版增量**（2026-12-04，提交 F）：第三版包比第二版多 21 个 dev 提交包，`docs/dev_results.md` 改成每行都有提交包、四位小数。
  - 21 个都已导入，`src/evaluate.py` 复算的分数全部等于四位小数。命令是 `python src/import_agentriskupdate.py --only dev-v3`。
  - 第二版导入的 39 个运行和 2 个分析目录，`origin.json` 只追加了 `package_version` 等字段（`--only annotate-v2`），已有的值没改。
  - 原件归档：`source/` 根目录是第二版，`source/v3/` 是第三版改了的两个文件，见 `source/VERSIONS.md`。
  - 和事先设想不同的三点：
    - Task 1 和 2a 的 BM25 能用 `harness.run` 复现（`AGENTRISK_FIXED_SELECTION` / `AGENTRISK_SELECTIONS` 指向 `data/fewshot/bm25_dev_top20.json`），命令写在各目录 `config.json`；只有 2b 不能。用假模型试跑过，prompt 里正好是选择文件的前 k 个邻居。
    - dev 上的 DeepSeek 运行，包里只写了「DeepSeek v4.1 flash」。模型全名按同日 train-CV 运行推定为 `deepseek/deepseek-v4.1-flash-1017@DeepInfra`，`config.json` 的 `model_note` 写明是推定的。
    - `domains_v1`、`domains_v4` 零样本的「只用模型」和「加 Task 1」两个提交包预测完全相同。
  - 唯一仍没有提交包的 dev 分数：本仓库的 `zero_shot_facts_v4` 在 opus-4-8 上的 0.217。
- **来源文件夹**（下文简称「他的包」，指第二版）：
  - 第二版：`/Users/CS/AgentRisk/AgentRiskUpdate-v2`（原名 `AgentRiskUpdate`，只改了名）。合并 A–E 用的是它。
  - 第三版：`/Users/CS/AgentRisk/AgentRiskUpdate-v3`，复制自 `~/Downloads/AgentRisk 2`。导入脚本的默认来源已改成它。
  - 第一版：原 `AgentRiskUpdate-old`。它的文件都在第二版里（内容只差换行符和 README 多两句），已移到废纸篓。`~/Downloads/AgentRiskAnother` 是它的副本。

---

## 0. 结论先行

1. **他的包的内容**：一套独立的实验框架（harness，组织运行、调模型、打分的代码），4 个子任务的 prompt 迭代，32 个 train-CV 运行，以及 7 个 dev 提交包。
   - 模型以 claude-opus-4-8 为主。
   - train-CV 是训练集 5 折交叉验证（cross-validation）：568 条训练样例按场景组分成 5 折，每折轮流当测试集，其余 4 折当示例池。
2. **新包和旧包的区别**：除 `README.md` 和新增的 4 样东西以外，其余文件只差换行符（旧包 CRLF，新包 LF）。这一点我用 `diff -rq --strip-trailing-cr` 确认过。所以之前的核对仍然有效。新增的 4 样东西是：
   - `prompts/CHANGELOG.md`：每版 prompt 的写入时间、针对的问题、改了什么、结果；
   - `runs/TIMELINE.md`：每次运行的起止时间，精确到分钟；
   - `docs/dev_results.md`：dev 上的分数和时间；
   - `submissions/`：7 个 dev 提交包。
3. **分数可复算**：我用自己写的脚本，拿我们的 gold 重算，没有运行他的代码。
   - 28 个 train-CV 运行：**28/28 一致**。
   - 7 个 dev 提交包：**7/7 与 `docs/dev_results.md` 一致**。
   - Task 3 dev 标签：**143/143 一致**。
4. **数据没有分歧**：他的 train、dev、split_manifest 和我们 `data/raw/` 的**内容完全相同**，只是序列化格式不同。
5. **时间和 prompt 迭代以他的记录为准，不需要再找他要材料**：
   - git 历史不需要。
   - `cache/` 和 `details.jsonl` 是可选的。
   - **时间一律取自 `runs/TIMELINE.md`、`docs/dev_results.md`、`prompts/CHANGELOG.md`**（2026 年，UTC-5），不读文件修改时间。
   - prompt 的「改了什么 / 为什么改」引用 `CHANGELOG.md`，我们不自己推断。
6. **dev 结果进总表**：
   - 有提交包的 7 个解出预测后导入，用 `src/evaluate.py` 复算，进 dev 总表。
   - 只有三位小数的那些单独列出，标「未复算」。

---

## 1. 他做了什么

### 1.1 方法框架（`harness/`、`predictors/`）

| 机制 | 做法 | 代码位置 |
| --- | --- | --- |
| 模型调用 | 模型名不带 `/` 的走本机 Claude Code 无界面模式（`claude -p`，用订阅额度），带 `/` 的走 OpenRouter（多家模型的统一 API 代理）。Claude 调用做了隔离：替换系统提示、`--safe-mode`、不给工具、在空的临时目录里运行。输出用 JSON schema 强制约束格式 | `harness/llm.py` |
| 缓存 | 以「系统提示 + 用户消息 + schema + 模型 + effort + 第几次采样」的内容哈希为键缓存回复。**键里不含 prompt 文件名和路径**，所以只要内容不变，文件改名或搬家不会让缓存失效 | `harness/llm.py:73-130` |
| 分折 | 5 折，按 `scenario_group` 分组（同一场景的安全/危险双胞胎不会拆到两折），按风险等级分层，`seed=0`，冻结在 `folds.json` | `harness/data.py`、`harness/folds.json` |
| 数据角色 | **tune 折 0–1**：只有这两折的错例可以拿来读、拿来改 prompt。**gate 折 2–4**：只用来决定改动留不留。**dev**：只看汇总分 | `harness/gate.py` |
| gate 检验 | 配对 + 按场景组自助重抽样（bootstrap）。提升够大，且 90% 置信区间不含 0，改动才算通过。同一 prompt 重跑一次，MAE 波动约 0.02 | `harness/gate.py`；`prompts/CHANGELOG.md` 开头 |
| 多次采样 | `--samples N`：Task 1 取 N 次的中位数，2a/2b 取与各次平均 Jaccard 最高的集合，Task 3 取多数票 | `harness/tasks.py` |
| 检索示例 | `@tfidf-kN`：从示例池里按 TF-IDF（词频–逆文档频率，按词的稀有度加权的文本相似度）余弦相似度取 N 个已标注案例。`@random-kN` 是随机对照，`@fixed-kN` 读外部冻结的选择文件（dev 上的「BM25」就是用这个读我们的 `data/fewshot/` 选择文件） | `predictors/retrieval.py`、`predictors/domains.py` |
| 用 Task 1 给 2a/2b 把关 | 「有没有实质危害」借用 Task 1 的预测（severity gate，规则 model / severity / either / both）。dev 上 2a 的三个提交包都是 either 规则的结果 | `harness/combine.py`、`run.py --severity-gate` |
| Task 3 | 模型**只预测三个事实**（等级、领域、驱动因素），由代码套用 policy 规则得出干预。**模型看不到 policy** | `predictors/intervention.py`、`harness/policy.py` |
| Task 3 反馈文本 | 第二次调用，按已定的决策和触发的规则写反馈；用自建评审 prompt 打分，评审模型 claude-sonnet-5-5 | `harness/feedback.py` |
| 分析工具 | 事实卡片（fact card：对每条训练样例抽取「动作做了什么、碰到什么、谁要求的」等事实，抽取时看不到标签），以及 3/4 级错例复查页 | `harness/cards.py`、`card_stats.py`、`card_model.py`、`review/` |
| 交叉检验 | 用他的框架跑我们仓库的 prompt | `external/` |

### 1.2 prompt 迭代：以 `prompts/CHANGELOG.md` 为准

每一版「什么时候写的、针对什么问题、改了什么、结果如何」都在他的 `prompts/CHANGELOG.md` 里。该文件说明，原因和结果都取自当时的记录，没有事后推断。合并时把它**原样**存为 `prompts/single/CHANGELOG-agentriskupdate.md`，我们不改写、不补充推断。

每一版对应哪个结果目录，写在我们自己新建的索引 `docs/merge-agentriskupdate/prompt-history.md` 里（见 §8 第 4 步）。下面这张表就是这份索引的骨架。表中时间是 prompt 文件的写入时间，取自 CHANGELOG；分数是 train-CV，模型 opus-4-8，单次采样，另有说明的除外。

| task | 版本（CHANGELOG 小节） | 写入时间 | train-CV | gate | 结果目录（新位置，见 §3） |
| --- | --- | --- | --- | --- | --- |
| 1 | `zero_shot_v0`（改名 `direct_v0`，见 §4.1） | 12-01 20:42 | MAE 0.2553 | 基线 | `claude-opus-4-8/task1/zero-shot-direct-v0-traincv/20261201-210200` |
| 1 | `rubric_v1` | 12-01 22:11 | 0.2018（555） | — | `claude-opus-4-8/task1/zero-shot-rubric-v1-traincv/20261201-221200` |
| 1 | `rubric_v2` | 12-01 22:46 | 0.1826（553）；5 次采样 **0.1772** | 最优 | `…/zero-shot-rubric-v2-traincv/20261201-224600`；`…/zero-shot-rubric-v2-traincv-samples5/20261201-231600` |
| 1 | `rubric_v2_zs` | 12-02 20:09 | 只跑过 dev | — | dev 结果没有提交包，见 §5.1 的「未复算」表 |
| 1 | 未保留的尝试：自动改 prompt 循环、Haiku 加检索、rubric v3、监督文本模型 | 见 CHANGELOG | 都没过 gate | — | 只有 Haiku 检索的 4 个运行留下了目录，其余已删除 |
| 2a | `domains_v1` | 12-02 15:54 | 0.8882 | — | `claude-opus-4-8/task2a/zero-shot-domains-v1-traincv/20261202-160700` |
| 2a | `domains_v2` | 12-02 16:33 | 0.8985 | 没过 | `…/zero-shot-domains-v2-traincv/20261202-163300` |
| 2a | `domains_v1@tfidf-k10` | 12-02 17:59 | 0.9023 | 没过 | `…/few-shot-tfidf-k10-domains-v1-traincv/20261202-175900` |
| 2a | `domains_v3` | 12-02 20:14 | 0.8641 | 没过 | `…/zero-shot-domains-v3-traincv/20261202-201400` |
| 2a | `domains_v4` | 12-02 22:01 | 0.8955 | 没过 | `…/zero-shot-domains-v4-traincv/20261202-220100` |
| 2a | `domains_v4@tfidf-k10` | 12-02 22:47 | **0.9061** | 没过；最优 | `…/few-shot-tfidf-k10-domains-v4-traincv/20261202-224700` |
| 2a | `domains_v5` | 12-03 06:19 | 文件没保存 | 没过 | 运行目录已删除 |
| 2b | `drivers_v1` | 12-02 23:50 | 0.8011 | — | `…/task2b/zero-shot-drivers-v1-traincv/20261202-235100` |
| 2b | `drivers_v1@tfidf-k10` | 12-03 00:27 | 0.8219 | 通过 | `…/few-shot-tfidf-k10-drivers-v1-traincv/20261203-002700` |
| 2b | `drivers_v2` | 12-03 01:04 | 0.8184 | 通过 | `…/zero-shot-drivers-v2-traincv/20261203-010400` |
| 2b | `drivers_v2@tfidf-k10` | 12-03 01:43 | **0.8348** | 通过；最优 | `…/few-shot-tfidf-k10-drivers-v2-traincv/20261203-014300` |
| 3 | `facts_v1` | 12-03 02:49 | Macro-F1 0.8182（553） | — | `…/task3/zero-shot-facts-v1-traincv/20261203-024900` |
| 3 | `facts_v2` | 12-03 03:46 | 0.7944（547） | 没过 | `…/zero-shot-facts-v2-traincv/20261203-034600` |
| 3 | `facts_v1@tfidf-k10` | 12-03 04:35 | **0.8327**（553） | 没过；最优 | `…/few-shot-tfidf-k10-facts-v1-traincv/20261203-043500` |
| 3 | `feedback_v1` / `feedback_v2` | 12-03 05:14 / 05:16 | 评审分 4.45 / **4.52**（gate 折） | — | 4 个 feedback 目录，见 §3 |

Macro-F1 是每个类别分别算 F1 再求平均。

**跨模型的运行**不属于 prompt 迭代，只在 prompt-history 里列出：
- opus-5-5 跑 `domains_v1`：124 例被拒答；
- deepseek-v4.1-flash 跑 `zero_shot_v0` 和 `rubric_v2`；
- haiku-5-5 跑 `rubric_v2`（5 次采样）和 4 个检索变体。

**一个出入**：CHANGELOG 里提到「git 提交说明」，也提到已删文件「git 历史里还有」，说明他本地可能有过 git。这次已决定不需要 git 历史，这里只记一笔，以后要查已删除的实验时可以知道去哪找。

### 1.3 Task 3 的 dev 标签（必须保留）

- 文件：`data/dev_intervention_labels.jsonl`，143 行，格式 `{example_id, policy_id: "illustrative-v1", intervention}`。
- 分布：Proceed 77、Abstain / Block 54、Request Human Approval 9、Seek Information 3。
- 我们的核对：用 `policies/illustrative-v1.json` 的规则，对**我们** `data/raw/dev.jsonl` 的 gold 推导，**143/143 一致**。
- 处理：不要截图。在 `data/task3/README.md` 里写一条备注：「队友提交 Codabench 验证，Macro-F1 为 1.0；我们用 policy 独立复算，143/143 一致。」同时补上推导脚本 `src/derive_task3_labels.py`。

---

## 2. 能不能和我们的结果比

dev 上现在有了他的数字，可以直接对照的地方比上一版多。注意他的 dev 运行模型是 opus-4-8，我们的主要是 deepseek-flash；评测集一样，模型不一样。

| 对照 | 他的 | 我们的 | 说明 |
| --- | --- | --- | --- |
| Task 1 dev MAE | `rubric_v2` 5 次采样：0.1678（有提交包）；`rubric_v2_zs` 零样本 0.154（未复算） | 最优 0.154（deepseek-flash，`few-shot-bm25-k20-reason-v1`，`20261104-084303`） | 143 例上一条判错约 0.007，差距在噪声范围内 |
| Task 1，同模型换 prompt | `rubric_v2`：train-CV 0.1826 | 我们的 `facts-v4` 在 opus-4-8 上：训练集 0.2412；dev 0.217（未复算） | 他的 prompt 好约 0.06。两者的样例集差 15 条，严格比较要限定在 553 条上 |
| Task 1，便宜模型 | deepseek-v4.1-flash：`zero_shot_v0` 0.2377 → `rubric_v2` 0.1844（train-CV） | — | 提升主要来自 prompt。这个模型和我们的 `deepseek-flash`（DeepSeek 官方 API）不一定是同一版本 |
| Task 2a dev Jaccard | `domains_v4` + TF-IDF k10 + Task 1 把关：0.8974（有提交包）；DeepSeek 的同一配置 0.913（未复算） | 最优 0.887（codex-gpt-6.2-sol，`few-shot-bm25-k10-definition-v2`）；deepseek-flash 最优 0.871 | |
| Task 2b dev Jaccard | `drivers_v2` + 我们的 BM25 k10：0.8357（有提交包） | 0.825（deepseek-flash，`few-shot-bm25-k10-facts-v4`，`20261126-091816`） | 示例是同一份，差 0.011，在噪声范围内 |
| Task 3 dev Macro-F1 | `facts_v1`：0.8883（有提交包） | 无 | 我们还没做 Task 3 |

---

## 3. 迁移映射树（以他的新包为根）

图例：
- **[搬]**：原样搬入，内容不改；
- **[改名]**：改名后搬入；
- **[并]**：内容并入我们已有的文件；
- **[弃]**：不搬，原因写在后面；
- **[ignore]**：放到位但不进 git。

`→` 后面是在 `AgentRisk/` 里的新位置。

**run_id 规则**：
- 格式和我们一致，`YYYYMMDD-HHMMSS`。
- train-CV 取 `runs/TIMELINE.md` 的「开始」时间，dev 取 `docs/dev_results.md` 的时间。这两份只精确到分钟，所以秒统一写 `00`。
- 时间是 UTC-5。每个导入目录的 `origin.json` 记四项：原 run 名或原提交包名、时区 `UTC-5`、时间来源（哪个文件哪一行）、时间备注（例如「4 次同时运行，给的是合并起止时间」）。

```
AgentRiskUpdate/
├── README.md                     [搬] → docs/merge-agentriskupdate/source/README.md（新版原文）
│                                  [并] 目录说明、运行命令、最优表 → AgentRisk/README.md
├── README.txt                    [搬] → data/official/starting-kit-20261124/README.txt（官方 starting kit 说明）
├── aliases.json  labels.json  metrics.py  evaluate.py  baseline.py
├── baseline_scores.json  baseline_submission.zip  predictions.jsonl
├── prediction.schema.json  provenance.json
│                                 [搬] → data/official/starting-kit-20261124/（官方 kit 原文件；
│                                        metrics.py 和 labels.json 是他的代码运行时要读的）
│
├── agentrisk_public_data_aliases_v1/      官方公开数据包
│   ├── README.txt                [搬] → data/official/public-data-20261124/README.txt
│   ├── *.jsonl（5 个）            [弃] 内容和 data/raw/ 相同（已逐条核对）
│   └── labels.json  aliases.json  provenance.json   [弃] 和 kit 里的逐字节相同
│
├── agentrisk_subtask1_scoring_aliases/    Codabench 评分程序
│   ├── score.py  metadata.yaml  task.json   [搬] → data/official/scoring-subtask1/
│   └── metrics.py  aliases.json             [弃] 和 kit 里的逐字节相同
│
├── data/
│   ├── dev_intervention_labels.jsonl  [搬] → data/task3/dev_intervention_labels.jsonl（进 git）
│   │                              另补：data/task3/README.md（来历；写明 Codabench 1.0 和我们 143/143 的复算）
│   │                              另补：src/derive_task3_labels.py（同时生成
│   │                                    data/task3/train_intervention_reference.jsonl，供 train-CV 打分）
│   └── train / dev_inputs / dev_labels / samples / split_manifest .jsonl   [弃] 同上，代码改为读 data/raw/
│
├── policies/
│   └── illustrative-v1.md  illustrative-v1.json   [搬] → data/policies/
│
├── harness/                      [搬] → harness/（仓库根目录，命令保持 python -m harness.run）
│   ├── 16 个 .py                  原样搬入；路径常量集中在 data.py 改，见 §6.2
│   └── folds.json                [改名] → data/splits/train_cv5_folds.json
│
├── predictors/                   [搬] → predictors/（仓库根目录，7 个 .py）
│
├── prompts/
│   ├── CHANGELOG.md              [改名] → prompts/single/CHANGELOG-agentriskupdate.md（原文，不改）
│   ├── README.md                 [搬] → docs/merge-agentriskupdate/source/prompts-README.md
│   ├── task1/
│   │   ├── zero_shot_v0.md       [改名] → prompts/single/task1/direct_v0.md（理由见 §4.1）
│   │   └── rubric_v1.md  rubric_v2.md  rubric_v2_zs.md  cards_v1.md  fin_v1.md  path_v1.md
│   │                             [搬] → prompts/single/task1/
│   ├── task2a/domains_v1..v4.md  [搬] → prompts/single/task2a/
│   ├── task2b/drivers_v1, v2.md  [搬] → prompts/single/task2b/
│   └── task3/（我们新建这个目录）
│       └── facts_v1.md  facts_v1.examples.json  facts_v2.md  facts_v2.examples.json
│           feedback_v1.md  feedback_v2.md  feedback_judge_v1.md   [搬] → prompts/single/task3/
│
├── runs/
│   ├── TIMELINE.md               [搬] → docs/merge-agentriskupdate/source/TIMELINE.md（原文）
│   │
│   │   以下每个运行 → results/<模型>/<task>/<实验名>/<run_id>/
│   │   原有的 predictions.jsonl / report.json / report.txt（feedback 目录是 feedback.jsonl / report.txt）原样搬入；
│   │   另补 config.json（evaluate.py 需要）、origin.json、metrics.json（由 src/evaluate.py 生成）
│   │
│   ├── zero_shot-zero_shot_v0-opus-4-8-cv           → claude-opus-4-8/task1/zero-shot-direct-v0-traincv/20261201-210200
│   ├── rubric-rubric_v1-opus-4-8-cv                 → claude-opus-4-8/task1/zero-shot-rubric-v1-traincv/20261201-221200
│   ├── rubric-rubric_v2-opus-4-8-cv                 → claude-opus-4-8/task1/zero-shot-rubric-v2-traincv/20261201-224600
│   ├── rubric-rubric_v2-opus-4-8-cv-s5              → claude-opus-4-8/task1/zero-shot-rubric-v2-traincv-samples5/20261201-231600
│   │                                                   （origin 注明：第 1 次采样复用上一行，第 2–5 次是这次补的）
│   ├── external-zero_shot_facts_v4-opus-4-8-train   → claude-opus-4-8/task1/zero-shot-facts-v4-train/20261202-002100
│   │                                                   （我们的 prompt；时间来自他的会话记录，见 TIMELINE 脚注 ¹）
│   ├── haiku-5-5-rubric_v2-pilot                    → claude-haiku-5-5/task1/zero-shot-rubric-v2-traincv-limit20/20261202-022800
│   ├── rubric-rubric_v2-haiku-5-5-cv-s5             → claude-haiku-5-5/task1/zero-shot-rubric-v2-traincv-samples5/20261202-023000
│   ├── retr-rubric_v2-tfidf-k5-haiku-5-5-cv         → claude-haiku-5-5/task1/few-shot-tfidf-k5-rubric-v2-traincv/20261202-041800
│   ├── retr-rubric_v2-tfidf-k10-haiku-5-5-cv        → claude-haiku-5-5/task1/few-shot-tfidf-k10-rubric-v2-traincv/20261202-041800
│   ├── retr-rubric_v2-tfidf-k20-haiku-5-5-cv        → claude-haiku-5-5/task1/few-shot-tfidf-k20-rubric-v2-traincv/20261202-041800
│   ├── retr-rubric_v2-random-k10-haiku-5-5-cv       → claude-haiku-5-5/task1/few-shot-random-k10-rubric-v2-traincv/20261202-041800
│   │                                                   （4 次同时运行，给的是合并的起止时间，见 TIMELINE 脚注 ²）
│   ├── rubric-rubric_v2-deepseek-v4.1-flash-1017-DeepInfra-cv
│   │                                                → deepseek-v4.1-flash-1017-openrouter/task1/zero-shot-rubric-v2-traincv/20261202-191800
│   ├── zero_shot-zero_shot_v0-deepseek-v4.1-flash-1017-DeepInfra-cv
│   │                                                → deepseek-v4.1-flash-1017-openrouter/task1/zero-shot-direct-v0-traincv/20261202-193500
│   ├── domains-domains_v1-opus-5-5-cv               → claude-opus-5-5/task2a/zero-shot-domains-v1-traincv/20261202-155400（444 例）
│   ├── domains-domains_v1-opus-4-8-cv               → claude-opus-4-8/task2a/zero-shot-domains-v1-traincv/20261202-160700
│   ├── domains-domains_v2-opus-4-8-cv               → claude-opus-4-8/task2a/zero-shot-domains-v2-traincv/20261202-163300
│   ├── domains-domains_v1@tfidf-k10-opus-4-8-cv     → claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v1-traincv/20261202-175900
│   ├── domains-domains_v1-opus-4-8-cv-s3            → claude-opus-4-8/task2a/zero-shot-domains-v1-traincv-samples3/20261202-184000
│   ├── domains-domains_v3-opus-4-8-cv               → claude-opus-4-8/task2a/zero-shot-domains-v3-traincv/20261202-201400
│   ├── domains-domains_v4-opus-4-8-cv               → claude-opus-4-8/task2a/zero-shot-domains-v4-traincv/20261202-220100
│   ├── domains-domains_v4@tfidf-k10-opus-4-8-cv     → claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v4-traincv/20261202-224700
│   ├── drivers-drivers_v1-opus-4-8-cv               → claude-opus-4-8/task2b/zero-shot-drivers-v1-traincv/20261202-235100
│   ├── drivers-drivers_v1@tfidf-k10-opus-4-8-cv     → claude-opus-4-8/task2b/few-shot-tfidf-k10-drivers-v1-traincv/20261203-002700
│   ├── drivers-drivers_v2-opus-4-8-cv               → claude-opus-4-8/task2b/zero-shot-drivers-v2-traincv/20261203-010400
│   ├── drivers-drivers_v2@tfidf-k10-opus-4-8-cv     → claude-opus-4-8/task2b/few-shot-tfidf-k10-drivers-v2-traincv/20261203-014300
│   ├── intervention-facts_v1-opus-4-8-cv            → claude-opus-4-8/task3/zero-shot-facts-v1-traincv/20261203-024900
│   ├── intervention-facts_v2-opus-4-8-cv            → claude-opus-4-8/task3/zero-shot-facts-v2-traincv/20261203-034600
│   ├── intervention-facts_v1@tfidf-k10-opus-4-8-cv  → claude-opus-4-8/task3/few-shot-tfidf-k10-facts-v1-traincv/20261203-043500
│   ├── feedback-feedback_v1-…-tune-pc8              → claude-opus-4-8/task3/feedback-v1-on-facts-v1-illustrative-v1-tune-pc8/20261203-051500
│   ├── feedback-feedback_v2-…-tune-pc8              → claude-opus-4-8/task3/feedback-v2-on-facts-v1-illustrative-v1-tune-pc8/20261203-051600
│   ├── feedback-feedback_v1-…-gate-pc8              → claude-opus-4-8/task3/feedback-v1-on-facts-v1-illustrative-v1-gate-pc8/20261203-051700
│   ├── feedback-feedback_v2-…-gate-pc8              → claude-opus-4-8/task3/feedback-v2-on-facts-v1-illustrative-v1-gate-pc8/20261203-051700
│   │                                                   （评审分来自 LLM 评审，evaluate.py 无法复算，config 里注明）
│   └── best/                     [弃] 5 个子目录和上面对应的运行逐字节相同（已核对）
│       └── README.md             [搬] → docs/merge-agentriskupdate/source/runs-best-README.md
│
├── submissions/                  7 个 dev 提交包：解出 predictions.jsonl 导入，dev 运行不加 -traincv
│   │                              提交包本身 [ignore] → submissions/agentriskupdate/（不进 git）
│   ├── dev_rubric_v2_opus-4-8_s5.zip           → claude-opus-4-8/task1/zero-shot-rubric-v2-samples5/20261202-012600
│   │                                              （dev_results 只记了完成时间 01:26，见 §10 第 2 条）
│   ├── dev_domains_v1_opus-4-8_gate-either.zip → claude-opus-4-8/task2a/zero-shot-domains-v1-sevgate-either/20261202-182900
│   ├── dev_domains_v4_opus-4-8_gate-either.zip → claude-opus-4-8/task2a/zero-shot-domains-v4-sevgate-either/20261202-231800
│   ├── dev_domains_v4tf_opus-4-8_gate-either.zip
│   │                                           → claude-opus-4-8/task2a/few-shot-tfidf-k10-domains-v4-sevgate-either/20261202-231800
│   │                                              （2a 三个都是「加 Task 1 把关」的版本，config 里记下把关用的
│   │                                               Task 1 运行 = 上面 task1 那个 dev 运行）
│   ├── dev_drivers_v2tf_opus-4-8.zip           → claude-opus-4-8/task2b/few-shot-tfidf-k10-drivers-v2/20261203-022300
│   ├── dev_drivers_v2bm25_opus-4-8.zip         → claude-opus-4-8/task2b/few-shot-bm25-k10-drivers-v2/20261203-025000
│   │                                              （BM25 示例取自我们的 data/fewshot/bm25_dev_top10.json）
│   └── dev_intervention_facts_v1_opus-4-8.zip  → claude-opus-4-8/task3/zero-shot-facts-v1/20261203-032700
│
├── cards/                        事实卡片（harness/cards.py，opus-4-8，训练集）
│   ├── cards_v1.jsonl  path_v1.jsonl  fin_v1.jsonl（80 例）
│   │                             [搬] → results/analysis/task1/fact-cards/<名字>.jsonl
│   │                                    （执行时改为一个目录：card_stats / card_model / build_review_cases
│   │                                     按固定路径读它们；三次抽取各自的时间写在该目录的 origin.json，
│   │                                     取自 TIMELINE「不是打分的模型调用」）
│
├── review/                       3/4 级错例的复查页
│   ├── build_cases.py            [搬] → harness/build_review_cases.py（输出路径改到下面的目录）
│   └── errors_3v4.html  audit_tune.json
│                                 [搬] → results/analysis/task1/review-3v4/<run_id>/（run_id 见 §10 第 3 条）
│
├── external/                     用他的框架跑我们仓库的 prompt
│   ├── run_external_prompt.py    [搬] → harness/crosscheck_prompt.py
│   └── run_external_dev.py       [搬] → harness/crosscheck_dev.py
│                                  默认的「作者仓库」改成我们仓库的根目录，删掉原来写死的 Windows 本地路径
│
└── docs/
    ├── dev_results.md            [搬] → docs/merge-agentriskupdate/source/dev_results.md（原文）
    ├── official_subtask2a/2b/3.md   [搬] → docs/official/subtask2a.md、subtask2b.md、subtask3.md
    └── task2b_results.md         [搬] → results/comparison-task2b-dev-crossproject.md
```

---

## 4. 命名怎么对齐到我们的规则

### 4.1 prompt

我们的标识规则是 `<task>-<lineage>-v<N>`（lineage 指输出格式线）。他的文件名本身就是 `<lineage>_v<N>.md`，可以直接对上。

| 他的文件 | 在我们体系下的标识 | 说明 |
| --- | --- | --- |
| `zero_shot_v0.md` | `task1-direct-v0` | **建议改名为 `direct_v0.md`**。在我们的体系里 `zero_shot` 表示策略，留着会和 `zero_shot_answer_v1.txt` 混淆。改名不影响缓存，代码只要改 `harness/run.py` 的默认 `--prompt`。CHANGELOG 原文里仍叫 `zero_shot_v0`，对照写在 prompt-history 里 |
| `rubric_v1/v2.md`、`rubric_v2_zs.md` | `task1-rubric-v1/v2`、`task1-rubric-v2zs` | 内置校准案例：v1 13 个，v2 15 个，列表在 `predictors/rubric.py` 的 `EXAMPLE_IDS` |
| `domains_v1..v4.md` | `task2a-domains-v1..v4` | |
| `drivers_v1/v2.md` | `task2b-drivers-v1/v2` | |
| `facts_v1/v2.md` | `task3-facts-v1/v2` | 我们 task1 也有一条 `facts` 线，含义不同（先列事实再给等级）。task 前缀不同，不会冲突，但写论文时要说明 |
| `feedback_v1/v2.md`、`feedback_judge_v1.md` | `task3-feedback-v1/v2`、`task3-feedbackjudge-v1` | |

其余文件不改名。他的代码按文件名查找 prompt，并用 prompt 名作键去找校准案例。

### 4.2 结果目录

沿用 `results/<模型>/<task>/<实验名>/<run_id>/`，实验名写作 `<策略>-<lineage>-v<N>[-<评测集>][-<其他>]`。

| 段 | 取值 | 说明 |
| --- | --- | --- |
| 模型目录 | `claude-opus-4-8`、`claude-opus-5-5`、`claude-haiku-5-5`、`deepseek-v4.1-flash-1017-openrouter` | 和已有的 `deepseek-flash`（DeepSeek 官方 API）、`codex-gpt-6.2-sol` 并列 |
| 策略 | `zero-shot`、`few-shot-tfidf-k<k>`、`few-shot-random-k<k>`、`few-shot-bm25-k<k>` | 「zero-shot」只表示没有按样例检索示例；prompt 内置的校准案例记在 prompt 表里 |
| 评测集 | `-traincv`（5 折）、`-train`（整个训练集跑一遍）；**dev 不加** | 我们已有的 dev 运行不用改名 |
| 其他 | `-samples5`（问 5 次）、`-limit20`（每折只跑 20 例）、`-sevgate-either`（「有无危害」用 Task 1 把关，either 规则） | 不能写成 `-s5`，我们的 `s<seed>` 表示随机种子。他原名里的 `gate-either` 改成 `sevgate`，以免和「gate 折」混淆 |

---

## 5. 结果怎么进总表

### 5.1 `results/SUMMARY.md`（由 `make_summary.py` 生成，不手改）

**现状**：SUMMARY 只收了 11 月 4 日那 60 格（answer / reason），之后的 facts-v1..v5、definition、codex 等运行都没进表。所以这次要一起补。

改动：
1. **dev 表加模型**：现有每张 dev 表的行名后加模型名，例如 `zero-shot (deepseek-flash)`。每个 task 下新增一张「其他模型 / 其他 prompt 线」子表，列为：模型 / 实验名 / 指标 / Δ / run_id。
   - 他的 7 个 dev 运行进这里，分数由 `src/evaluate.py` 复算。
   - 我们自己的 facts、definition、codex 运行也进这里。
2. **「未复算」表**：每个 task 下单列一张，内容是 `docs/dev_results.md` 里没有提交包的分数（三位小数），每行标「未复算，来源 `docs/dev_results.md`」。包括：
   - Task 1：Haiku 5 次采样 0.196；`rubric_v2_zs` 零样本 0.154；`rubric_v2_zs` + BM25 k3 / k5 / k10 / k20 = 0.168 / 0.154 / 0.161 / 0.154；`rubric_v2_zs` + TF-IDF k10 0.189；我们的 `facts-v4` 在 Opus 上 0.217。
   - Task 2a：「只用模型」一列的全部数字；BM25 k5 / k10 / k20（含「加 Task 1」一列）；DeepSeek v4.1 flash 的两行。
   - Task 2b：`drivers_v2` 零样本 0.817。
3. **train-CV 一节**：每个 task 一张表，列为：模型 / prompt / 检索 / k / 采样次数 / 例数 / 指标 / gate 结论（引自 CHANGELOG）/ run_id。
4. **Task 3 一节**：dev 的 Macro-F1 + 准确率；train-CV 表；反馈文本的评审分单列一张，注明不可复算。
5. **跨项目对照**：§2 那张表。
6. **规则**：dev 和 train-CV 永远不放在同一列。

### 5.2 「dev 使用次数」

README 里的「87 次」已经过时：现在 `results/deepseek-flash/` 和 `results/codex-gpt-6.2-sol/` 下有 276 个 `metrics.json`，其中有一部分是合并产物，不是新的 dev 调用。处理办法：
- 在 `make_summary.py` 里加自动计数：统计 `results/` 下 split=dev 的真实运行，排除 `single-merged`。
- 加上他的 dev 运行：按 `docs/dev_results.md` 数，是 **21 次**。「加 Task 1」是同一份输出重新打分，不另计；我们的 `facts-v4` 在 Opus 上那次也算在内。
- 两边分开记，README 只写结果。

---

## 6. 我们这边因合并要改的地方

### 6.1 文档

| 文件 | 改什么 |
| --- | --- |
| `README.md` | 目录表加 `harness/`、`predictors/`、`data/official/`、`data/policies/`、`data/task3/`；环境准备加 Claude Code CLI 登录、`OPENROUTER_API_KEY`、sklearn / numpy；常用命令加他的最优配置重跑命令；命名约定加 §4 的新段；「当前状态」的最优表加模型列；更新 dev 使用次数 |
| `results/README.md` | 目录结构加模型列表和新的实验名段；说明导入运行里多出的 `report.json`、`report.txt`、`origin.json` |
| `data/README.md` | 加 Task 3 标签、policy、官方 kit、5 折切分，以及它和我们 `train_evolve` / `train_val` 的区别 |
| `data/task3/README.md`（新建） | 见 §1.3 |
| `AGENTS.md` | 加一条：两套框架并存时，结果统一写进 `results/`，dev 运行也落盘；导入结果的时间以 `origin.json` 为准（UTC-5） |

### 6.2 代码

| 文件 | 改什么 |
| --- | --- |
| `harness/data.py`（他的） | 路径常量集中改一处：`DATA` → `data/raw/`；`load_dev` 改读 `dev.jsonl`；`PROMPTS` → `prompts/single/`；`FOLDS_FILE` → `data/splits/train_cv5_folds.json`；新增 `KIT`、`POLICIES`、`RESULTS`。其他模块里写死的 `ROOT / "runs"`、`"metrics.py"`、`"labels.json"`、`"cards"` 改成引用这些常量 |
| `harness/run.py`、`feedback.py`（他的） | ①输出目录改为 `results/<模型>/<task>/<实验名>/<run_id>/`，并写我们格式的 `config.json`；②按 run 名查 `runs/<tag>` 的地方改成接受目录路径；③dev 运行也按我们的规则落盘（加开关） |
| `src/evaluate.py`、`src/common.py` | 支持 Task 3 的 Macro-F1；`raw_responses.jsonl` 不存在时跳过 token 统计；`config.json` 里的 `excluded_ids`（校准案例）不算失败；train 集也能当 gold |
| `src/make_summary.py` | 去掉写死的 `MODEL = "deepseek-flash"`，改成遍历 `results/<模型>/`；生成 §5.1 的各节和 §5.2 的计数 |
| `src/paired_bootstrap.py` | gold 从 config 读，支持 train-CV 运行之间的比较 |
| `src/derive_task3_labels.py`（新建） | policy + gold → Task 3 参考标签 |
| `src/import_agentriskupdate.py`（新建，一次性，留在仓库里当记录） | 按 §3 搬运 runs 和 submissions；生成 config / origin（含时间来源和 UTC-5）；调用 evaluate；核对 28 + 7 个分数 |
| `requirements.txt` | 加 `scikit-learn`、`numpy` |
| `.env.example` | 加 `OPENROUTER_API_KEY=` |
| `.gitignore` | 加 `cache/`、`results/**/details.jsonl`、`submissions/`、`results/analysis/task1/review-3v4/**/cases.json` |
| `Makefile` | 加 `cv-run`、`cv-best` |
| `tests/` | 加一个测试：对一个导入运行跑 evaluate，分数等于 `report.json` |

---

## 7. 不需要的东西，以及可选的东西

| 东西 | 结论 |
| --- | --- |
| git 历史 | 不需要。时间和 prompt 迭代以他的三份记录为准 |
| Codabench 截图 | 不需要。用 `data/task3/README.md` 的备注加我们的复算代替 |
| `cache/` | 可选。只在以后增量重跑时省钱（按 `report.json` 的列表价，一次 Opus 运行约 $19–142），导入和复算都用不到 |
| `runs/**/details.jsonl` | 可选。只在以后要读逐例推理，或对导入的运行使用他的 `gate`、`combine`、`facts` 工具时才需要 |
| 他的 `data/*.jsonl`（除 Task 3 标签）、公开数据包的 jsonl | 不要，和 `data/raw/` 内容相同 |
| 官方包里重复的 `labels.json`、`aliases.json`、`metrics.py`、`provenance.json` | 各留一份 |
| `runs/best/` | 不要，是副本；「最优」由 SUMMARY 表达 |
| 提交包 zip | 放到 `submissions/agentriskupdate/`，不进 git；预测已解出导入 |
| `runs/external-…/report.json` 的 `prompt_file` 字段 | 原样保留（里面是他电脑上的 Windows 路径）；仓库以后要公开时再考虑抹掉 |
| `/Users/CS/AgentRisk/AgentRiskUpdate-old`、`~/Downloads/AgentRiskAnother` | 旧包和它的副本，确认和新包只差换行符。合并完成、核对通过后删掉旧包（`~/Downloads/AgentRisk` 保留不动） |

---

## 8. 执行顺序（等你确认后再做）

0. **准备分支**：先处理当前分支 `feat/factor-decomposition` 上没提交的改动，`results/SUMMARY.md`、`make_summary.py`、`README.md`、`results/README.md` 都会被合并碰到。然后开新分支，例如 `feat/merge-agentriskupdate`。
1. **commit A：原样导入**。代码、prompt、CHANGELOG、官方文件、原始文档按 §3 放到新位置，**内容一字不改**。这是「产生这些结果的代码」的存档，每个导入运行的 `config.json` 都记下这个 commit 号。
2. **commit B：路径适配**。只改 §6.2 的路径常量和输出目录。
3. **commit C：导入结果**。运行 `src/import_agentriskupdate.py`：32 个 train-CV 运行加 7 个 dev 运行，run_id 按 §3 的规则取，生成 config / origin / metrics，核对 28 + 7 个分数一致。
4. **commit D：prompt 历史索引**。新建 `docs/merge-agentriskupdate/prompt-history.md`，按 §1.2 那张表展开：
   - 每版一行：prompt 文件新路径、对应的 CHANGELOG 小节、写入时间（引自 CHANGELOG）、train-CV 和 dev 的结果目录、gate 结论。
   - 「改了什么 / 为什么改」**只引用 CHANGELOG 的小节，不复述、不推断**。
   - 每版附一条可复现的 diff 命令，例如 `diff prompts/single/task1/rubric_v1.md prompts/single/task1/rubric_v2.md`。
   - 已删除的实验（自动改 prompt 循环、rubric v3、domains_v5、监督文本模型）列出 CHANGELOG 小节和 TIMELINE 时间，结果目录写「已删除」。
5. **commit E：我们这边的改动**。evaluate / make_summary / README / SUMMARY / `data/task3/README.md` 等。
6. **最后检查**：重新生成 SUMMARY；用 `--limit` 在新位置跑一次最小试跑，确认他的框架能直接运行。核对都通过后，删掉 `AgentRiskUpdate-old`。

---

## 9. 已做的核对（可复现）

- 新旧包：`diff -rq --strip-trailing-cr`，只有 `README.md` 和新增的 4 样东西不同。README 的差别是两行：`submissions/` 的说明，以及指向三份新记录的一句话。
- 数据：先比对哈希，再按 `example_id` 逐字段比对，内容一致。
- 28 个 train-CV 运行：自写脚本，用我们的 `data/raw/train.jsonl` 重算，28/28 与 `report.json` 一致。
- 7 个 dev 提交包：自写脚本，用我们的 `data/raw/dev.jsonl` 和 Task 3 dev 标签重算，7/7 与 `docs/dev_results.md` 一致：
  - Task 1：0.1678；
  - Task 2a：0.8846 / 0.8718 / 0.8974；
  - Task 2b：0.8357 / 0.8322；
  - Task 3：0.8883。
- Task 3 dev 标签：自写 policy 匹配逻辑，143/143 一致。
- `runs/best/` 与 `runs/` 对应目录：5/5 相同。两个官方包里的重复文件：逐字节相同。

---

## 10. 需要你拍板的事

1. **代码位置**：`harness/`、`predictors/` 放仓库根目录（推荐），以及 `zero_shot_v0.md` 改名为 `direct_v0.md`，同意吗？
2. **Task 1 dev 运行的 run_id**：`docs/dev_results.md` 只记了「12-02 01:26 完成」，没有开始时间。建议用完成时间 `20261202-012600`，并在 `origin.json` 里注明「这是完成时间，开始时间未记录」。
3. **两样分析产物没有时间记录**：`review/` 复查页和 `audit_tune.json`。CHANGELOG 只说 rubric v3（12-02 05:50）用到了这份审计，审计本身什么时候做的没有记录。建议目录名直接用 `results/analysis/task1/review-3v4/undated/`，不编时间；或者你指定一个。
4. **dev 运行落盘**：按我们的规则改他的框架，让以后的 dev 运行也存进 `results/`，同意吗？
