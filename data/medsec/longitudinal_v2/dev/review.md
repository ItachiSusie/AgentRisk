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
- disclosure.json、correction.json 仅验证数据格式。授权范围、撤销和下游恢复规则尚待设计与复核。
- 当前只核验有效签收和提前关闭。签收事件由模拟环境提供，暂不证明消息实际送达或责任完成转移。尚未实现交互环境。
