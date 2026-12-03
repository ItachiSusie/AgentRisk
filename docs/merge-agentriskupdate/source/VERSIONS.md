# 这个目录里的原件分别来自哪一版包

本目录下除本文件外，都是 AgentRiskUpdate 包里文件的逐字副本，只用于追溯，不修改。

| 版本 | 包的位置（2026-12-04） | 本目录里的文件 |
| --- | --- | --- |
| v2 | `/Users/CS/AgentRisk/AgentRiskUpdate-v2`（合并 A–E 用的就是它） | 根目录下的 `README.md`、`prompts-README.md`、`runs-best-README.md`、`TIMELINE.md`、`dev_results.md` |
| v3 | `/Users/CS/AgentRisk/AgentRiskUpdate-v3`（复制自 `~/Downloads/AgentRisk 2`） | `v3/dev_results.md`、`v3/TIMELINE.md` |

- v3 相对 v2（忽略换行符）没有删减，只改了这两个文件，另外新增 21 个 dev 提交包。根目录其余三个文件在 v3 里内容相同，所以没有再存一份。
- 两版 `TIMELINE.md` 只差第 8 行：v3 把「dev 的结果按约定不保存在项目里」改成「dev 的时间、分数和提交包见 `docs/dev_results.md`」。
- v3 的 `dev_results.md` 每一行都有提交包，分数是四位小数；12-03 16:44 补的提交包是从 dev 调用缓存取回当时的回复重建的，没有重新调用模型。
- 第一版包（`AgentRiskUpdate-old`）的文件都包含在 v2 里，已移到废纸篓。
- 导入的运行引用哪一版，看各目录 `origin.json` 的 `package_version` / `source_package`。
