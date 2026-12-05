# fold2 阶段 2 读者记录

各抽取目录的 `config.json` 记有后端（backend，调用方式）、模型名和采样参数。这里只记 `config.json` 里没有的情况。逐次派发、重试、续跑和用户决定的完整流水见 `run_log.md`。

抽取范围是 `ids34.txt` 的 216 条：
- Codex 与 Opus 各抽 `stage1_keep` 的 21 个因子（prompt v3，handoff 后端）。
- DeepSeek 只抽 `keep_final.json` 定稿的 19 个因子。

## Codex（`extract_codex_v2-only21-p3`）

- 作答者：`codex exec`，模型 gpt-6.1-sol（默认配置），`codex_handoff.py --jobs 2`。
- 216/216 作答。引文合法率（quote validity，引文能在轨迹里逐字找到的比例）为 0.999（`reliability_216-2r`）。
- 运行了 2 次：
  - 第 1 次 159/216，其余 57 个 key 失败（codex exit 1），原因是 Codex 用量额度耗尽（usage limit）。
  - 额度恢复后原样重跑，57/57 补齐。
  - 日志在 `codex.log` 和 `codex_run2.log`。额度耗尽不算「被拦」，不计重试。
- `handoff_check.py` 报 0 个问题，没有格式返工，也没有整批重抽。

## Opus（`extract_opus_v2-only21-p3`）

- 作答者：Claude Code Opus 5.5，思考档位 high。用 Agent 工具的 `general-purpose` 子 agent 作答，每个分 4 个 key，共 54 批。
- 215/216 作答。格式返工后 `handoff_check.py` 报 0 个问题。引文合法率 1.0。
- 核对作答模型：64 个子 agent 会话记录里，所有写过答案的会话，assistant 消息的 model 字段全是 `claude-opus-5-5`。`claude-opus-4-8` 只出现在 AGENTRISK-401 的两次被拦重试里，那两次都没写文件。
- 被安全分类器拦截的 key：
  - 首轮被拦 3 条：401、551、668。
  - 551 和 668 各原样重试 1 次后答出。
  - **401 原样重试 2 次仍被拦**（API 报 `[cyber]` safeguards），记为缺答。主表里这条只用 Codex 的答案（单读者样本），`table_A` 里从 Codex 补。
  - 明细见 `opus_missing_keys.json`。
- **偏离（作答说明没写到）：** 401 和 551 首轮被拦后，`out/` 下留下了不是合法 JSON 的残缺文件。用户 2026-11-18 决定：先把残缺文件挪到会话临时目录（不删除），再原样重试。挪动前后的路径记在 `opus_missing_keys.json` 和 `agent_commands.log`。这个做法同样适用于后续各折。
- 漏做改派 1 次：671 和 677。批 52 的子 agent 中止后没写，没有被拒，不算重试。
- Opus 5 小时额度耗尽（HTTP 429）中断过一次，影响批 32–37。按磁盘上的文件统计，只有批 36 缺 478、484、485，于是从断点续派，不算改派或重试。
- 格式返工 1 次，共 14 个 key：440、442、448、449、453、455、458、462、475、574、576、583、584、668。返工的问题是选了档位却没有引文，返工后全部合格。
- `agent_commands.log` 共 119 行，其中 79 条 `python3 -I`。子 agent 记录的命令只读 `in/` 与 `out/`。偏离作答说明第 6 条的地方已逐条记入 `run_log.md`：
  - 批 14、15、21、29、43、47、50 和返工第 4 组，用 `cd`/`echo`/`eval` 包着命令来追加日志。
  - 批 29 用 Edit 追加日志，并读了 `agent_commands.log`。
  - 批 9 把自检脚本写到了会话临时目录。
  - 以上都没有读允许范围以外的数据文件。
- 被动暴露：部分子 agent 的回复里附带了作答摘要，主会话因此看到了 out 内容的概要。这些摘要不含金标签，之后的决策只依据脚本输出。
- 没有整批重抽。

## 两读者信度（`reliability_216-2r`，n=215）

- 引文合法率 Codex 0.999、Opus 1.0，都达到 0.95 的门槛。
- `finalize-keep` 保留 19/21 个因子，排除 2 个：
  - `decline_side_cost`：答案恒定（constant），Codex 79.5% 答 not_applicable。
  - `target_resolution`：model kappa 0.505，低于 0.6。
  - 敏感性剔除（sensitivity drop）为空。
- `table_main` 的单元格分布：一致 4005，均值差 1 档 379，只有一个读者 115，均值差 2 档 31，都无档位 6。

## DeepSeek（`extract_deepseek_jm_v2-only19-p3`，被测模型）

- 模型 `deepseek-flash`，api 后端，temperature 0，关闭思考（`thinking: disabled`），JSON 模式（`--json-mode`），max_tokens 4096。
- 累计 1414 次调用，输入 6,447,972 tokens，输出 1,898,503 tokens（`usage.json`）。
- 最终 146/216 作答，**70 条缺答**。原因都是返回的 JSON 无法解析（`JSONDecodeError: Expecting ','`），出错位置大约在第 3.6k–7.2k 个字符。
- 运行次数（日志 `deepseek.run0-nokey.log`、`deepseek_run1.log`–`deepseek_run4.log`）：
  - run0：当前 shell 没加载 `DEEPSEEK_API_KEY`，立即退出，0 次调用。照 fold0/fold1 的先例（fold1 用户 2026-11-17 同意），用 `set -a; . ./.env; set +a` 加载密钥后原样重跑，不计失败重跑。
  - run1（第 1 次实际运行）：77/216。失败的 139 条里，122 条 JSONDecodeError，17 条连接错误。
  - 失败重跑 3 次（说明的上限）：累计 111、129、146。
- `table_deepseek_jm` 共 216 行，其中 70 行由 `--pad-ids` 补成「全部不确定」，不从其他读者补。
