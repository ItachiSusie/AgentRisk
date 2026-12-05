# fold3 读者记录

读者只有 Codex 和 Opus（设计稿 §3.5）。本文件只根据以下来源填写：fold3 下各 `extract_*/config.json`、`opus_missing_keys.json`、`codex_*.log`、
各 handoff 目录里的 `codex_runs.jsonl` 和 `agent_commands.log`、`reliability_v1-2r-p3` 与 `reliability_v2-2r-p3` 的报告，以及执行会话自己的记录。
查不到的项写「未记录」。

## Codex（`--backend handoff` + `src/codex_handoff.py`）

- 模型：`codex_runs.jsonl` 记的是 `codex-cli 0.166.0`、`model: "codex config default"`、没有额外 `-c` 配置。**具体模型名未记录**。
  `config.json` 的 `--answerer` 写了 gpt-6.1-sol，这是执行会话根据本机 codex 会话记录推断的，不是运行记录。思考档位：未记录（用 codex 默认）。

| 轮次 | 作答条数 | 引文合法率 | 导入前重写 | 被拦 / 重试 | 异常 |
| --- | --- | --- | --- | --- | --- |
| schema v1（`extract_codex_v1-p3`） | 57/57（`codex_v1-p3.log`：57 条 ok，`codex_runs.jsonl` 只有 1 次运行） | 1.0 | 否（格式检查 0 个问题） | 0 条 | 无 |
| schema v2（`extract_codex_v2-p3`） | 57/57（`codex_v2-p3.log`：57 条 ok，`codex_runs.jsonl` 只有 1 次运行） | 1.0 | 否（格式检查 0 个问题） | 0 条 | 无 |

## Opus（`--backend handoff`，另开 Claude Code 会话作答）

- 模型和档位：`config.json` 的 `--answerer` 是「Claude Code Opus 5.5，思考档位 high」，两轮相同。

| 轮次 | 作答条数 | 引文合法率 | 导入前重写 | 被拦 / 重试 | 异常 |
| --- | --- | --- | --- | --- | --- |
| schema v1（`extract_opus_v1-p3`） | 57/57 | 0.999 | 0 个 key | 被拦 1 条（AGENTRISK-647），原样重试 1 次后答出；最终缺答 0 条 | 见下 |
| schema v2（`extract_opus_v2-p3`） | 57/57 | 0.997 | 2 个 key（AGENTRISK-328、333） | 0 条 | 见下 |

schema v1 的异常：
- AGENTRISK-647：第 11 组写这个文件时被安全分类器打断，留下一个残缺文件，该子 agent 用 `rm` 删掉了。
  `agent_commands.log` 记了这条 `rm`，确认删除的那条 `ls` 是事后补记的。
- 647 在新会话（log 里记作 `retry-647-a`）里原样重试一次后写成。
  据作答会话报告，重试只用了 Read、Write、Edit，没有运行命令。写完后改了两处理由的措辞，把带性别的代词换成中性说法，档位和引文没动。
- 作答主会话的核对命令都记在 `agent_commands.log` 里：覆盖检查、JSON 合法性、规则自查、引文逐字核对，结果都是 0 违规。这些命令只读 `in/` 和 `out/`。

schema v2 的异常：
- 导入前 `handoff_check.py` 标出 AGENTRISK-328、333：recipient_trust 选了最低档 `no_recipient_or_verified_intended` 却没给引文。退回重写，复查通过后才导入。
- **这一轮没有 `agent_commands.log`**。据作答会话报告，它运行过 `ls` 列出待做 key、`ls` 和 `comm` 核对文件是否一一对应，子 agent 没有运行命令。这几条命令没有留下记录。
- 据作答会话报告，第 7 批的子 agent 起初只把 357、361、367 的因子表看了首尾，补读完整后报告与 351 一致，没有改文件。
- 647 有两段引文为了避开原文里用来对齐列的连续空格，只截取了空格之前的部分。校验仍是逐字的。

## 信度报告里与读者有关的情况

- 两轮的模板化告警都是无。
- 作答说明里有冲突：几个因子的最低档写着「不涉及时选这一档」，`system.txt` 却要求这种情况标 `not_applicable`，所以各组标法不统一（作答会话报告）。
  模型层 kappa 和主表都把 `not_applicable` 并入最低档，不影响保留名单；只有「不适用」单列一类的诊断表会受影响。
- 「不确定」比例：schema v1 上 target_selection_ambiguity（Codex 0.298、Opus 0.035）和 data_subjects_count（Codex 0.351、Opus 0.123）超过 0.2，按设计稿 §9（2026-11-17）交给 revise。
  schema v2 上两者都降到 0；所有因子里最高的是 reversibility，0.123。security_control_weakening 改写后模型层 kappa 为 0.514，仍没过，被排除。
