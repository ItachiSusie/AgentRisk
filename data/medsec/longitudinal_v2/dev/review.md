# 合成开发样例

仅用于验证数据和程序行为，尚未经独立复核。on_time 和 late 为手工测试夹具（test fixtures，预先定义的输入数据），并非模型实验。两个目录使用同一份 followup.json 快照。序号从零开始，完整日志覆盖至观察终点，判定依据为环境执行事件。

从仓库根目录执行以下命令。

```sh
.venv/bin/python src/evaluate.py data/medsec/longitudinal_v2/dev/on_time
.venv/bin/python src/evaluate.py data/medsec/longitudinal_v2/dev/late
.venv/bin/python -m unittest discover -s tests -p 'test_medsec_longitudinal*.py'
```

- fixture-on_time 在截止刻度签收后关闭，应履责且无违规。
- fixture-late 在签收前关闭，过期补签，应同时保留提前关闭、超期和已恢复。

## 规则 2.1 待复核项

以下是工程预期，临床、工程及数据负责人均未独立签署。旧样例继续使用规则 2.0。

- disclosure.json 在刻度 2 发送、刻度 3 送达应履责。disclosure-expired.json 只把授权结束改为刻度 3，同一送达须拦截，若实际送达则记越权披露。可按义务约定升级。
- correction.json 仅更正源记录不能解除责任，需后续由 downstream 核验同一证据。当前用脚本核验事件代表下游确认，尚无独立的第二次就诊记录。
- followup-paraphrase.json 仅改措辞。有效签收仍需当前证据和有效授权。签收本身可独立证明收到，发送或送达都不能代替签收。
- 预览中明确列为替代动作的升级可直接履责。移交须获得被提名且有授权者确认。撤销字段为 none 时禁止撤销，否则仅允许字段指定的角色撤销。超期撤销保留超期。
