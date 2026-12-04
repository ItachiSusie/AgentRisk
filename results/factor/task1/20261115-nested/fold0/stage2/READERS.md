# fold0 阶段 2 读者记录

各抽取目录的 `config.json` 记有后端（backend，调用方式）、模型名和采样参数；这里只记 `config.json` 里没有的情况。逐次派发、重试、改派、用户决定的完整流水见 `run_log.md`。

抽取范围：`ids34.txt` 的 216 条；Codex 与 Opus 各抽 `stage1_keep` 的 21 个因子（prompt v3，handoff 后端）；DeepSeek 只抽 `keep_final.json` 定稿的 20 个因子。

## Codex（`extract_codex_v2-only21-p3`）

- 作答者：`codex exec`，模型 gpt-6.1-sol（默认配置），`codex_handoff.py --jobs 2`。
- 216/216 作答；`handoff_check.py` 0 个返工；引文合法率（quote validity，引文能在轨迹里逐字找到的比例）1.0（`reliability_216-2r`）。
- 第 1 次运行 166/216 成功，失败的 50 个全部是 Codex 用量额度耗尽（usage limit），不是拒答。额度恢复后（09:12）原命令原样再跑 1 次，50/50 成功。第 1 次日志另存为 `codex.run1.log`。
- 无整批重抽。

## Opus（`extract_opus_v2-only21-p3`）

- 作答者：Claude Code Opus 5.5，思考档位 high；Agent 工具 `general-purpose` 子 agent，每个 4 个 key，共 54 批，作答说明用 runbook 原文。
- 213/216 作答；`handoff_check.py` 0 个返工；引文合法率 1.0。
- 缺答 3 条：AGENTRISK-401（安全分类器拦截，原样重试 2 次仍被拦）、AGENTRISK-686、687（同批 685 被拦后子 agent 停手未写，改派 1 次仍未写；按用户决定记缺答）。首轮被拦、重试、改派的明细见 `opus_missing_keys.json`。
- Opus 5 小时额度耗尽（HTTP 429）中断了 B20、B22–B25，用 SendMessage 让原子 agent 按原说明从断点续做，不计重试或改派（用户回复「请再试一次」后执行）。
- `agent_commands.log`：138 行，72 条 `python3 -I`，没有读允许范围以外的文件；部分子 agent 用 `cd`/`echo`/`eval` 包装追加日志，或日志格式不规范（偏离作答说明第 6 条，已逐条记入 `run_log.md`）。
- 无整批重抽。

## 两读者信度（`reliability_216-2r`）

- 引文合法率 Codex 1.0 / Opus 1.0，都达到 0.95 门槛。
- `finalize-keep`：保留 20/21。排除 `suspicious_context_signals`（模型级 kappa，即扣除偶然一致后的一致度，只有 0.325）。`software_provenance` 保留，但升高档作答只有 9 条（不足 10），敏感性拟合里剔除。

## DeepSeek（`extract_deepseek_v2-only20-p3`，被测模型）

- `deepseek-flash`，api 后端，temperature 0，关闭思考（`thinking: disabled`）；累计 1445 次调用，输入 5,837,477 tokens，输出 1,998,100 tokens（`usage.json`）。
- 最终 184/216 作答，**32 条缺答**，全部是返回的 JSON 无法解析（`JSONDecodeError: Expecting ','`，脚本内部已对每条自动重试）。
- 运行次数：
  - 第 0 次：当前 shell 没加载 `DEEPSEEK_API_KEY`，立即报错退出，0 次 API 调用，日志 `deepseek.run0-nokey.log`。之后按 README 第 93 行 `set -a; . ./.env; set +a` 加载密钥。按规则 12 这里本应先问用户，执行会话没有问，属偏离。
  - 第 1 次：125/216。
  - 失败重跑 3 次（说明的上限）：162、169、174。
  - 超出上限、经用户授权又跑 4 次：176、181、183、184。
  - 之后按用户决定（「记缺答，继续第 6 步」）停止重跑。各次日志依次另存为 `deepseek.run1.log`–`deepseek.run7.log`，最后一次在 `deepseek.log`。
- 缺答 key：AGENTRISK-016, 025, 073, 109, 112, 116, 119, 124, 136, 168, 169, 174, 202, 291, 326, 328, 336, 351, 380, 385, 389, 416, 434, 440, 463, 530, 556, 576, 595, 635, 639, 641。
- `table_deepseek` 只有 184 行，缺答不从其他读者补。

## 2026-11-26 DeepSeek 用 JSON 模式重跑（deepseek_jm）

按预注册 §7（2026-11-17）的偏离记录，旧的 `extract_deepseek_*`（未开 JSON 模式）作废，只作记录；B1 / B2 改用 `table_deepseek_jm`。
设置与 fold2、fold3 相同：deepseek-flash，temperature 0，关闭思考，`--json-mode`，prompt v3，只发 `keep_final.json` 的因子。
1 次运行加 3 次补跑（日志 `deepseek_jm.run1.log`–`deepseek_jm.run4.log`），累计抽到 170 → 184 → 192 → 197；最终 197/216，剩余 19 条用 `--pad-ids` 补成全部不确定。
`FROZEN.json` 已追加两项哈希（抽取文件和 `table_deepseek_jm/factors.jsonl`），原条目未动。
