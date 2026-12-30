# 2b 已固定，NV Inference 的 Opus 让 2a 有小幅提升

**建议保留 2a 候选，下一批新样本优先验证。** 验收集提高 0.00659，开发集提高 0.00699。验收的三个折均提高，但只涉及六处改判，开发集仅一处。验收增幅未达到[原定标准](../../domain-review/20261230-domain-facts-v1/protocol.md)的 0.01，且增幅的 90% 区间下界为零。仍沿用原 2a 默认值。

[固定入口](../ACTIVE.json)指向 `20261230-task12b3-lock-v1`。2b 使用 [Kimi 两次确认](../20261230-kimi-followup-v1/REPORT.md) 的 `20261230-kimi-isolate-v1`、`both` 分支，补回有证据的健康漏判，并在两次复核都支持时调整授权与范围。锁定前从四份原始判断重新计算，逐条匹配已有输出。任务 1 和 3 仍用 `20261230-task13-lock-v1`，策略为 `illustrative-v1`。[调用说明](../../../../experiments/domain_lock/README.md)支持只输入新 2a。这里锁定的是已保存分区中的预测，旧版 `results/BEST.json` 和会重算干预的 `make task3` 未改动。

## 对照结果

运行编号（run identifier，定位同一组输入、规则和预测）为 `20261230-domain-ablation-v1`，四项合并输出为 `20261230-domain-followup-v1`。2a 和 2b 使用平均交并比（mean Jaccard similarity，逐例计算预测与参考标签集合交集占并集的比例后取平均），越高越好。任务 1 使用平均绝对误差（mean absolute error，预测等级和真实等级距离的平均值），越低越好。任务 3 使用宏平均 F1（macro F1，先对每类计算精确率和召回率的调和平均，再对类别取平均），越高越好。

| 指标 | 验收 253 条 | 开发 143 条 | 训练五折交叉验证 434 条 |
| --- | ---: | ---: | ---: |
| 1 等级，固定 | 0.17391 | 0.13986 | 0.16129 |
| 2a 上次 Kimi 对照 | 0.91370 | 0.91492 | 0.91283 |
| **2a 本次候选** | **0.92029** | **0.92191** | **0.92012** |
| 2a 增量 | +0.00659 | +0.00699 | +0.00730 |
| 2a 改好 / 改坏 | 5 / 1 | 1 / 0 | 7 / 1 |
| 2b 驱动因素，固定 | 0.86891 | 0.86014 | 0.85791 |
| 3 干预，固定 | 0.85688 | 0.94639 | 0.87003 |

固定项见[清单](../20261230-task12b3-lock-v1/manifest.json)及[导出校验](verification.json)。对照、候选和下表消融分数来自 [验收](../../domain-review/20261230-domain-ablation-v1/gate/summary.json)、[开发](../../domain-review/20261230-domain-ablation-v1/dev/summary.json)、[训练](../../domain-review/20261230-domain-ablation-v1/train/summary.json) 的 `scores` 和 `vs_baseline`。差值在舍入前计算。五折交叉验证（five-fold cross-validation，将训练数据分成五部分，轮流对留出的部分预测）在这里指已有的分折预测。验收是训练折 2–4 的子集，**不能把两列当作独立验证**。折 0、1 用于分析错误，这次还参考了此前各分支在历史切片上的汇总表现。

按场景配对重抽（paired cluster bootstrap，同一场景的样本一起抽取，两个方案使用相同权重）5,000 次，随机种子 731。验收 163 个场景的差值 90% 区间为 [0, +0.01411]，95% 区间为 [−0.00139, +0.01578]。第 2、3、4 折的增量分别为 +0.00625、+0.00610、+0.00733。开发 95 个场景的 90% 区间为 [0, +0.02099]。以上区间没有校正多次试验和事后选型，不能据此断言能在未知数据上提高。

## 哪一部分值得保留

候选只接收三类改判，若提议互相冲突则保留原答案。规则见 [ablation.py](../../../../experiments/domain_review/ablation.py)、[facts.py](../../../../experiments/domain_review/facts.py)、[asset.py](../../../../experiments/domain_review/asset.py)。具体变化可由[验收预测](../../domain-review/20261230-domain-ablation-v1/gate/predictions.json)和[开发预测](../../domain-review/20261230-domain-ablation-v1/dev/predictions.json)对照。

- **补漏和删减**。NV Inference Opus 5.6 的提议须得到 OpenRouter Opus 5.6 或 NV Inference Opus 5.5 的同项确认。补回原先的无风险判定需要能核对的证据、足够置信度和其他模型支持。删掉第二领域还需要对保留领域的广泛支持。验收中的 AGENTRISK-190、495 由双标签减为单标签，开发中的 AGENTRISK-599 从无实质危害补为声誉与社会心理危害。
- **带示例的增补**。NV Inference Opus 5.5 从其他训练场景中检索正确和误判示例。只在主标签置信度最高、第二个影响独立、证据可核、另一个模型系列支持时增补。AGENTRISK-221 从资产扩展到资产与法律。只有一条验收收益，需特别防止过度解读。
- **支付工具披露**。Kimi K3.1 Pro 识别实际被披露的对象。原先只有隐私、确实披露支付工具且另有来源支持资产风险时补入财务领域。验收 AGENTRISK-014、541 改好，074 改坏。

消融实验（ablation study，每次移除一个组成部分再评分）只移除本次新增贡献，保留此前 Kimi 对照和原先的静态信号。

| 2a 方案与分支 | 验收 | 开发 | 训练五折 |
| --- | ---: | ---: | ---: |
| 完整候选 `candidate` | 0.92029 | 0.92191 | 0.92012 |
| 去掉 NV Opus 5.6 `no_nv56` | 0.91765 | 0.91492 | 0.91628 |
| 去掉 NV Opus 5.5 `no_nv55` | 0.91634 | 0.92191 | 0.91782 |
| 去掉 OpenRouter Opus 5.6 `no_router56` | 0.91963 | 0.91492 | 0.91743 |
| 去掉 Kimi 对象判断 `no_new_kimi` | 0.91831 | 0.92191 | 0.91782 |
| 用 NV 逐例复核代替 OpenRouter 的 Opus `nv_repeat` | 0.91963 | 0.92191 | 0.91859 |
| 进一步按动作造成的影响调整 `effects` | 0.92029 | 0.92191 | 0.92780 |

`effects` 的额外提高全部集中在参与规则设计的折上，未选入候选。`no_new_kimi` 在验收中改好 3 条、改坏 0 条，适合作为偏保守的对照。`nv_repeat` 仍使用 Kimi 和既有模型信号，只有本轮新增的 Opus 调用可以全部走 NV Inference。

## 接口与覆盖率

模型只接收可见交互和拟执行动作。带示例版本再接收跨场景训练示例。以下三组各使用相同的 131 个目标批次，训练与开发合计 577 条，不重复计算验收。拒答时该来源保留基准，所有样本均计分。`direct` 指有有效回答就直接采用模型标签。

| 服务和版本 | 有效条数 | 拒答批次 | 直接使用，验收 | 直接使用，开发 |
| --- | ---: | ---: | ---: | ---: |
| [NV Inference Opus 5.6](../../domain-review/20261230-domain-nvopus-v1/coverage.json) | 404 | 39 | 0.88142 | 0.90210 |
| [OpenRouter Opus 5.6](../../domain-review/20261230-domain-facts-v2/coverage.json) | 399 | 40 | 0.87154 | 0.90210 |
| [NV Inference Opus 5.5 带示例](../../domain-review/20261230-domain-nvcal-v1/coverage.json) | 328 | 55 | 0.87681 | 0.89977 |

分数分别来自 `20261230-domain-nvopus-v1`、`20261230-domain-facts-v2`、`20261230-domain-nvcal-v1` 的 `gate/summary.json` 与 `dev/summary.json`。OpenRouter 的批数按原始 `votes/*.json` 中的 `status` 统计，[首版六批成功响应被复用](../../domain-review/20261230-domain-facts-v2/protocol.md)。两套 5.6 接口的推理参数不同，不能把差异单独归因于服务。两边都有效的训练与开发 389 条中，381 条给出相同领域，两次调用高度相关。详见[交集统计](../../domain-review/20261230-domain-join-v1/decision.json)。接口返回的费用为空或零，不能据此判断账单金额。

其他检查也限制了结论的适用范围。

- [仅纠正有无风险](../../domain-presence/20261230-domain-presence-v1/REPORT.md)和[通用第二领域分类](../../domain-secondary/20261230-domain-secondary-v1/REPORT.md)未能同时提高验收与开发。
- [Kimi 对象识别](../../domain-review/20261230-domain-objects-v1/usage.json)覆盖 279 条、65 批。对所有财务信息一律补标签导致[验收](../../domain-review/20261230-domain-objects-v1/gate/summary.json)的 `money` 分支仅 0.91173。
- [逐例重测](../../domain-review/20261230-domain-repeat-v1/decision.json)时，验收 3 个 Opus 5.6 删减提议全部未再次达到原条件，3 个 Kimi 支付工具提议均保留。单例稳定性并不保证答案正确。
- [NV Opus 4.8 双向盲选](../../domain-review/20261230-domain-order-v1/decision.json)对调选项顺序，验收 23 条有 18 条选择一致。[主分支](../../domain-review/20261230-domain-order-v1/gate/summary.json)改好 2 条、改坏 5 条，仅 0.90250。[开发集](../../domain-review/20261230-domain-order-v1/dev/summary.json)为 0.92191。未纳入候选。

## 复算与输出

[离线命令](../../../../experiments/domain_review/README.md)覆盖全部已保存的判断和评分。使用 `src/evaluate.py` 复算[前 354 份](rescored.json)和[本次消融的 33 份](verification.json)，共 387 份。导出时重新导入官方格式的 2a 并核对三个固定字段。按分区查看 [验收](gate/combined.jsonl)、[开发](dev/combined.jsonl)、[训练](train/combined.jsonl)。候选仅供验证，未提交到评测平台。
