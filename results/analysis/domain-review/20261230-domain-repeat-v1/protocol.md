# 改判的单例复核

`20261230-domain-repeat-v1` 仅对 NV Inference Opus 5.6 已返回有效判断、且触发 fill、reduce 或 effect 的条目，以及 Kimi 已触发 instrument 或 dual 的条目进行单例复核。先从预测提取触发集合，不使用真值或分数。原模型、原提示和原轨迹不变，每次只给当前一条。两次对同一规则给出完全一致的修正才保留。若第二次弃权或冲突，则沿用原始领域。主候选 candidate 只用 fill、reduce、instrument，另分别检查复核后单项、扩展规则和不需要复核的原提案。任务 1、2b、3 保持不变。复用旧场景，仅检查对分批的敏感性。
