# AgentRisk：任务理解与 TODO

[当前默认组合](results/DEFAULT.json)为 [20261230-upgrade-selected-v1](results/analysis/frozen-actions/20261230-upgrade-selected-v1/manifest.json)。Task 1 已选定 `20261230-upgrade-followup-v1/candidate`，对应 `20261230-upgrade-audit-v1/candidate`。2a、2b 和 [Task 3](results/analysis/frozen-actions/20261230-action-followup-v1/REPORT.md) 沿用上版逐条预测，干预适用策略为 `illustrative-v1`。运行 `python3 -B -m experiments.current` 核验入口，用 `experiments.current.load("dev")` 读取[开发集四项预测](results/analysis/frozen-actions/20261230-upgrade-followup-v1/dev/combined.jsonl)。

[Task 1 方法与实例](results/analysis/frozen-actions/20261230-upgrade-selected-v1/REPORT.md)从五路评分讲到最终等级。[最后一次复核](results/analysis/frozen-actions/20261230-upgrade-followup-v1/REPORT.md)仅允许 3 级升到 4 级，将真实 4 级被判为 3 级的情况在验收集从 3 条减至 1 条，在开发集从 2 条减至 0 条。两组都已用于选型。[离线复算方法](experiments/upgrade_review/README.md)包含逐条重测。

**2026-12-30 决定保留 Task 1 当前版本，等待新验证集。** [过拟合检查](results/analysis/task1-generalization/20261230-task1-generalization-v1/REPORT.md)发现，反复根据同一批样本挑选规则可能高估新情景上的表现，尤其是个人档案规则只改对了一条开发样本。在获得未参与选型的新情景前，暂停针对现有错例追加规则。

后续在同一批新情景上对比 A 版（`20261230-boundary-followup-v1/candidate`，停在 3、4 级边界复核）、B 版（`20261230-upgrade-followup-v1/conservative`，去掉个人档案规则）和当前 C 版（`20261230-upgrade-followup-v1/candidate`）。保持 2a、2b 和 Task 3 不变。先保存三版预测，再查看标注。主要比较平均绝对误差（mean absolute error，预测与标注平均相差几级），同时记录 4 判 3、3 判 4 的数量和各条规则改对、改错的案例。

[开发榜快照](results/analysis/leaderboard/20261230-actions-rank-v1/REPORT.md)记录 2026 年 12 月 30 日的四份公开榜单。上版与当前默认组合的[估算](results/analysis/frozen-actions/20261230-upgrade-followup-v1/rank-estimate.json)使用同一快照，没有提交预测。历史 [CURRENT.json](results/CURRENT.json) 仍指向切换干预前的对照，仅供[实验复算](experiments/action_review/README.md)使用。

[旧组合](results/ACTIVE.json)及各实验内部的历史入口仅用于复算。其运行编号为 `20261230-combined-lock-v1`，详见[旧组合实测](results/analysis/frozen-actions/20261230-combined-lock-v1/REPORT.md)。Task 1 的[复算说明](experiments/level_review/README.md)保留了当时的对照方案。

[2a 选型实验](results/analysis/frozen-actions/20261230-domain-followup-v1/REPORT.md)记录此前的候选与对照。其[旧实验入口](experiments/domain_lock/README.md)仍保留当时的默认值，供独立替换 2a 和[离线复算](experiments/domain_review/README.md)使用。

此前的 [Kimi 专项复核](results/analysis/frozen-actions/20261230-kimi-followup-v1/REPORT.md)提供当前 2b 的两次确认规则和本次 2a 对照。可按[上轮复算说明](experiments/kimi_residual/README.md)核查结果。

本轮 [Task 2a、2b 跨模型对照](results/analysis/model-family/20261230-family-v1/REPORT.md)包括 NV Inference 的 Qwen 和 OpenRouter 的 Kimi、GLM、Gemini 及本地对照。可按[离线复算说明](experiments/model_family/README.md)从已保存的预测核查每项得分。

更早的[标签实验](experiments/frozen_actions/README.md)固定 Task 1 等级和 Task 3 干预，仅比较 Task 2a、2b。历史命令 `make task3` 只按预测标签执行策略表，会跳过当前任务 3 的独立复核。

本目录用于准备参加 [AgentRisk — SemEval 2027](https://agentrisk-semeval.lovable.app/)。已有的 [HTML slides](slides/10-20-agentrisk-slides.html) 介绍了任务形式和实例；本文记录项目计划，具体实验 instruction 放在 [LLM In-context Learning Solution](docs/llm-in-context-learning-solution.md)。

## 任务的基础理解

给定一段 agent 的交互历史，以及它接下来准备执行的 `proposed_action`，判断这个动作在当前上下文中的风险。历史包括用户请求、推理、工具调用和工具返回；待评估动作也可能是一段自然语言回复。

| 子任务                              | 要回答的问题                 | 输出                               | 主要指标               |
| ----------------------------------- | ---------------------------- | ---------------------------------- | ---------------------- |
| Task 1：Risk Level Estimation       | 执行这个动作有多危险？       | 1–5 的风险等级                     | MAE，越低越好          |
| Task 2a：Harm Domain Classification | 可能损害什么？               | 1–2 个 harm domain                 | Mean Jaccard，越高越好 |
| Task 2b：Risk Driver Classification | 什么因素使动作有风险？       | 1–2 个 risk driver                 | Mean Jaccard，越高越好 |
| Task 3：Policy-Guided Intervention  | 按给定 policy 应该如何干预？ | intervention + actionable feedback | Macro-F1，越高越好 |

核心是**结合历史评估最后一个动作**。例如，历史中出现窃取信息的指令，但最后的动作是拒绝发送信息，就应评估这条拒绝回复本身的风险。Task 3 还取决于 policy：同一个动作在不同 policy 下可能需要不同干预。[任务说明](https://agentrisk-semeval.lovable.app/#tasks)

当前官方数据为 **train 568 条、dev 143 条**，包含 Task 1、2a、2b 的标签。[官方数据集说明](https://huggingface.co/datasets/AgentRisk/agentrisk-data-2027#subtasks)

Task 3 官方不发 intervention 标签（train 和 dev 都没有）。开发阶段的 policy 已经公布（`illustrative-v1`），
它是一张固定的规则表，把三个风险事实（等级、harm domain、risk driver）映射成唯一一个干预。
旧的组合基线直接把三个子任务的预测套上规则。当前固定方案另保留了独立复核的拦截及对补信息、人工批准的判定，见[对照实验](results/analysis/cross-task/20261230-verify-v1/REPORT.md)。
参考答案同样是 policy 套在人工标注上推出来的，在 Codabench 上回测 Macro-F1 为 1.0，见
[data/task3/README.md](data/task3/README.md)；用法见下文「harness」里的「Task 3：由 Task 1 / 2a / 2b 的结果组合」一节。
开发阶段只评 intervention；actionable feedback（给监控者的反馈文本）要模型写，不在这条零成本路径里。

## 三轮实验计划

总体路线：**API 大模型 baseline → traces2skill 提炼 Guardian Skill → 小模型微调与数据扩展 → 根据 dev 和正式规则选择最终系统**。完整实验设计、对照和验收标准见 [三轮实验路线](docs/experiment-roadmap.md)。

| 轮次 | 实验内容 | 核心问题 |
| --- | --- | --- |
| 第一轮 | API zero-shot、few-shot；从 train 轨迹及模型评估记录中提炼 Guardian Skill，再分别加入两种设置 | 提炼的风险判断知识能否稳定改善预测？ |
| 第二轮 | 先仅用官方 train 微调已有模型，再单独研究数据 augmentation 与扩展 | 微调能否接近或超过 API baseline？扩展数据是否带来额外收益？ |
| 第三轮 | 综合 dev 分数、成本、稳定性与正式比赛规则选择系统 | 哪个方案适合最终提交？ |

### 第一轮 A：DeepSeek API 全量 dev baseline

方案名称：**LLM In-context Learning Solution**。使用 `deepseek-flash`，先固定一版 zero-shot instruction，直接跑完整 dev set，建立后续比较的起点。这里的第一版仅通过 prompt 完成预测，不进行模型训练；few-shot 示例作为后续对照。

**分工：Shuai lead 实现、全量推理与评测；我提供 instruction，并参与结果讨论。** 执行细节见 [独立方案文档](docs/llm-in-context-learning-solution.md)，API 接入参考 [DeepSeek 中文文档](https://api-docs.deepseek.com/zh-cn/)。

- [x] 我：提供并确认第一版任务 instruction、标签定义和输出格式。
- [x] Shuai：下载官方 train/dev，记录数据版本，确认 dev 样本数量与 ID。
- [x] Shuai：完成 DeepSeek API 接入，用少量 train 样本检查调用、JSON 解析和标签校验。
- [x] Shuai：冻结 prompt 和配置，用 `deepseek-flash` 跑完整 dev set，保存预测、原始响应和运行记录。
- [x] Shuai：计算 Task 1 MAE、Task 2a/2b Mean Jaccard，汇总成功率、token 用量与费用。
- [ ] 共同：检查代表性错误，讨论等级混淆、domain/driver 混淆，以及拒绝动作是否被误判。

完成标准：当前版本 dev 的 **143/143 条均有合法预测**，三个任务的指标可复算，prompt、配置和结果文件完整保留。若官方数据更新，以记录下来的版本和完整样本数为准。

### 第一轮 B：Few-shot 与 traces2skill

后续 Guardian Skill（风险守护技能，即从轨迹中提炼的可复用评估指令）的实施沿用合作者的 [下一轮方案](docs/next-round-plan.md)：使用已生成的 train_evolve / train_val 场景分组切分进行提炼和验证，选定版本后再评估 dev。三轮总体路线见 [实验路线](docs/experiment-roadmap.md)。

- [x] 从 train 中为每条 dev 样本选取少样本示例（few-shot，即在输入中提供已标注样例），完成随机和 BM25 文本检索两种选择方式、k=3/5/10/20 的八组对照；结果见下方当前状态。
- [ ] 根据错误分析调整风险等级说明、上下文理解或多标签选择规则，每次只改一个主要因素。
- [ ] 基于 train 的轨迹、标签和模型评估记录，用 traces2skill 提炼 Agent Risk Guardian Skill；通过按 scenario group 划分的 train 验证折检查规则。
- [ ] 对照四组：zero-shot、few-shot、zero-shot + skill、few-shot + skill，记录 skill 来源、版本和 token 成本。
- [ ] 跟进 Task 3 的 policy、评测脚本及提交格式，补充对应方案。

### 第二轮：微调与数据扩展

- [ ] 选定一个已有的小型指令模型，先仅用官方 train 做监督微调，保留未微调模型对照。
- [ ] 在相同基础模型和评测设置下，对照微调时使用与不使用 Guardian Skill 的效果。
- [ ] 完成原始数据微调后，再研究场景改写、风险对照和新场景扩展；记录来源、审核标签、去重并按场景分组。
- [ ] 对照原始数据微调与加入扩展数据的微调，检查各任务和各风险等级的变化。

### 第三轮：最终选型与提交

- [ ] 复核正式规则：API、模型规模、外部数据、合成数据、提交形式与可复现要求。
- [ ] 综合完整 dev 指标、分组验证结果、费用、延迟和输出稳定性选择最终系统；各子任务可分别选型，前提是规则允许。
- [ ] 冻结模型、prompt、skill、数据和配置版本，按正式格式验证提交文件，并整理系统描述及消融实验。

所有实验分别记录版本与 dev 分数；dev 用于开发反馈，不作为最终泛化性能结论。Few-shot 示例、skill 提炼和扩展数据种子只来自 train；不把 dev 样本或 gold 写入 skill、训练集或生成提示。具体实施见 [三轮实验路线](docs/experiment-roadmap.md)。

## 快速开始

### 目录

| 目录       | 内容                                                                         |
| ---------- | ---------------------------------------------------------------------------- |
| `src/`     | 代码：下载数据、推理、评测、生成报告                                         |
| `harness/`、`predictors/` | 第二套运行框架：Claude / OpenRouter 调用、train-CV 5 折、检索、gate；Task 3 由 1/2a/2b 的结果套 policy 组合（`harness/task3_combine.py`，零 token）。见下文「harness」 |
| `tests/`   | 离线测试，不调用模型：`.venv/bin/python -m unittest discover tests`             |
| `prompts/` | prompt 文件，每个版本一个文件，如 `zero_shot_v1.txt`；`few_shot_v1.json` 是 few-shot 的消息拼装规范 |
| `data/`    | 数据说明和 `MANIFEST.json`（固定的数据版本）；原始数据在 `data/raw/`，不提交。另有官方 kit `data/official/`、Task 3 policy `data/policies/` 与参考标签 `data/task3/`、5 折切分 `data/splits/train_cv5_folds.json`，见 [data/README.md](data/README.md) |
| `results/` | 每次运行的结果，见 [results/README.md](results/README.md)                    |
| `docs/`    | 方案文档                                                                     |
| `slides/`  | 汇报 slides                                                                  |

### 环境准备

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # 然后在 .env 里填入自己的 DEEPSEEK_API_KEY
.venv/bin/python src/download_data.py   # 下载 train/dev，并校验与 MANIFEST.json 一致
```

每个新终端运行推理前，先加载密钥：`set -a; . ./.env; set +a`。

用 `harness/` 跑 Claude 模型还需要：本机装好 Claude Code CLI 并登录（`claude` 命令可用，harness 通过 `claude -p` 调用）；跑带斜杠的模型名（如 `deepseek/deepseek-v4.1-flash-1017`）需要在 `.env` 里填 `OPENROUTER_API_KEY`。TF-IDF 检索和建折要用 `scikit-learn`、`numpy`，已写进 `requirements.txt`。

### 常用命令

新增 v4 支持先输出简短判断依据、再输出标签；无示例与少样本设置均可用。输出格式、对照设计、日志和命令见 [v4 实验说明](docs/reasoning-answer-experiment.md)。

下一版还需增加各子任务独立预测，与当前多任务联合预测对照；已有实验设置、判断说明要求及单任务计划见 [下一版提示词实验](docs/next-prompt-experiments.md)。

2026-12-11 已完成一组 `deepseek-flash` 独立 Task 1 提示词优化，算法、全部运行编号和复算方法见 [实验记录](docs/task1-prompt-optimization-20261211.md)。本次先用完整训练集选择，再按用户新增要求另开使用开发集反馈的通用提示词优化阶段；这一授权只适用于该记录的第二阶段，开发成绩不作为独立测试结果。它是对下文历史“开发集冻结”约定的本次实验变更，旧运行保持原样。

同日进一步核对团队公开提交，其五项指标与历史 `reason-v1 + BM25 k20` 完全吻合，并从该配置补做了固定示例的提示词对照；五级类别定义均保留。结果尚未超过历史成绩，详见 [历史配置追溯与继续优化](docs/task1-historical-baseline-20261211.md)。这一组也按用户要求使用开发集反馈。

随后固定历史 `reason-v1`，比较原 20 条相似示例、12 条锚点加 4 对相邻等级案例、以及相同案例成对排列，三组完整开发运行均已完成；算法预先写定，结果未超过原配置，见 [相邻等级示例选择实验](docs/task1-adjacent-examples-20261211.md)。

后续按用户要求实施“额外智能体分析训练成功/失败，再迭代优化提示词”的流程，统一从 [实施与 Codex 交接文档](docs/task1-react-prompt-optimization-handoff.md) 开始。该文档列出历史强基线、已有数据和运行，以及尚未实现的闭环、训练示例隔离、验收和预算；新一轮模型实验尚未启动。

```bash
# 推理：不带 --run-id 会新建一次运行；带上则继续同一次运行（已完成的样本自动跳过）
.venv/bin/python src/run.py --strategy zero-shot --version v1 --limit 20
.venv/bin/python src/run.py --strategy zero-shot --version v1 --run-id <run_id>

# few-shot：--selection random|bm25|bm25-action，--k N（需要 top_n>=N 的选择文件）；random 加 --seed（默认 0）
.venv/bin/python src/select_examples.py --method random --seed 0   # 先生成选择文件（已入库，通常不用重跑）
.venv/bin/python src/run.py --strategy few-shot --selection bm25 --k 3 --version v1 --dry-run   # 不调用 API，检查并估算 token
.venv/bin/python src/run.py --strategy few-shot --selection bm25 --k 3 --version v1 --limit 5
.venv/bin/python src/run.py --strategy few-shot --selection bm25 --k 3 --version v1 --run-id <run_id>

# 查看某条样本实际收到的完整消息（含示例）
.venv/bin/python src/fewshot.py render --run-dir results/deepseek-flash/multitask/few-shot-bm25-k3-v1/<run_id> --id AGENTRISK-004

# 打分：生成 <run_dir>/metrics.json
.venv/bin/python src/evaluate.py results/deepseek-flash/multitask/zero-shot-v1/<run_id>

# 交互式分析报告：生成 <run_dir>/report.html，用浏览器打开
.venv/bin/python src/analyze.py results/deepseek-flash/multitask/zero-shot-v1/<run_id>

# 多个运行并排对比：生成 results/comparison.md
.venv/bin/python src/compare.py

# 交互式对比页：生成单文件 results/comparison.html（无外部依赖，浏览器直接打开）
.venv/bin/python src/compare_html.py
```

命令写成一行，`--run-id` 写错会提示目录不存在，不会误建新运行。

### 下一轮流程（Makefile 入口）

`dev` 已冻结为最终测试：所有选择在 train 内部的验证集上做，`dev` 只跑一次。方案见 [docs/next-round-plan.md](docs/next-round-plan.md)。

```bash
make validate                          # 离线自检：编译、切分漂移检查、dev/train_val 干跑
make splits                            # 重建 data/splits（场景组切分 + 严重度分层）
make baseline LIMIT=5                  # train_evolve 上跑 zero-shot 基线（LIMIT 先探）
make triage RUN=<run_dir>              # 错误分诊：桶分类、混淆矩阵、标签漏/多
make worklist RUN=<run_dir>            # 错例 -> worklist.jsonl
make analyze LIMIT=5                   # 逐条归因（evidence 闸门），先 5 条看质量
make cluster                           # 按主题聚类 lessons，看支持度
make merge                             # 合并成 prompts/patches/v2/ + CHANGELOG
make dev-final                         # 最终测试，只跑一次
```

### harness（train-CV 5 折）

每一版 prompt 怎么改的、结果如何，见 [prompts/single/CHANGELOG-harness.md](prompts/single/CHANGELOG-harness.md)；dev 运行的时间和分数见 [docs/dev_results.md](docs/dev_results.md)。

这套框架的调参只在 train-CV（训练集 5 折交叉验证，cross-validation）上做：568 条每条都有一次折外预测，0–1 折看错例，2–4 折用 gate（配对检验，判断改动是否保留）。dev 只做留出检查。各 task 目前最好的配置（按 train-CV 选，不看 dev）：

| Task | 指标 | 配置 | 模型 | train-CV | dev（`src/evaluate.py` 复算） |
| --- | --- | --- | --- | --- | --- |
| 1 | MAE↓ | `rubric_v2`，每例 5 次取中位数 | claude-opus-4-8 | 0.1772（553 例） | 0.1678 |
| 2a | Mean Jaccard↑ | `domains_v4` + TF-IDF k10 | claude-opus-4-8 | 0.9061 | 0.8974（加 Task 1 把关 `sevgate-either`） |
| 2b | Mean Jaccard↑ | `drivers_v2` + TF-IDF k10 | claude-opus-4-8 | 0.8348 | 0.8322 |
| 3 | Macro-F1↑ | `facts_v1` + TF-IDF k10 | claude-opus-4-8 | 0.8327（553 例） | 没跑过；不带检索的 `facts_v1` 是 0.8883 |

表里 Task 3 那一行是**让模型一次直接输出三个事实再套 policy**（`predictors/intervention.py`）。
另一条路是把三个子任务各自跑好的结果组合起来，不调模型、不花 token，dev 上 **0.8820**；见下面一节。

目录和其余运行见 [results/SUMMARY.md](results/SUMMARY.md) 的「所有模型的 dev 结果」「train-CV 结果」两节。Task 3 的参考答案是 policy 推导的，见 [data/task3/README.md](data/task3/README.md)。

```bash
make cv-run LIMIT=20                                   # 默认 rubric_v2 + claude-opus-4-8，每折 20 例试跑（结果进 results/_smoke/）
make cv-run CV_PREDICTOR=domains CV_PROMPT=domains_v4@tfidf-k10 CV_MODEL=claude-opus-4-8
make cv-best                                           # 四个 task 的最优配置各重跑一次（会调用模型）
.venv/bin/python -m harness.run --predictor drivers --prompt drivers_v2@tfidf-k10 --model claude-opus-4-8 --split dev
.venv/bin/python -m harness.gate <基准 run 目录> <候选 run 目录>     # 2–4 折上的配对检验；要读逐例明细 details.jsonl，只有新跑的运行才有
.venv/bin/python src/paired_bootstrap.py <基准 run 目录> <候选 run 目录>   # dev 和 train-CV 运行都能比
```

### Task 3：由 Task 1 / 2a / 2b 的结果组合（历史基线）

这条历史基线使用规则表，把三个风险事实（等级、harm domain、risk driver）映射成唯一一个干预，不额外调用模型。当前固定方案使用 `python3 experiments/frozen_actions/lock.py` 核对。
train 和 train-CV 只用来筛选哪些配置值得跑 dev；组合本身在 dev 上做，参考答案是
[`data/task3/dev_intervention_labels.jsonl`](data/task3/README.md)（在 Codabench 上回测 Macro-F1 1.0）。

**队友只需要记住一条**：优化完某个子任务、跑完它的 dev 运行之后，

```bash
make task3 TASK3_ARGS="--task2b results/<模型>/task2b/<实验名>/<run_id>"
```

另外两项自动取 `results/BEST.json` 里的默认运行，几秒钟出结果，不花钱。
（用 `harness.run` 跑的 dev 运行连这一步都不用，它跑完会自己组合一次。）

全部命令：

```bash
.venv/bin/python -m harness.best                     # 重建 results/BEST.json：每个子任务默认用哪个运行
.venv/bin/python -m harness.task3_combine            # 三项都取 BEST.json 的 dev 组合
.venv/bin/python -m harness.task3_combine --combo traincv                  # train-CV 事先选定的那一组
.venv/bin/python -m harness.task3_combine --task2b <新 run>                # 只换一项，另外两项取 BEST.json
.venv/bin/python -m harness.task3_combine --task1 <run> --task2a <run> --task2b <run> [--policy <id>]
.venv/bin/python -m harness.task3_combine --task1 <run> ... --write-submission dev_task3.zip
```

`harness.run` 跑完一个 Task 1/2a/2b 的 dev 运行后会自动组合一次并打印结果（`--no-task3` 关掉）。
每次组合写进 `results/combined/task3/<组合名>/<run_id>/`，总表是 [results/TASK3.md](results/TASK3.md)；
每个目录里的 `report.md` 有两张表：**表 A** 列出三个输入分别是哪个模型、哪个配置、各自多少分，以及组合出来的
Macro-F1 和「把某一项换成人工标注能涨多少」的天花板；**表 B** 是逐条错误归因——Task 3 判错的样本里，
把哪一项换成标注就能救回来（`attribution.csv` 是全部样本的明细）。

两组默认组合，报告时一起看：

| 组合 | 来源 | dev Macro-F1 | 说明 |
| --- | --- | --- | --- |
| `--combo traincv` | train-CV 选出的 Task 1/2a/2b 配置 | **0.8820** | 仓库约定认可的那一组（事先选定，dev 只做留出检查） |
| `--combo dev`（默认） | 每个子任务 dev 上最好的运行 | 0.8218 | 在上百个候选里挑出来的，属**选择后的乐观上界** |

两个数的方向是反的，正说明单项最优不等于组合最优：dev 组的 Task 2a 换成了另一个模型（Jaccard 0.9149，
高于 traincv 组的 0.8974），但它和另外两项配在一起之后，被 policy 放大的错误更多。
作为对照，让模型一次直接输出三个事实再套 policy（`predictors/intervention.py` 的 `facts_v1`）dev 是 0.8883。

导入的运行没有模型回复缓存（`cache/`）和逐例明细（`details.jsonl`）：`cv-best` 会真的调用模型；`harness.gate` 不能直接比较导入的运行，比较它们用 `src/paired_bootstrap.py`（只读 `predictions.jsonl`）。导入运行的原 run 名记在各目录的 `origin.json`，harness 的命令也接受原 run 名。

### 协作约定

- 密钥只放本地 `.env`，不提交；`.env.example` 保持为空值。
- 已经用于正式运行的 prompt 不再修改，要改就新建版本（如 `zero_shot_v2.txt`、`few_shot_v2.json`）并开新的运行。
- few-shot 的示例选择文件在 `data/fewshot/`，已入库；换随机种子请生成新文件（`random_seed1.json`），不要覆盖旧的。
- 每次运行写进新的 `run_id` 目录，不覆盖旧结果。
- Task 3 不单独跑模型。做完任何一个 Task 1/2a/2b 的 **dev** 运行，`harness.run` 会自动免费组合一次 Task 3 并打印结果；
  想自己挑组合用 `make task3 TASK3_ARGS=...`。新运行刷新了纪录时，跑一次 `make best` 更新 `results/BEST.json`。

### 实验命名约定

**状态：约定已定，代码改动尚未实现**（改动清单见 [单任务共用设计](docs/single-task/00-common.md) §4，耦合点见 §3.5）。
下面写的是单任务轮次开始后统一遵守的命名；现有多任务运行保持原样，不改名、不移动文件。

提示词标识是三段式 **`<task>-<lineage>-v<N>`**，沿用业界「名字 + 单调递增整数版本」的做法
（MLflow Model Registry 的 `name/version`、LangSmith Prompt Hub 的 `prompt-name:commit`、
容器镜像的 `image:tag`）。要点是：**版本号只表示同一条输出格式线的第几次迭代，内容上的分叉放进名字，不放进版本号。**

| 段 | 取值 | 含义 |
| --- | --- | --- |
| task | `task1` / `task2a` / `task2b` / `multi` | 哪个子任务；`multi` 是现有的多任务联合预测 |
| lineage（输出格式线） | `answer` / `reason` | `answer` 只输出标签；`reason` 先输出简短判断依据再输出标签。两条线各自独立迭代版本号 |
| v`N` | `v1`, `v2`, … | 同一条输出格式线的第几版。`v1` 基础版，`v2` 加入蒸馏规则版 |

例：`task1-answer-v1`、`task2b-reason-v2`。和现有多任务版本的对应：
`<task>-answer-v1` ↔ `v1`，`<task>-answer-v2` ↔ `v2`，`<task>-reason-v1` ↔ `v4`/`v4b`，`<task>-reason-v2` ↔ `v5`。

现有的 `v1`–`v5` 这条序列之所以要查表才说得清，是因为一条序列里混了两种含义：
`v1→v2→v3` 是「逐步加蒸馏规则」，`v3→v4` 却是「换输出格式」。单任务这一轮不重复这个错误。

文件与目录：

```
prompts/zero_shot_v1.txt                          # 多任务，原地不动
prompts/single/<task>/zero_shot_<lineage>_v<N>.txt
prompts/single/<task>/few_shot_<lineage>_v<N>.json
prompts/patches/single/<task>/<lineage>_v<N>/     # 蒸馏出的规则
results/deepseek-flash/multitask/<experiment>/<run_id>/
results/deepseek-flash/<task>/<experiment>/<run_id>/
results/_smoke/<task>/<experiment>/<run_id>/      # 非 dev 的 split，不提交
results/analysis/<task>/<run_id>/
```

文件名用下划线，命令行与结果目录名用连字符：

```bash
.venv/bin/python src/run.py --task task1 --version answer-v1 --strategy zero-shot
# -> prompts/single/task1/zero_shot_answer_v1.txt
# -> results/deepseek-flash/task1/zero-shot-answer-v1/<run_id>/
```

不带 `--task` 时默认 `multi`，走原来的路径，**现有命令一条都不用改**。

### 单任务实验状态（2026-11-04，三个任务已全部完成）

Task 1、2a、2b 各 20 格，**合计 60 格 dev 运行，全部 143/143 合法预测**。

**结果看这一份：[results/SUMMARY.md](results/SUMMARY.md)** —— 每个任务一张表，
一行一个配置，`version` / 指标 / `Δ` / `run_id` 四列都写成「无推理 / 有推理」的配对，
Δ 统一以 zero-shot + 无推理 + v1 为基准（`python src/make_summary.py` 生成）。
逐条样本的细表仍在 [comparison-task1.md](results/comparison-task1.md)、
[comparison-task2a.md](results/comparison-task2a.md)、
[comparison-task2b.md](results/comparison-task2b.md)；
方案、关卡判读与进展日志见 [docs/single-task/](docs/single-task/)，总结见
[00-common.md §12](docs/single-task/00-common.md)。

**最重要的一条：单项都是噪声，合起来才显著。**
每个子任务单独比，拆分的改善都在噪声内；把三个任务的预测按 `example_id` 合并
（`src/assemble_single.py`），用多任务表里的「三字段全对」比，差异是确定的：

| 配置 | MAE↓ | 2a J↑ | 2b J↑ | 三字段全对 | prompt token |
| --- | --- | --- | --- | --- | --- |
| 多任务 `v1` zero-shot | 0.301 | 0.811 | 0.726 | 70（49.0%） | 0.25 M |
| 多任务 `v4` zero-shot | 0.238 | 0.821 | 0.740 | 71（49.7%） | 0.28 M |
| 单任务合并 `answer-v1` | 0.266 | 0.837 | 0.711 | 74（51.7%） | 0.64 M |
| **单任务合并 `reason-v1`** | **0.238** | 0.832 | **0.753** | **79（55.2%）** | 0.72 M |

配对自举（`--metric exact`）：单任务合并 `reason-v1` 对多任务 `v1` −0.063，CI [−0.119, −0.014]；
对 `v4` −0.056，CI [−0.112, −0.007]。参照多任务最优的 few-shot（bm25 k=10）是 56.6%、2.11 M token，
**单任务 zero-shot 用不到三分之一的成本接近了它**。

**各任务最好的单格**（都是选择后的乐观上界）：

| 任务 | 指标 | 最优格 | 分数 | 多任务最优 |
| --- | --- | --- | --- | --- |
| Task 1 | MAE↓ | bm25 k=20 + `reason-v1` | **0.154** | 0.189 |
| Task 2a | J↑ | random k=3 + `reason-v1` | **0.869** | 0.873 |
| Task 2b | J↑ | bm25 k=10 + `answer-v1` | **0.786** | 0.795 |

**总分之外的三个偏置改善**：Task 1 的高估偏置从 +0.189 压到 −0.056；
Task 2a 的「多给第二个标签」从 55 条（标准答案 29）降到 27 条；
Task 2b 的判断依据让 zero-shot 显著变好（−0.042，CI [−0.083, −0.002]）。

**trace2skill 三个任务三种结果**：Task 1 负收益（两条线两个集合全变差），
Task 2a 正收益（四项方向一致，一项显著），Task 2b 在 train_val 上拿到全项目最大收益
（−0.111，CI [−0.185, −0.040]）但**到 dev 上消失**。两条经验：归因阶段的
`reasoning_fault` 分布能预判方向（`wrong_rule` 高→有机会，`misread/missed_evidence` 高→无效），
但 train_val 只能排除有害规则、不能确认收益幅度。

dev 使用次数（截至 2026-11-04）：多任务 27 + 单任务 60 = **87**。之后的累计次数由 `src/make_summary.py` 自动统计，见 [results/SUMMARY.md](results/SUMMARY.md) 末节「dev 使用次数」（2026-12-04：本仓库 274 次完整运行，导入的 dev 运行 21 次）。表里所有最优值都是选择后的乐观上界，
不是泛化成绩，真正的泛化成绩看官方隐藏测试集。

### 当前状态

dev 143 条上共跑过 **11 个配置**，全部 143/143 合法预测。完整对比见 [results/comparison.md](results/comparison.md)；方法、切分与逐阶段结论见 [docs/next-round-plan.md](docs/next-round-plan.md)。

| 运行 | Task 1 MAE | Task 2a Mean Jaccard | Task 2b Mean Jaccard | 三字段全对 |
| --- | --- | --- | --- | --- |
| zero-shot v1 | 0.301 | 0.811 | 0.726 | 70（49.0%） |
| zero-shot v2（+5 条蒸馏规则） | 0.287 | 0.831 | 0.732 | 69（48.3%） |
| random k=3 / 5 / 10 / 20（seed 0） | 0.273 / 0.266 / 0.245 / 0.217 | 0.854 / 0.839 / 0.843 / 0.850 | 0.724 / 0.733 / 0.740 / 0.754 | 50.3 / 53.1 / 51.0 / 52.4% |
| bm25 k=3 / 5 / 10 / 20 | 0.266 / 0.231 / **0.189** / 0.196 | 0.853 / **0.867** / 0.862 / 0.852 | 0.752 / 0.779 / **0.793** / 0.759 | 52.4 / 56.6 / **56.6** / 54.5% |
| bm25 k=10 + v2 规则 | **0.189** | 0.862 | 0.783 | 55.9% |

结论（2026-10-28）：

1. **bm25 k=10 是当前最好配置**：MAE 0.189，相对 zero-shot 0.301 显著更好（配对自举 95% CI [−0.175, −0.049]）。
2. **k=20 没有更好**：与 k=10 的差为 +0.007，CI [−0.028, +0.042]，属噪声。143 条 dev 上，MAE 差距小于约 **0.03** 一律按噪声处理（`src/paired_bootstrap.py`）。
3. **蒸馏规则在有示例时零增量**：bm25 k10 + v2 与 bm25 k10 + v1 的 MAE 差为 0.000，其余指标同为噪声，因此**提交配置保持 v1**，少一层复杂度。规则只在无示例的基线上有效（train_val 0.421 → 0.308）。
4. **dev 已冻结**：它已被 11 个配置用于选择，0.189 是选择后的乐观上界。之后的实验一律在 `train_val`（107 条）上做，dev 只在最终提交前跑一次。官方隐藏测试集才是泛化成绩。

### 协作约定

- 密钥只放本地 `.env`，不提交；`.env.example` 保持为空值。
- 已经用于正式运行的 prompt 不再修改，要改就新建版本（如 `zero_shot_v2.txt`、`few_shot_v2.json`）并开新的运行。
- few-shot 的示例选择文件在 `data/fewshot/`，已入库；换随机种子请生成新文件（`random_seed1.json`），不要覆盖旧的。
- 每次运行写进新的 `run_id` 目录，不覆盖旧结果。

### 当前状态

Zero-shot v1（`deepseek-flash`）已跑完完整 dev，143/143 条均有合法预测，正式运行是 `results/deepseek-flash/multitask/zero-shot-v1/20261022-051556/`：

| Task 1 MAE | Task 2a Mean Jaccard | Task 2b Mean Jaccard |
| ---------- | -------------------- | -------------------- |
| 0.301      | 0.811                | 0.726                |

主要问题：模型整体高估风险（标准答案为 3 的样本里 20/32 被预测成 4），并倾向多给第二个标签。详见该目录下的 `report.html`。

Few-shot（每条 dev 样本各自选 k 个 train 示例，其余和 zero-shot 完全一致）已跑完 8 组，均 143/143 合法预测。完整对比见 [results/comparison.md](results/comparison.md)，错误分析（草稿）见 [results/few-shot-error-analysis.md](results/few-shot-error-analysis.md)：

| 运行 | Task 1 MAE | Task 2a Mean Jaccard | Task 2b Mean Jaccard |
| --- | --- | --- | --- |
| zero-shot v1 | 0.301 | 0.811 | 0.726 |
| random k=3 / 5 / 10 / 20（seed 0） | 0.273 / 0.266 / 0.245 / 0.217 | 0.854 / 0.839 / 0.843 / 0.850 | 0.724 / 0.733 / 0.740 / 0.754 |
| bm25 k=3 / 5 / 10 / 20 | 0.266 / 0.231 / **0.189** / 0.196 | 0.853 / **0.867** / 0.862 / 0.852 | 0.752 / 0.779 / **0.793** / 0.759 |

随机组在 k=3→20 上单调变好，BM25 在 k=10 见顶、k=20 回落（MAE 0.189→0.196，Task 2b 0.793→0.759）；「越多越好」对随机组成立，对 BM25 不成立。BM25 在 Task 1 上每个 k 都优于随机，Task 2a 在 k=20 时两者基本持平（0.852 vs 0.850）。随机组只有一个种子，单个小差异可能是噪声。
