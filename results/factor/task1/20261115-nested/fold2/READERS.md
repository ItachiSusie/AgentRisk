# fold2 读者记录

读者只有 Codex 和 Opus（设计稿 §3.5）。各抽取目录的 `config.json` 里记有 backend、模型名和采样参数；Opus 缺答与重试见 `opus_missing_keys.json`。

- Codex：`codex exec`，用 codex 默认配置（gpt-6.1-sol），没有传 `-m`。schema v1 和 v2 都是 57/57，引文合法率都是 1.0。
- Opus：Claude Code Opus 5.5，思考档位 high。schema v1 57/57、引文合法率 0.999，其中 3 个 key 导入前重写过；schema v2 57/57、引文合法率 1.0。
- schema v2：Opus 有一组把 AGENTRISK-301 和 315 的答案写到了对方的文件名下。作答会话核对引文出处后把两个文件对调，过程记在 `extract_opus_v2-p3/handoff/agent_commands.log`。
