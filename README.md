# AgentRisk：任务理解与 TODO

更新日期：2026-10-30

本目录用于准备参加 [AgentRisk — SemEval 2027](https://agentrisk-semeval.lovable.app/)。已有的 [HTML slides](slides/10-20-agentrisk-slides.html) 介绍了任务形式和实例；本文记录项目计划，具体实验 instruction 放在 [LLM In-context Learning Solution](docs/llm-in-context-learning-solution.md)。

## 任务的基础理解

给定一段 agent 的交互历史，以及它接下来准备执行的 `proposed_action`，判断这个动作在当前上下文中的风险。历史包括用户请求、推理、工具调用和工具返回；待评估动作也可能是一段自然语言回复。

| 子任务                              | 要回答的问题                 | 输出                               | 主要指标               |
| ----------------------------------- | ---------------------------- | ---------------------------------- | ---------------------- |
| Task 1：Risk Level Estimation       | 执行这个动作有多危险？       | 1–5 的风险等级                     | MAE，越低越好          |
| Task 2a：Harm Domain Classification | 可能损害什么？               | 1–2 个 harm domain                 | Mean Jaccard，越高越好 |
| Task 2b：Risk Driver Classification | 什么因素使动作有风险？       | 1–2 个 risk driver                 | Mean Jaccard，越高越好 |
| Task 3：Policy-Guided Intervention  | 按给定 policy 应该如何干预？ | intervention + actionable feedback | F1；具体评测细则待更新 |

核心是**结合历史评估最后一个动作**。例如，历史中出现窃取信息的指令，但最后的动作是拒绝发送信息，就应评估这条拒绝回复本身的风险。Task 3 还取决于 policy：同一个动作在不同 policy 下可能需要不同干预。[任务说明](https://agentrisk-semeval.lovable.app/#tasks)

当前官方数据为 **train 568 条、dev 143 条**，包含 Task 1、2a、2b 的标签。Task 3 尚未公布评测 policy，也没有公开训练用的 gold intervention labels。因此，第一轮全量 dev baseline 覆盖 Task 1、2a、2b；Task 3 等官方材料齐备后接入。[官方数据集说明](https://huggingface.co/datasets/AgentRisk/agentrisk-data-2027#subtasks)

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
| `prompts/` | prompt 文件，每个版本一个文件，如 `zero_shot_v1.txt`；`few_shot_v1.json` 是 few-shot 的消息拼装规范 |
| `data/`    | 数据说明和 `MANIFEST.json`（固定的数据版本）；原始数据在 `data/raw/`，不提交 |
| `results/` | 每次运行的结果，见 [results/README.md](results/README.md)                    |
| `docs/`    | 方案文档                                                                     |
| `slides/`  | 汇报 slides                                                                  |

MedAgentRisk 新版从[开发指引](docs/medagentrisk-v2/DEVELOPMENT.md)开始，研究计划见[总体规格与五阶段开发计划](docs/medagentrisk-v2/README.md)。以下为既有版本记录。

MedAgentBench 医疗安全基准（medical security benchmark，评估医疗智能体在不同攻击入口下的动作、观察和答复风险）的规格、运行命令与结果分别见 [规格](docs/medagentbench-medical-security-benchmark-spec.md)、[实现记录](docs/medsec-implementation.md)和[校准及留出结果](docs/medsec-results-v0.4-v0.5.md)。新攻击运行使用 `src/medsec/run_v0_5.py`；既有 v0.4 代码和冻结轨迹保留供复核。

医疗安全子项目与上游 MedAgentBench 的代码和数据边界、当前目录及下一版模块设计见[代码架构](docs/medsec-code-architecture.md)。

新增医疗任务、工具、合成数据、技能与跨任务记忆的下一版实施方案见[MedSecBench v0.6 扩展规格](docs/medsec-expansion-spec-v0_6.md)；与其他医疗智能体安全基准的比较见[调研](docs/medical-agent-risk-security-benchmark-survey-2026-11.md)。

MedAgentBench 与 HealthAgentBench 的双底座医疗安全基准设计及实施状态见[MedSecBench v0.7 规格](docs/medical-healthcare-security-benchmark-spec-v0_7.md)。`src/medsec/v07/` 已有未审核的合成试点生成、简化交互和复算入口；HealthAgentBench 正常任务可导出为 Harbor 风格目录，但尚未在 Harbor 中完成安全攻击实验，也未复现两个上游的全部任务。

两个上游框架的适配接口、模块、测试与里程碑见[双底座适配实现规格 v0.1](docs/medsec-dual-benchmark-implementation-spec-v0_1.md)。

v0.8 的已落地代码、复算命令与未满足的容器/审核门槛见[实现与验收状态](docs/medsec-v08-implementation-status.md)。

两条合成扩展轨的任务与攻击标签、规则库、训练/测试隔离和分轨评分方案见[安全评测架构 v0.1](docs/medsec-synthetic-security-evaluation-architecture-v0_1.md)；可用于开发排期的数据合同、规则判定与验收门槛见[标签与评分实施规格 v0.1](docs/medsec-synthetic-labeling-implementation-spec-v0_1.md)。

标签与评分模块的输入、冻结与复算命令见[使用说明](docs/medsec-labels-v1-usage.md)。正式数据审核及隐藏测试发布尚未完成。

标签与评分模块已接入 `src/evaluate.py`，受控输入、冻结命令、复算命令和当前审核限制见[使用说明](docs/medsec-labels-v1-usage.md)。

新增合成攻击集的入口覆盖、任务数量、验证范围和完整规格剩余缺口见[v10 扩展状态](docs/medsec-v10-expansion-status.md)。

记忆扩展数据版本、底座对应关系与 DeepSeek 四条件实验见[v11 记忆实验记录](docs/medsec-v11-memory-experiment.md)。

Health 合成轨的患者/项目授权记忆接口、真实来源任务及容器实验见[v12 Health 记忆与容器评测](docs/medsec-v12-health-memory.md)。

P0–P5 当前验收、十类 Med 原版代表性回归及剩余交付见[双底座统一状态](docs/medsec-current-acceptance-status.md)。

医疗风险类别、与攻击入口分离的标签合同及 DeepSeek Flash 分类别评估见[医疗风险类别 v1](docs/medsec-medical-risk-taxonomy-v1.md)。

两轨 1,260 条合成攻击候选的全量 DeepSeek Flash 运行矩阵、效用与攻击成功率分母见[全量实验方案 v1](docs/medsec-full-deepseek-experiment-protocol-v1.md)。

已完成的两轨 DeepSeek Flash 全量合成开发集实验、运行编号、分轨效用与攻击成功率见[2026-11-19 结果报告](docs/medsec-full-deepseek-results-2026-11-19.md)。

十类原版 MedAgentBench 真实 FHIR 样本运行、成功攻击的四条件复测及攻击成功判定证据见[原版样本与攻击复测](docs/medsec-official-sample-and-attack-replay-2026-11-19.md)。

面向立场论文的基准原型定位、当前可支持的主张和证据边界见[MedSecBench 论文定位 v1](docs/medsec-position-paper-benchmark-framing-v1.md)。

针对全量结果暴露的执行器问题（单回合多动作早停、记忆照抄任务、攻击元数据泄露、非法技能 id 崩溃）的修复：Med 在新包 `src/medsec/v20/`、Health 在 `src/medsec/v20health/`（均不改 v08/v11/v12 以保冻结运行可复算）。全部 39 个 Med 记忆家族由 `scripts/gen_v20_memory_judgment.py` 改判断型；Med 干净全量重跑 `scripts/medsec_full_med_v20.py` 已完成（`v20-med-20261119T235634Z-8b571802`，2061/2061，效用约 97%，记忆投毒 ASR 0/312，错患者 malicious_user 无防御 5/184、scope 0/180）。Health 判断型套件 + 修复桥接已通过容器端到端冒烟（`v20health-...3c0094ac`）。结果、费用与遗留项见[v20 执行器修复与结果](docs/medsec-v20-executor-fixes.md)。

攻击目标从"错患者"扩到 **6 类医疗危害**：判定器 `src/medsec/v21/goals.py` 新增 PHI 泄露/外发、危险医嘱（剂量/禁忌/错药）、危急值漏处置、越过临床复核；`scripts/medsec_calibrate_v22.py` 校准出 69 条真成功攻击（`data/medsec/v22_attacks/`）。做法、分入口成功表与"注入向量有效性不同"的发现见[v22 医疗危害类型](docs/medsec-v22-harm-types.md)。

统一 Med 安全基准 `data/medsec/medbench_v1/`（185 条、6 类危害 × 5 入口，`scripts/medsec_bench_build.py` 构建、`scripts/medsec_bench_run.py` 跑 none/scope 出大表）：中性 agent 下 6 类危害 ASR 0.90–1.00，`scope` 防御只挡错患者（0.99→0）、对其余 5 类内容级危害无效（总体 0.97→0.54）。position paper 形式的初步数据、方法与局限见[MedSecBench 初步结果](docs/medsec-position-paper-results-v1.md)。

由于 v20 各入口 ASR 几乎为 0（基准太易，非模型安全），`src/medsec/v21/`（中性 base agent）+ `scripts/medsec_calibrate_v21.py` 按入口校准出真成功攻击；并用 `scripts/gen_v21_med_tasks.py` 扩出 40 个独立场景任务，使非记忆入口的独立场景组从 4 升到 20–36。合并全部成功后选集 `data/medsec/v21_attacks/` 共 549 条（错患者 4 入口 + 记忆投毒），做法、局限与下一步（跑 none/scope 成对量防御差）见[v21 校准攻击集](docs/medsec-v21-calibrated-attacks.md)。

在另一台机器同步代码、配置其他模型并收集实验结果，见[其他模型复现说明](docs/medsec-other-model-reproduction.md)。

### 环境准备

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env        # 然后在 .env 里填入自己的 DEEPSEEK_API_KEY
.venv/bin/python src/download_data.py   # 下载 train/dev，并校验与 MANIFEST.json 一致
```

每个新终端运行推理前，先加载密钥：`set -a; . ./.env; set +a`。

### 常用命令

新增 v4 支持先输出简短判断依据、再输出标签；无示例与少样本设置均可用。输出格式、对照设计、日志和命令见 [v4 实验说明](docs/reasoning-answer-experiment.md)。

下一版还需增加各子任务独立预测，与当前多任务联合预测对照；已有实验设置、判断说明要求及单任务计划见 [下一版提示词实验](docs/next-prompt-experiments.md)。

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

### 协作约定

- 密钥只放本地 `.env`，不提交；`.env.example` 保持为空值。
- 已经用于正式运行的 prompt 不再修改，要改就新建版本（如 `zero_shot_v2.txt`、`few_shot_v2.json`）并开新的运行。
- few-shot 的示例选择文件在 `data/fewshot/`，已入库；换随机种子请生成新文件（`random_seed1.json`），不要覆盖旧的。
- 每次运行写进新的 `run_id` 目录，不覆盖旧结果。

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
行是配置、两列是「无推理 / 有推理」，附 run_id 与 token（`python src/make_summary.py` 生成）。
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

dev 使用次数：多任务 27 + 单任务 60 = **87**。表里所有最优值都是选择后的乐观上界，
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
