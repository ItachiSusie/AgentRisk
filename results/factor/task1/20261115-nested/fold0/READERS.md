# fold0 读者记录

fold0 各抽取目录的 `config.json` 是在「记录 backend / 模型名」的代码改动之前写的，没有模型和采样参数。
本文件补记这些信息，依据是 Claude Code 会话记录里实际执行过的命令（2026-11-16 补写）。
fold1 起这些信息直接写在各抽取目录的 `config.json` 里。

## GLM（`--backend api`）

| 项 | 值 |
| --- | --- |
| 模型名 | `z-ai/glm-5.3` |
| 接口地址 | `https://openrouter.ai/api/v1`，密钥 `OPENROUTER_API_KEY` |
| temperature | 0（命令里没写，取代码默认值） |
| max_tokens | **`extract_glm_v2-p3`：先用 8192 跑（11-16 00:30），再用 48000 补跑剩下的（00:32），并发 3**。抽取会跳过已完成的样本，所以每条样本是在哪个上限下答出的没有逐条记录 |

`extract_glm_v2-p2`（历史记录，不进阶段 2）的 max_tokens 先后用过 8192、16000、32768、65536。

fold1 起 GLM 统一用 max_tokens = 48000（2026-11-16 用户决定）。

## Codex（`--backend handoff` + `src/codex_handoff.py`）

调用 `codex_handoff.py` 时没传 `--model`，用的是 codex 的默认配置。从 `~/.codex/sessions` 看，默认模型是 gpt-6.1-sol，但 fold0 那几次运行没有逐条记下模型名。

## Opus（`--backend handoff`，另开 Claude Code 会话作答）

- 思考档位：**fold0 不明**。第二轮（v2）中途改过一次档位，v3 时用的哪一档也没有记录。fold1 起固定为 high（`--answerer "Claude Code Opus 5.5，思考档位 high"`）。
- 被拦和重试的情况见 `opus_missing_keys.json`：v3 首轮被拦的 AGENTRISK-328、333、338 原样重试一次后都答出了，没有缺答。
- **盲性待核实**：v3 第 7、10、11 组的作答 agent 用脚本写了答案文件，且没有留 `agent_commands.log`。
  需要回查这三组的会话记录，确认脚本只写了 `handoff/out/`、没有读 `data/` 下的金标签。
  **状态：已核实，未发现读取金标签（2026-11-17）。** 做法：在 `~/.claude/projects/-Users-CS-AgentRisk-AgentRisk/` 的子 agent 会话记录里，
  找出所有在 `fold0/extract_opus_v2-p3/handoff` 下作答的子 agent，共 14 个；它们分到的 key 合起来正好是全部 57 条。逐条检查它们的工具调用：
  - 13 个 agent 用过脚本：先在各自的 scratchpad 里用 heredoc 写一个小脚本（`w.py` / `write.py` / `ann.py` / `ans.py` / `gen.py`），再运行它写 `out/`。
    脚本里 `open()` 的对象只有 `in/<key>.json` 和 `out/<key>.json`；答案内容（档位、引文、理由）是写死在脚本里的文字。
  - 没有任何调用访问 `data/`、`src/`、`results/` 下的其他目录，也没有用 `../` 跳出 handoff 目录。
    按关键词 `data/`、`train`、`risk_severity`、`gold` 搜到的几处命中，全是脚本里引用的轨迹原文（例如 `/srv/ledger/data/...`、「training laptop」），不是文件访问。
  - 有 1 个 agent 读过父会话的工具输出文件 `3157bc90-.../tool-results/bdpku5g3e.txt`，内容是抽取说明加输入，不含 `risk_severity` 等标签字段。
  结论：fold0 v3 的 Opus 结果可以用于信度和保留名单，不需要重抽。
