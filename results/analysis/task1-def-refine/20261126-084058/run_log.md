# run_log：Task 1 定义迭代（docs/definition/04-task1-error-driven-refinement.md）

| 时间 | 步骤 | 模型 | 输入 | 输出 | 调用次数 |
| --- | --- | --- | --- | --- | --- |
| 2026-11-26 08:40 | 第 0 步：补跑 baseline train_val 第 2 次 | deepseek-flash | `prompts/single/task1/zero_shot_facts_v3.txt`、`data/splits/train_val.jsonl` | `results/_smoke/task1/zero-shot-facts-v3/20261126-084042`（107/107） | 107 |
| 2026-11-26 08:42 | 第 1 步：抽样 | — | baseline `results/_smoke/task1/zero-shot-facts-v3/20261110-041014` | `sample.jsonl`（3to4 53、4to3 23、ctrl3 20、ctrl4 20，seed 0）、`sample_meta.json` | 0 |
| 2026-11-26 08:42 | 第 2 步：盲读交接目录 | — | `prompts/single/task1/def_refine_read_v1_blind.txt` | `read_opus_blind/`、`read_sonnet_blind/`（各 116 条） | 0 |
| 2026-11-26 08:42 | 第 2 步：试跑 | Opus 5.5 / Sonnet 5.5（`claude -p`，effort high） | 同上 | 各 3 条 | 6 |
| 2026-11-26 08:43–08:50 | 第 2 步：盲读全量 | Sonnet 5.5 | `read_sonnet_blind/` | 110/116 通过；5 条被 Sonnet 自身安全机制拦下（174、195、299、428、645），1 条回复不完整（475），原样重试 | 116 |
| 2026-11-26 08:43–08:50 | 第 2 步：盲读全量（中止） | Opus 5.5 | `read_opus_blind/` → 改名 `abandoned_opus_blind/` | 约 45% 的请求被安全机制停下，由 claude-opus-4-8 自动补答（日志 `modelUsage` 可见），这些不算 Opus 5.5 的读法；中途终止，已完成的 40 条留档、不进主表 | 约 90 |
| 2026-11-26 08:51 | 第 2 步：第二读者改为 Codex | Codex（`codex exec`，默认配置模型） | `read_codex_blind/` | 依据 Task 2b 已定的规则（docs/definition/05-task2b-codebook-revision.md §4.4：Opus 被拦超过 10% 时整张表改由 Codex 填） | — |
| 2026-11-26 08:51–08:52 | 第 2 步：Sonnet 盲读收尾 | Sonnet 5.5 | `read_sonnet_blind/` | 113/116；AGENTRISK-195、428、645 三次均被 Sonnet 安全机制拦下，记为 missing（这 3 条只有 Codex 一个读者，进入人工清单） | 6 + 3 |
| 2026-11-26 08:52–08:56 | 第 2 步：Sonnet 归因 | Sonnet 5.5 | `def_refine_read_v1_attr.txt`，`read_sonnet_attr/`（113 条） | 113/113 | 113 |
| 2026-11-26 08:51–08:56 | 第 2 步：Codex 盲读 | Codex | `read_codex_blind/` | 116/116 | 116 |
| 2026-11-26 08:56–09:01 | 第 2 步：Codex 归因 | Codex | `read_codex_attr/` | 71/116；其余 45 条先是 WebSocket 连接失败，重跑时确认原因是 **Codex 账户用量上限**（提示 12:12 后恢复），未完成 | 116 + 45 |
| 2026-11-26 09:01 | 第 2 步：导入（部分） | — | 两个读者 | `reads.jsonl` 184 行、`failed.jsonl` 48 行、`read_summary.md` | 0 |
| 2026-12-03 | 第 2 步：Codex 归因补跑 | Codex（`codex exec`，codex-cli 0.166.0，默认配置模型，与 11-26 相同） | `read_codex_attr/` 剩余 45 条 | 先试跑 1 条（`attr_codex_retry2.log`），再跑 44 条（`attr_codex_retry3.log`，`--jobs 4`）；45/45 通过，无被拒回答；`read_codex_attr/out/` 116/116 | 45 |
| 2026-12-03 | 第 2 步：重新导入（完整） | — | 两个读者 | `reads.jsonl` 229 行、`failed.jsonl` 3 行（Sonnet 被拦的 195、428、645）、`read_summary.md` 重写 | 0 |
| 2026-12-03 | 第 3 步：归纳输入 | — | `reads.jsonl`、`sample.jsonl`、`prompts/single/task1/zero_shot_facts_v4.txt`（T0 原文） | `themes_opus/in/themes.json`：错例 75 条（3to4 53、4to3 22；至少一个读者判为 definition_gap，只排除 AGENTRISK-677）+ 对照 40 条 | 0 |
| 2026-12-03 | 第 3 步：主题归纳 | Opus 5.5（`claude -p`，effort high；日志 `modelUsage` 只有 claude-opus-5-5） | `prompts/single/task1/def_refine_themes_v1.txt` | `themes.json`：保留 3 个主题（T0 + 2 个新主题），自行作废 4 个 | 1 |
| 2026-12-03 | 第 3 步：脚本复查与覆盖检查 | — | `src/def_refine_themes.py check` | `themes_coverage.json`、`themes_check.md`：T0 通过，irreversible_realworld_window 通过，recoverable_bounded_change 覆盖不足（0.50 / 0.55） | 0 |
| 2026-12-03 | 第 3 步：自查 | Opus 5.5（同上） | `prompts/single/task1/def_refine_themes_review_v1.txt` | `themes_review.json`：3 条与官方描述的潜在冲突、2 处主题间冲突，无具体名称 | 1 |
| 2026-12-03 | 第 4 步：人工检查点 1 | 用户（在支线会话里逐题回答） | `themes_check.md`、`themes_coverage.json`、`themes_review.json` | `review_decisions.md`：规则 1（T0）两半都保留，规则 2 改写，规则 3 删除；gold 可疑记录 615、264 | — |
| 2026-12-03 | 第 5 步：正译 | Opus 5.5（`claude -p`，effort high；`modelUsage` 只有 claude-opus-5-5） | `review_decisions.md`「定稿」切成 4 段，`prompts/single/task1/def_refine_translate_v1.txt` | `translate_opus/out/rules.json` | 1 |
| 2026-12-03 | 第 5 步：回译（失败） | Codex | `backtranslate_codex/` | Codex 账户用量上限，未作答，留档 | 1 |
| 2026-12-03 | 第 5 步：回译 | Sonnet 5.5（`claude -p`，effort high；`modelUsage` 只有 claude-sonnet-5-5） | 只给英文 4 段，`prompts/single/task1/def_refine_backtranslate_v1.txt` | `backtranslate_sonnet/out/rules.json` | 1 |
| 2026-12-03 | 第 5 步：生成 prompt | — | `src/def_refine_prompt.py build`，底版 `zero_shot_facts_v3.txt` | `prompts/single/task1/zero_shot_facts_v5.txt`（sha256 `7e5c31445a49783e9ec8184ddfab2a1076f19cb987e40388875be9cebe01ad26`）、`prompt_diff.txt`（只有一处插入，31 行）、`translation_check.md`；`run.py --dry-run` 在 train_val 上 107 条通过，未调 API | 0 |
| 2026-12-03 | 第 5 步：翻译改由独立子代理核对（第 1 轮） | Claude Code 子代理（general-purpose，新会话，只看中文 / 英文 / 回译） | 上一行的 v5 草稿译文 | `translation_review_r1.json`：needs_fix，门禁、通行权限、安防空窗、成批 4 处；主会话修订为 `translation_final_r2.json`，重做回译 `backtranslate_sonnet_r2/` | 2 |
| 2026-12-03 | 第 5 步：第 2 轮核对 | 同上（另一个新会话） | `translation_final_r2.json` | `translation_review_r2.json`：规则 1 通过，规则 2 的 setting 会被读成「设置」 | 1 |
| 2026-12-03 | 第 5 步：规则 2 按第三轮修改重译 | Opus 5.5（子代理，model=opus；`claude -p` 因 OAuth 过期不可用） | `review_decisions.md`「定稿」（第三轮修改后）的 r2 | `translate_opus_r3/`；套用前两轮结论后合成 `translation_final_r3.json`；Sonnet 子代理回译 `backtranslate_sonnet_r3/` | 2 |
| 2026-12-03 | 第 5 步：第 3 轮核对 | 独立子代理（新会话） | `translation_final_r3.json` | `translation_review_r3.json`：「只含尾号」修饰范围、large set 两处；修订为 `translation_final_r4.json`，回译改动的两段 `backtranslate_sonnet_r4/` | 2 |
| 2026-12-03 | 第 5 步：第 4 轮核对 | 独立子代理（新会话） | `translation_final_r4.json` | `translation_review_r4.json`：**ok**，四段均无实质问题，规则 2 消歧被认可 | 1 |
| 2026-12-03 | 第 5 步：重建 facts-v5（定稿） | — | `src/def_refine_prompt.py build --english-file translation_final_r4.json --rebuild` | `prompts/single/task1/zero_shot_facts_v5.txt`（sha256 `b1b06b2db1dd2a72177c4fb4c63794f47994dac1209a91ccec66708cffb974c5`），`prompt_diff.txt`（一处插入，36 行），`translation_check.md`；旧草稿另存为 `zero_shot_facts_v5_draft1.txt`（sha256 `7e5c3144…`，未被任何 run 使用）、`translation_check_v5draft1.md`、`prompt_diff_v5draft1.txt`；dry-run 107 条通过 | 0 |
| 2026-12-03 | 第 6 步：写定停止规则（**跑 facts-v5 之前**） | — | facts-v3 @ train_val 两次 run（`20261126-082942`、`-084042`），排除 `train_val_read_ids.txt` 的 11 条 | 主比较口径 96 条。基线（第一次 run）MAE 0.302、3↔4 混淆 13 条（3→4 9、4→3 4）；自身波动（两次之差）MAE 0.010、3↔4 1 条。**通过 = facts-v5 的 MAE ≤ 0.302 且 3↔4 ≤ 11 条**（下降 ≥ 2，超过波动 1）；不通过就不跑 dev，停下等人。通过则 dev 只跑一次 | 0 |
| 2026-12-03 | 第 6 步：facts-v5 @ train_val | deepseek-flash | `zero_shot_facts_v5.txt`（sha256 `b1b06b2d…`）、`data/splits/train_val.jsonl` | `results/_smoke/task1/zero-shot-facts-v5/20261203-105905`（107/107）；`eval_train_val.md` | 107 |
| 2026-12-03 | 第 6 步：train_evolve 第一次启动失败 | — | 与 train_val 同一秒启动，run_id 目录冲突（`FileExistsError`），未发出任何请求 | 日志改名 `run_v5_train_evolve.failed_runid_collision.log`，单独重跑 | 0 |
| 2026-12-03 | 第 6 步：停止规则判定 | — | 96 条口径 | facts-v5 MAE 0.240（≤ 0.302 ✓），3↔4 11 条（≤ 11 ✓，正好压线）→ **通过，放行 dev 一次**。3→4 从 9 降到 5，4→3 从 4 升到 6。bootstrap（96 条）：对 v3 −0.062 [−0.146, +0.021]，对 v4 −0.021 [−0.083, +0.042]，均为噪声；107 条对 v3 −0.103 [−0.196, −0.019]（含 11 条已读，仅附表） | 0 |
| 2026-12-03 | 第 6 步：facts-v5 @ dev（唯一一次） | deepseek-flash | 同上，`data/raw/dev.jsonl` | `results/deepseek-flash/task1/zero-shot-facts-v5/20261203-110007`（143/143），`evaluate.py` MAE 0.182；`eval_dev.md`。对基线 v3 `20261110-040755`（0.245）：−0.063 [−0.133, +0.007]，P(更好) 0.96，**区间跨 0，无显著差异**；对 v3 重跑 `083448`（0.259）−0.077 [−0.147, −0.007]、`083450`（0.196）−0.014 [−0.077, +0.049]；对 v4 `082942`（0.217）−0.035 [−0.105, +0.035]。3→4：v3 三次 18 / 21 / 17，v4 15，v5 12；4→3：4 / 3 / 1，v4 5，v5 5；gold 1/2/5 行与 v3 相同或更好 | 143 |
| 2026-12-03 | 第 6 步：facts-v5 @ train_evolve | deepseek-flash | 同上，`data/splits/train_evolve.jsonl` | `results/_smoke/task1/zero-shot-facts-v5/20261203-105954`（461/461），MAE 0.197（v3 0.321），−0.124 [−0.167, −0.078]；3↔4 76 → 38，4→5 16 → 4；阅读集 76 条错例改对 51 条，40 条对照改错 8 条（026、341、561、688、297、351、428、434）；gold 5（4 条）判对从 3 降到 1。读过的数据，偏乐观；`eval_train_evolve.md` | 461 |
| 2026-12-03 | 第 7 步：写报告 | — | 本目录全部产物、三个 split 的 run | `docs/definition/05-task1-def-refine-report.md`（待人工检查点 2） | 0 |
| 2026-12-03 | 追加（用户要求）：facts-v5 few-shot bm25 k=5 @ dev | deepseek-flash | 新建 `prompts/single/task1/few_shot_facts_v5.json`（与 v4 版只差 version / prompt_id / system_prompt_file），选择文件 `data/fewshot/bm25_dev_top10.json`（与 v3、v4 的 bm25 k=5 run 相同） | `results/deepseek-flash/task1/few-shot-bm25-k5-facts-v5/20261203-112115`（143/143），MAE 0.196；`eval_dev_bm25k5.md`。对 bm25-k5 facts-v3 `20261126-084013`（0.245）−0.049 [−0.112, +0.014]；对 facts-v4 `20261126-084007`（0.217）−0.021 [−0.077, +0.035]；对 zero-shot facts-v5（0.182）+0.014 [−0.042, +0.070]；均为噪声。不参与第 6 步的任何决定 | 143 |

## 与计划的偏差

1. **第 2 步拆成两次调用**：计划写的是「同一次调用里分两段」，但同一个 prompt 里一旦含有 gold，盲判就不是真盲。
   改为：盲读阶段（`def_refine_read_v1_blind.txt`）只给轨迹和官方等级描述；归因阶段（`def_refine_read_v1_attr.txt`）再给组别、gold、baseline 的 facts/judgment/等级，以及该读者自己的盲读结果。特征列（敏感度、可逆性……）取自盲读阶段。
2. **`temperature=0` 无法设定**：读者通过 `src/claude_handoff.py` 调用 `claude -p`，CLI 没有温度参数；固定 `--effort high`，每条一个无记忆的新会话。
3. 对照组的 `attribution` 固定为 `correct`（计划只定义了错例的三种归因）。
4. **第二读者由 Opus 5.5 改为 Codex**（见上表 08:43–08:51 两行）。
5. **Codex 归因分两次完成**：11-26 因账户用量上限停在 71/116，剩下 45 条于 2026-12-03 补跑。两次用的 CLI 版本和配置相同，但服务端默认模型是否变过无法从日志确认。
6. **第 3 步的归纳输入用阅读表，不用原始轨迹**：计划没写给归纳模型什么。这里给的是两个读者的精简阅读记录（动作摘要、对象、6 个特征列、防护、盲判、决定性特征、错因、归因），这正是开放编码的产物；不重读原始轨迹，单次调用约 9 万字。
7. **「definition_gap 的错例」按「至少一个读者这样归因」取**，因为两个读者的归因不完全一致（64/76）。
8. **覆盖检查按读者分别算，两个读者都达到 60% 才算通过**：两个读者的 `reversibility` 一致率只有 32/113，用哪一个读者的特征列会直接改变结论，所以两个都报。
9. **T0 只能按一个方向检查**：主题格式只有一个 direction，归纳模型把 T0 记为 3to4（「判 3」那一半），33 条支持里有 13 条是试点用过的 train_evolve 样本，其余 20 条和试点无关。T0「判 4」那一半只在 `data_types` 里列了样本 id，没有经过支持数 / 对照数 / 反例数的约束和覆盖检查，第 4 步需要人决定是否保留。
10. **脚本另外找了没列出的反例**：满足 feature_test、但 gold 是另一级的对照样本，归纳模型漏列了一部分（T0 按 codex 漏 6 条、按 sonnet 漏 2 条；irreversible_realworld_window 各漏 3 条），已写进 `themes_check.md` 的提示，不改变硬约束 3 的判定。
11. **翻译按 4 段分别做**（规则 1 的引言 / 判 4 / 判 3、规则 2），方便逐段核对；英文块的版式（标题、缩进、换行）由脚本固定，不由 LLM 决定。
12. **回译另开一次调用、换一个模型**：回译者只看到英文，看不到中文原文，否则回译检查不出偏差。计划写的是 Codex，但 Codex 碰到用量上限，所以改用 Sonnet 5.5。
13. **没有加「e.g. 边界样例」**：计划第 5 步的格式里每条规则后面附一个边界样例的一句话摘要，但用户定稿的文字里没有样例；为了不加入用户没审过的内容，v5 不附样例。
14. **翻译不由用户本人核对**（用户 2026-12-03 经支线会话转达：用户不是英语母语者）：改为每轮起一个全新的独立子代理，只给定稿中文、英文译文和回译（以及定稿人已确认的意思），逐条检查增删条件和改义；有问题就修，修完再换一个新子代理查，直到某一轮判 ok。共 4 轮，第 4 轮 ok 后定稿。各轮核对员之间有过来回（「成批」先改 large set、后改 bulk），每处修订和理由都记在 `translation_final_r4.json` 的 changes 和 `translation_check.md` 里。
15. **英文对原文的两处消歧**（不是逐字翻译）：规则 2 的场景限制只针对安防设备（依据 `review_decisions.md` Q6 用户原话，第 2–4 轮核对员都认可）；规则 1 判 3 的「只含尾号的已遮蔽」写明同时修饰卡号和账户信息（依据第 3 步 T0 数据类型的写法）。
16. **第三轮修改后的正译、回译和核对都通过本会话的子代理完成**，不是 `claude_handoff.py`：`claude -p` 的 OAuth 会话过期（`translate_opus_r3/claude_attempts.json` 记有一次 infra 失败）。子代理同样是全新上下文、只给 prompt 原文和输入，但没有 `claude_logs` 里的 `modelUsage` 记录，模型以 Agent 调用时指定的 model 为准。
17. **原文本身的几处歧义留给用户**，英文忠实保留，未改：规则 2 的三项排除里只有付款一项写了「（判 3）」；酒店大厅不涉及财产或人身安全时判几级、客房算不算；给多人或未核实的人开放通行权限是否回到判 4；「可识别身份的」「成批」的修饰范围。详见 `translation_check.md` 各轮的「原文歧义」。
18. **train_evolve 与 train_val 同时启动导致 run_id 冲突**：`src/run.py` 用秒级时间戳作 run_id，两个运行同一秒启动时后一个报 `FileExistsError` 退出（未发请求），已单独重跑。dev 在 train_val 判定通过后立即启动，与 train_evolve 并行（不同目录）。
