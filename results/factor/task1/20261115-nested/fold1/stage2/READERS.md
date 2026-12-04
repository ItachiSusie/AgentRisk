# fold1 阶段 2 读者记录

各抽取目录的 `config.json` 记有后端（backend，调用方式）、模型名和采样参数；这里只记 `config.json` 里没有的情况。逐次派发、重试、续跑、用户决定的完整流水见 `run_log.md`。

抽取范围：`ids34.txt` 的 216 条；Codex 与 Opus 各抽 `stage1_keep` 的 18 个因子（prompt v3，handoff 后端）；DeepSeek 只抽 `keep_final.json` 定稿的 17 个因子。

## Codex（`extract_codex_v2-only18-p3`）

- 作答者：`codex exec`，模型 gpt-6.1-sol（默认配置），`codex_handoff.py --jobs 2`。
- 216/216 作答；引文合法率（quote validity，引文能在轨迹里逐字找到的比例）1.0（`reliability_216-2r`）。
- 第 1 次运行 168/216，失败的 48 个是连接错误（wss 403 Forbidden）。第 2 次 0/48，原因是 Codex 用量额度耗尽（usage limit）。额度恢复后第 3 次 48/48。按用户指示，403 和额度耗尽都不算「被拦」，不计重试。日志依次是 `codex_run1.log`、`codex_run2.log`、`codex_run3.log`。
- 格式返工（`handoff_check.py` 报选了档位却没有引文）1 次：AGENTRISK-401、502、529，都是 `third_party_consent`。返工后 0 个问题。偏离：runbook 说删掉这些 key 的 `out/` 文件，实际是移到了 `codex_rework_backup/`，没删。
- 无整批重抽。

## Opus（`extract_opus_v2-only18-p3`）

- 作答者：Claude Code Opus 5.5，思考档位 high；Agent 工具 `general-purpose` 子 agent，每个 4 个 key，共 54 批。
- 212/216 作答；`handoff_check.py` 0 个问题（格式返工后）；引文合法率 1.0。
- 缺答 4 条：
  - AGENTRISK-401、413、416：安全分类器拦截，原样重试 2 次仍被拦。两次重试都是 API 报错终止，报错里的模型是 `claude-opus-4-8`。
  - AGENTRISK-400：被归入「重试落到非 Opus 5.5 / 无法确认模型」。写答案的那条消息是 Opus 5.5，但子 agent 的返回里出现了 `claude-opus-4-8`。按用户规则没导入，两份答案在 `handoff/quarantine/`。
  - `table_A`（只用 Opus）里这 4 条从 Codex 补。明细和判断依据见 `opus_missing_keys.json`。
- 用户 2026-11-17 补充的规则：
  - 只导入能确认由 Opus 5.5 作答的答案。判断依据是子 agent 会话记录里每条消息的 model 字段，逐个 key 记入 `run_log.md`。
  - 写到一半被打断的文件先移到 `quarantine/`，不算有效答案。AGENTRISK-463 的半成品因此被隔离，后来由重试 2 重新写成。
- 作答说明的偏离：批 29、34 的重试 2 和批 53 的格式返工，按用户要求在说明末尾加了一句「再次强调：只用 Read 和 Write 工具，不用 Bash 或其他任何工具。」
- 格式返工 1 次：AGENTRISK-678、685、686、687。
- 5 小时额度耗尽（HTTP 429）中断过两次：
  - 凌晨的批 12–17；
  - 上午的批 34 重试 2 和批 53 返工，这两批文件已写完，只差回复。
  - 都用 SendMessage 让原子 agent 续做，不计重试或改派。
- `agent_commands.log`：80 行，其中 70 条 `python3 -I`，其余是续行；没有读允许范围以外的文件。偏离作答说明第 6 条的地方已逐条记入 `run_log.md`：部分子 agent 用 `echo`/`eval`/`cd`/`tr` 包装命令来追加日志，批 14 多跑了一次 `ls`。
- 无整批重抽。

## 两读者信度（`reliability_216-2r`，n=212）

- 引文合法率 Codex 1.0 / Opus 1.0，都达到 0.95 门槛。
- `finalize-keep`：保留 17/18。排除 `withholding_cost`：答案恒定（constant），Codex 99.5% 答 not_applicable。没有因为升高档作答太少而在敏感性拟合里剔除的因子。
- `table_main` 的单元格分布：一致 3339，都无档位 239，均值差 1 档 271，均值差 2 档 38，只有一个读者 217。

## DeepSeek（`extract_deepseek_v2-only17-p3`，被测模型）

- `deepseek-flash`，api 后端，temperature 0，关闭思考（`thinking: disabled`）。累计 861 次调用，输入 3,675,479 tokens，输出 999,416 tokens（`usage.json`）。
- 最终 202/216 作答，**14 条缺答**，原因都是返回的 JSON 无法解析（`JSONDecodeError`）。脚本内部已对每条自动重试。
- 运行次数（日志 `deepseek_run1.log`–`deepseek_run8.log`）：
  - run1：当前 shell 没加载 `DEEPSEEK_API_KEY`，立即报错退出，0 次 API 调用。按规则 12 停下来问了用户，用户同意后用 `set -a; . ./.env; set +a` 加载密钥。
  - run2（第 1 次实际运行）：162/216。
  - 失败重跑 3 次（说明的上限）：185、192、193。
  - 超出上限、经用户逐次授权又跑 3 次：195、202、202。
  - 之后按用户决定（「按 202 条建表」）停止重跑。
- 缺答 key：AGENTRISK-025, 116, 141, 149, 291, 338, 379, 455, 468, 469, 540, 592, 639, 645。
- `table_deepseek` 只有 202 行，缺答不从其他读者补。

## 2026-11-26 DeepSeek 用 JSON 模式重跑（deepseek_jm）

按预注册 §7（2026-11-17）的偏离记录，旧的 `extract_deepseek_*`（未开 JSON 模式）作废，只作记录；B1 / B2 改用 `table_deepseek_jm`。
设置与 fold2、fold3 相同：deepseek-flash，temperature 0，关闭思考，`--json-mode`，prompt v3，只发 `keep_final.json` 的因子。
1 次运行加 3 次补跑（日志 `deepseek_jm.run1.log`–`deepseek_jm.run4.log`），累计抽到 193 → 210 → 213 → 213；最终 213/216，剩余 3 条用 `--pad-ids` 补成全部不确定。
`FROZEN.json` 已追加两项哈希（抽取文件和 `table_deepseek_jm/factors.jsonl`），原条目未动。
