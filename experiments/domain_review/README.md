# 单独复算任务 2a

[实验结论](../../results/analysis/frozen-actions/20261230-domain-followup-v1/REPORT.md)和[固定入口](../domain_lock/README.md)分开保存。当前任务 1、2b 和 3 使用 `20261230-task12b3-lock-v1`。任务 2a 的默认领域保持上次的 Kimi 对照，候选可单独导入。每个分区使用自己的等级、驱动因素和干预，禁止跨分区拼接同名样本。

## 本地核验

仓库根目录运行。使用项目依赖、NumPy、scikit-learn、原数据和本次保存的结构化预测。命令不读取模型密钥，不发送模型请求。已有运行内容不一致时会报错。

```sh
python3 -B -m experiments.domain_lock.current --verify
python3 -B -m experiments.domain_review.verify
python3 -B -m experiments.domain_review.ablation
PYTHONPATH=tests python3 -B -m unittest test_domain_lock test_domain_current test_domain_presence test_domain_secondary test_domain_review
```

第一条返回锁定的各组条数。第二条在临时副本里用 `src/evaluate.py` 复算前九组方案和锁定分数，检查每个分支的三个固定字段。第三条重新组合候选，独立评分，校验导出与固定清单。若需直接检查 2a 开发集，复制单个目录的两个输入到新的临时目录即可。

```sh
trial=results/combined/task2a/domain-ablation-candidate-dev/20261230-domain-ablation-v1
work=$(mktemp -d)
cp "$trial/config.json" "$trial/predictions.jsonl" "$work/"
python3 -B src/evaluate.py "$work"
python3 -B -m experiments.domain_lock.current --split dev --task2a "$trial/predictions.jsonl" --out "$work/preview"
cmp "$work/preview/combined.jsonl" results/analysis/frozen-actions/20261230-domain-followup-v1/dev/combined.jsonl
```

## 从模型记录完整回放

下列步骤用保存的回答重建各组结果，再执行上面的核验。将模型回答的短证据片段与原文比对的操作只发生在采集时。离线记录保留比对标记，不能从标记还原引文。未通过检查的回答在该分支中回退到基准。

```sh
python3 -B -m experiments.domain_lock.core --seal
python3 -B -m experiments.domain_presence.run
python3 -B -m experiments.domain_secondary.run --score
python3 -B -m experiments.domain_review.facts
python3 -B -m experiments.domain_review.asset
python3 -B -m experiments.domain_review.nvopus --score
python3 -B -m experiments.domain_review.nvcal --score
python3 -B -m experiments.domain_review.join
python3 -B -m experiments.domain_review.repeat --score
python3 -B -m experiments.domain_review.arbitrate
python3 -B -m experiments.domain_review.verify
python3 -B -m experiments.domain_review.ablation
```

其中 `domain_secondary.run --score` 使用已保存的外折预测（out-of-fold predictions，由不含当前分组的训练数据拟合后再预测），去掉该参数会在本地重新拟合。单次正式结果的目录为 `results/combined/task2a/<实验前缀>-<分支>-<分区>/<运行编号>/`。验收、开发、训练五折分区分别写作 `gate`、`dev`、`train`。完整候选输出另见 [gate](../../results/analysis/frozen-actions/20261230-domain-followup-v1/gate/combined.jsonl)、[dev](../../results/analysis/frozen-actions/20261230-domain-followup-v1/dev/combined.jsonl)、[train](../../results/analysis/frozen-actions/20261230-domain-followup-v1/train/combined.jsonl)。

各运行的 `protocol.md` 记录当时能看到的结果、规则和比较条件。新模型、提示或输入需要使用新运行编号。旧版 `make task3` 会根据预测重新算干预，不适用于本次要求逐行固定干预的对照。
