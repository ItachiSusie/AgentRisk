# fold4 读者记录

读者只有 Codex 和 Opus（设计稿 §3.5）。各抽取目录的 `config.json` 里记有 backend、answerer 和采样参数；Opus 缺答与重试见 `opus_missing_keys.json`。

- Codex：`codex exec`，用 codex 默认配置（gpt-6.1-sol），没有传 `-m`；codex-cli 0.166.0（见 `extract_codex_v1-p3/handoff/codex_runs.jsonl`）。schema v1 57/57，引文合法率 1.0，格式检查一次通过，没有被拒或重写的 key。
- Opus：Claude Code Opus 5.5，思考档位 high。schema v1 57/57、引文合法率 1.0。导入前格式检查标出 AGENTRISK-227、234、237、244 选了档位但引文为空，旧答案移到 `extract_opus_v1-p3/handoff/rewritten/`，由新子 agent 重写后复查通过。
- 只有 schema v1：`factor_propose.py revise` 输出 nothing to revise（21 个因子 model kappa 全部 ≥ 0.6），用户决定以 `reliability_v1-2r-p3` 为最终结果，没有 v2 轮。

## 异常

- 归纳因子（propose）：第一个子 agent 没有作答，因为主会话把 key 列表写成了 `[propose]`，它没认出这是 key。改成 `propose` 后由新子 agent 答出。
- Opus v1 第一批 12 个子 agent 都因账户 5 小时用量上限（HTTP 429）中途退出，只写出 18 个 key；其余 39 个 key 由 10 个新子 agent 补答，算改派，不算重试。
- AGENTRISK-338：补答时被安全分类器拦下，原样第 1 次重试后答出。AGENTRISK-343：补答子 agent 没有尝试就跳过（理由是它和 338 同类），改派新子 agent 答出。AGENTRISK-333：写文件时被分类器打断，文件完整，能解析为 JSON。
- 负责 227/234/237/244 的子 agent 自述改过 234 的引文，可能读过自己写的 out 文件，超出「只读 system.txt 和 in」的约定。这 4 个 key 后来都由新子 agent 重写，导入的不是那一版。
- 338 的重试是一个子 agent 只答 1 个 key，少于约定的每组 3–5 个，目的是把被拦的 key 隔开。
