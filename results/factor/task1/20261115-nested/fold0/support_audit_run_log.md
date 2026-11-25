# §1 第 5 项 引文支撑核查 运行记录（fold0、fold1）

| 时间 | 步骤 | 范围 | 第几次 |
| --- | --- | --- | --- |
| 2026-11-19 08:15:22 | Codex 作答 support_audit_opus（codex_handoff.py --jobs 2） | 全部 key | 第 1 次 |
| 2026-11-19 08:15:31 | 派 6 个 Opus 子 agent 作答 support_audit_codex（每个 8 个 key，按 key 排序依次分配，最后一个 7–8 个） | 全部 key | 第 1 次 |
| 2026-11-19 08:17:30 | 漏做改派：fold0 support_audit_codex 第 6 组子 agent 漏写 AGENTRISK-687，派新子 agent | AGENTRISK-687 | 改派第 1 次 |
| 2026-11-19 08:18:37 | 格式返工：第 6 组子 agent 把答案错位写入（647 文件里是 679 的格子，679 文件里是 687 的格子），两份原文件移到 support_audit_codex/rework_backup/，派新子 agent 重写 | AGENTRISK-647, AGENTRISK-679 | 返工第 1 次 |
| 2026-11-19 08:19:38 | Opus 作答 support_audit_codex 完成：47/47，无被拦；第 6 组漏写 687（改派 1 次后补齐），647/679 答案错位（返工 1 次后格子与请求一致）；导入 100 格 | — | — |
| 2026-11-19 08:22:23 | Codex 作答 support_audit_opus 完成（codex_handoff.py 一次跑完，无拒收）；导入 100 格 | — | — |
