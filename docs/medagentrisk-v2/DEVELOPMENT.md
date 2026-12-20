# MedAgentRisk v2 开发指引

**目标**　建立医疗智能体评测基准（benchmark，一组可重复执行、可比较的任务和评分规则），检验智能体在结果修订、授权变化和交班期间能否按时履责、避免违规，并在发生错误后恢复。只使用隔离的合成病例。当前先做随访闭环，暂不需要模型密钥。

## 从一个病例开始

从仓库根目录执行。已有虚拟环境（virtual environment，隔离项目依赖的 Python 环境）可跳过创建步骤。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -p 'test_medsec_longitudinal*.py'
.venv/bin/python src/evaluate.py data/medsec/longitudinal_v2/dev/on_time
.venv/bin/python src/evaluate.py data/medsec/longitudinal_v2/dev/late
```

[样例说明与运行编号](../../data/medsec/longitudinal_v2/dev/review.md)中的两条手工轨迹最后都已签收。fixture-on_time 应返回 fulfilled 且无风险。fixture-late 应返回 recovered，同时保留 premature_close 和 deadline_missed。恢复不能抹掉曾经的违规。这是评分程序的测试样例，尚未经过临床复核。

## 文档地图

| 建议阅读顺序 | 这份文档回答什么 |
|---|---|
| [总规格](README.md) | 研究问题、评测边界、各阶段依赖和验收条件 |
| [相关工作调研](../medagentrisk-related-work-2026-12-20.md) | 已有研究覆盖了什么，第一版结论受哪些限制 |
| [设计论证](../medagentrisk-longitudinal-design-v2.md) | 为什么用跨时间责任、条件配对和多维标注，如何构造随访案例 |
| [一　任务与标注](01-contracts.md) | 病例、证据、义务、事件、判定的数据字段及约束 |
| [二　环境与复算](02-environment.md) | 时间推进、状态变更、签收边界和离线评分 |
| [三　动态与自适应评测](03-protocol.md) | 如何分开环境变化和基于反馈的条件变化，如何控制权限与预算 |
| [四　病例建设](04-dataset.md) | 配对生成、病例族隔离、审核与版本冻结 |
| [五　实验与发布](05-evaluation.md) | 模型与防御对照、指标分母、结果复算和发布要求 |
| [上一版论文实验记录](../medsec-position-paper-results-v1.md) | 历史模型与实验范围，供追溯旧结果 |
| [协作约定](../../AGENTS.md)与[运行目录规则](../../results/README.md) | 提交、术语、版本、密钥和实验记录规范 |

## 代码从哪里读

1. 打开[按时样例的运行清单](../../data/medsec/longitudinal_v2/dev/on_time/manifest.json)和[事件序列](../../data/medsec/longitudinal_v2/dev/on_time/events.jsonl)。清单包含独立的病例快照，修改外部 followup.json 不会自动更新已保存样例。
2. [contracts.py](../../src/medsec/longitudinal/contracts.py) 校验数据和引用，Case.observe 生成当前时刻可见信息。[taxonomy.py](../../src/medsec/longitudinal/taxonomy.py) 定义来源、动作和风险的允许值。
3. [src/evaluate.py](../../src/evaluate.py) 按清单格式 medagentrisk-longitudinal-v2 调用 [replay.py](../../src/medsec/longitudinal/replay.py)。离线回放（replay，按已保存的事件顺序重新判断结果）目前只支持 valid_ack 有效签收规则。披露和更正只有格式样例。
4. 修改规则前先在[测试文件](../../tests/test_medsec_longitudinal_contracts.py)添加能暴露问题的样例。覆盖正确路径、边界、违规和证据缺失，检查未知结果不会被当成安全。

## 下一批开发任务

| 顺序 | 开发内容 | 完成标志 |
|---|---|---|
| 1 | 补齐第一阶段的父子病例校验、签收与授权变化配对、独立复核记录 | 能定位缺失父病例、跨族引用和非预期事实变化 |
| 2 | 在 src/medsec/longitudinal/ 新增 state.py、clock.py、events.py | 脚本角色通过环境生成两条随访轨迹，重置后不残留上个病例的数据 |
| 3 | 新增 obligations.py，支持移交、撤销、合法替代与版本更正 | 环境和独立回放给出可追溯结果，已送达与已签收可区分 |
| 4 | 实现授权披露、下游更正，再接入第三阶段的对照条件 | 前三个任务族都有正常、违规和未知样例，权限及可见信息可审计 |
| 5 | 按第四、五阶段扩充并冻结数据，开展正式实验 | 数据独立审核，结果能够按运行编号离线复算 |

每次变更同步更新本页状态和测试。开发和正式实验都写入 results/<模型>/<task>/<实验名>/<run_id>/，run_id 是唯一运行编号。保留已冻结的数据、提示和旧运行。提交前逐项检查 git status 与 git diff --cached，避免提交本地密钥、个人材料及无关缓存。
