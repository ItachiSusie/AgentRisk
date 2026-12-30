# NV Inference 上的独立 Opus 复核

运行编号 `20261230-domain-nvopus-v1`。使用 NV Inference 的 `aws/anthropic/bedrock-claude-opus-5-6`。沿用 [OpenRouter 的盲标设计](../20261230-domain-facts-v1/protocol.md)和原始分批、相同提示与任务。NV Inference 使用服务默认推理参数，因而比较对象是两套服务配置。两个接口都只读取可见轨迹和动作，不接收旧答案、标准标签或工具权限。先测两批。对未返回有效预测的整批保留原 2a，每个入口只请求一次完整样本，只有网络故障或限流才重试。覆盖率按全部目标计算，若拒答仅记录状态。

主分支 candidate、直接预测、分条件修改沿用 [facts.py](../../../../experiments/domain_review/facts.py)，避免比较时改动规则。验收沿用提高至少 0.01，按场景配对 90% 差值区间下界为正且开发集也提高。任务 1、2b、3 逐行保持。历史数据已复用，均属探索。
