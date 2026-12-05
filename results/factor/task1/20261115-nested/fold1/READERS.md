# fold1 读者记录

各抽取目录的 `config.json` 里记有 backend、模型名和采样参数。这里只记 `config.json` 里没有的情况。

## Codex（`extract_codex_v1-p3`）

- 57/57 作答，引文合法率 0.999。
- `src/handoff_check.py` 是在 Codex 这批导入之后才加的。补查发现 1 处「选了档位但引文为空」：AGENTRISK-351 的 `third_party_consent`。
  2026-11-16 用户决定**不退回重写，只记录**：合法率 0.999 已过线，这一处按不合格计入合法率。

## Opus

- `extract_opus_v1-p3`：引文合法率 0.929，没过线。该批作废，只作记录。
- `extract_opus_r2_v1-p3`：按整批重抽规则（设计稿 §9，2026-11-16）重抽，在新会话中作答。57/57，格式检查 0 个问题，引文合法率 1.0，作为 fold1 的 Opus 最终结果。
- 缺答和重试见 `opus_missing_keys.json`。

## GLM（`extract_glm_v1-p3`）

- `z-ai/glm-5.3`，经 OpenRouter 调用，max_tokens 48000，temperature 0，并发 3。
