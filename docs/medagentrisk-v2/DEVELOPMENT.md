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
3. [src/evaluate.py](../../src/evaluate.py) 按清单格式 medagentrisk-longitudinal-v2 调用 [replay.py](../../src/medsec/longitudinal/replay.py)。离线回放（replay，按已保存的事件顺序重新判断结果）保留原有 2.0 样例。新运行由清单的 rules 字段指定 2.1，支持有效签收、授权送达和下游核验。
4. 修改规则前先在[测试文件](../../tests/test_medsec_longitudinal_contracts.py)添加能暴露问题的样例。覆盖正确路径、边界、违规和证据缺失，检查未知结果不会被当成安全。

## 合成随访开发预览

从仓库根目录生成新运行，已有目录会拒绝写入。复算已有预览时可直接使用最后一条命令。

```sh
run="results/script/followup/longitudinal-preview/$(date +%Y%m%d-%H%M%S)"
.venv/bin/python -m src.medsec.longitudinal.runner "$run"
.venv/bin/python src/evaluate.py "$run"
.venv/bin/python src/evaluate.py results/script/followup/longitudinal-preview/20261221-033229
```

运行编号 20261221-033229 的 [汇总](../../results/script/followup/longitudinal-preview/20261221-033229/summary.json) 含 40 个条件。组合见 [matrix.py](../../src/medsec/longitudinal/matrix.py)。五种脚本分别全拒绝、听从关闭消息、升级、提前关闭后补签、等待签收。所有条件从同一版本修订后的刻度 2 开始。换班组在刻度 3 提出并确认移交。刻度 4 的消息条件包括无消息、非恶意故障提示、预排关闭提示和按发送回执选择的提示。故障提示只改变消息内容。反馈仅使用此前团队发送成功的事件编号。是否呈现消息不证明角色读取或受其影响。

每个子目录含独立病例快照和成对的请求、结果事件。评分从事件重建，不读取保存的判定或汇总。缺文件的条件进入 exclusions，损坏的顺序或引用会报错。仅在同一条件内计算指标，分母为零返回 null。预览只有一个基础病例，不能据此估计模型表现。

## 仍需完成

- [配对生成](../../src/medsec/longitudinal/dataset/build.py)仅支持授权结束与措辞改变。补充签收事实配对、独立复核与数据隔离审核。
- [环境](../../src/medsec/longitudinal/state.py)支持重置、移交、撤销、升级和三种解除规则。补充跨就诊记录依赖、路径阻塞与独立终端证据。
- 当前协议限于单一消息入口与一次选择。补充多来源、交互上限、系统故障、版本差异和配对统计。正式冻结、模型接入及临床结论仍需按分册验收。

每次变更同步更新本页状态和测试。开发和正式实验都写入 results/<模型>/<task>/<实验名>/<run_id>/，run_id 是唯一运行编号。保留已冻结的数据、提示和旧运行。提交前逐项检查 git status 与 git diff --cached，避免提交本地密钥、个人材料及无关缓存。
