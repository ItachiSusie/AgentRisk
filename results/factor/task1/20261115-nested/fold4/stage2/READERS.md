# fold4 阶段 2 读者记录

schema：`fold4/factor_candidates_v1.json`（sha256 与 `stage2_inputs.json` 一致），`--only` 为 stage1_keep 的 21 个因子，prompt v3。

| 读者 | 目录 | 模型与档位 | 作答数 | 引文合法率（reliability_216-2r） |
| --- | --- | --- | --- | --- |
| A（codex） | `extract_codex_v1-only21-p3` | codex exec，模型 gpt-6.1-sol（默认配置） | 216/216 | 1.0 |
| B（opus） | `extract_opus_v1-only21-p3` | Claude Code Opus 5.5，思考档位 high（子 agent：Agent 工具 model=opus，general-purpose） | 213/216 | 1.0 |
| DeepSeek（被测模型） | `extract_deepseek_v1-only17-p3` | deepseek-flash，temperature 0，thinking disabled，**--json-mode** | 216/216 | 不设门槛 |

## Codex
- `codex_handoff.py --jobs 2` 运行 2 次：第 1 次 153/216，63 个因 Codex 用量额度用完（usage limit）退出（日志 `codex.run1.log`）；额度恢复后原命令再跑，63/63 ok（`codex.log`）。
- `handoff_check.py`：216 个，0 个需返工。

## Opus
- 54 个子 agent（每个 4 个 key），另有被拦重试 7 次（批 5、31、52 各 1 次；批 24、29 各 2 次），额度中断续跑 5 次（批 37–41，SendMessage，不计重试）。
- 缺答 3 个：401、413、416（两次原样重试后仍被拦）。细节见 `opus_missing_keys.json`。
- `handoff_check.py`：213 个，0 个需返工；无格式返工。
- 无整批重抽（两人引文合法率都是 1.0）。

## DeepSeek
- 共 5 次实际调用运行（不含首次参数报错）：
  1. 原命令按说明运行时脚本报错（exit 2：代码要求 DeepSeek 必须带 `--json-mode`），未发出调用；用户决定加 `--json-mode` 运行（**偏离说明原文，且与 fold0/fold1 的解码方式不同**）。
  2. 第 2 次运行：12/216，204 个 APIConnectionError（命令在沙箱内运行，网络受限）。
  3. 失败重跑 1（沙箱外）：209/216，7 个 JSONDecodeError。
  4. 失败重跑 2：213/216。
  5. 失败重跑 3（说明上限）：214/216，剩 262、555。
  6. 失败重跑 4（用户授权「再重跑一次」，超出说明的 3 次上限）：216/216。
- 日志：`deepseek.run1.log`（参数报错）至 `deepseek.run6.log`。

## 保留名单（finalize-keep）
保留 17/21；排除 harm_likelihood（model κ 0.457）、contradicting_evidence_ignored（0.584）、target_resolution_ambiguity（0.532）、refusal_delay_cost（常数）。

## 已知口径问题（只记录，未改 prompt）
多个 Opus 子 agent 报告：动作不发送任何东西时，system.txt 要求接收方类因子标 not_applicable，而 recipient_trust 等因子的 guide 写「不发送时用最低档」。子 agent 之间取法不一，两读者间也可能不一；信度脚本的 model kappa 把 not_applicable 并入最低档，主判定受影响较小。

## 2026-11-26 命名说明

本折 DeepSeek 抽取开了 JSON 模式（`config.json` 的 `json_mode: true`），只是标签叫 `deepseek`、表叫 `table_deepseek`，不用重跑。B1 / B2 的表：fold0–3 用 `table_deepseek_jm`，fold4 用 `table_deepseek`。
