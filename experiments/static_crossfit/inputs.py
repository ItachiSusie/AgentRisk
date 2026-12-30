"""按原场景划分加载固定预测，仅在干预或等级触发时公开两路复核结果。"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import validate_prediction
from experiments.evidence_calibration import review, sources
from experiments.group_holdout import run as held
from experiments.group_holdout.run import DOM, DRV, INT, LEV, by_id, check
from harness.policy import INTERVENTIONS, decide

TRAIN = {**{k: held.COMMON[k] for k in ("opus", "haiku")},
         **{k: held.TUNE[k] for k in ("domains", "deepseek", "drivers")},
         "plain": held.GATE["plain"]}
DEV = {**{k: sources.DEV[k] for k in ("opus", "haiku", "plain")},
       "domains": sources.DEV["domain_z"], "drivers": sources.DEV["driver_z"],
       # 该导入记录的精确服务商由同日训练配置推定，见 config.json 的 model_note。
       "deepseek": (held.DS, "task2a/zero-shot-domains-v4/20261202-234000", DOM)}
ASTRA = {"tune": ("20261207-082826", "train_tune_01"), "gate": ("20261204-192141", "train_gate_234"),
         "dev": ("20261204-172005", "dev")}
TASKS = {LEV: "task1", DOM: "task2a", DRV: "task2b", INT: "task3"}

# 旧复核清单固定其余静态来源。另固定新增的开发预测和三组复核缓存。
DEEPSEEK_DEV = {
    "config.json": "b823edc648c66ef37e3ff288b434b701e8be4686f1a92b9c100dba1b6a9d3e20",
    "predictions.jsonl": "38dc9c70e61a720355e2fcc35713eaa5c44ae2fb87b946691891c13b5fe515b1",
}
CACHE = {  # inputs.json, impact.jsonl, mandate.jsonl
    "tune": ("ead9bfdd044ce211a5a06d009b67a56dc4d17e0d595c1b4eb9e46866826d3db4",
             "3f87d0dbc7bb9123b2d8f4e1751cf30e3cec840ee53bd7c10eb735571ce23e83",
             "303c176f5f98b12a7b0c537f82d9a0b8c640ddc833d7f1fd0634634b2d1f665e"),
    "gate": ("2f041ba944e7ca563931c33f51fd28751136d0c0fe95d357b6c4832f1e3015d4",
             "cf445110d25af3fc346888f1034c53123fe082a595cf64050f0650d05a1a4166",
             "cf9f1e7157c595f3bc9d27d6e12ab4b8b939c8ce9af265d7f1c436b02bc27818"),
    "dev": ("fe872cc1c78e8e1e695affe0b622897a1a8b514d6d1bb1d4de1920d47e17395a",
            "2527435c9b3d98f3af744aadd74b29281a085673d3aa228401d3eb5f5dcb4396",
            "fd5c377c44d3952d0b4803a83e5b94e05d9990cdfea7409dee514e57094682c8"),
}


def required(x):
    return x["plain"] != "Proceed" or max(x["opus"], x["haiku"], x["astra"]) > 1


def attach(x, i, cache):
    active = required(x)
    for view in ("impact", "mandate"):
        x[view] = None
        if active:
            check((view, i) in cache, "Missing triggered " + view)
            row = cache[view, i]
            facts = {k: row[k] for k in (LEV, DOM, DRV)}
            validate_prediction(facts)
            check(decide(facts[LEV], facts[DOM], facts[DRV])[0] == row[INT], "Review decision mismatch")
            x[view] = {**facts, INT: row[INT]}


def column(inputs, folder, field, split, ids):
    cfg = inputs.read(folder / "config.json")
    settings = cfg.get("settings", {})
    check(cfg["task"] == TASKS[field] and cfg["split"] == split and cfg["run_id"] == folder.name
          and folder.parent.name.startswith("zero-shot-") and "@" not in cfg.get("prompt", "")
          and cfg.get("strategy", "zero-shot") == "zero-shot" and not cfg.get("selection")
          and not cfg.get("severity_gate") and not settings.get("severity_gate")
          and settings.get("gate_rule", "model") == "model", "Expected static source: " + str(folder))
    inputs.source(cfg["prompt_file"])
    check(inputs.files[cfg["prompt_file"]] == cfg["prompt_sha256"], "Prompt hash mismatch")
    rows = by_id(inputs.source(folder / "predictions.jsonl"))
    check(ids <= rows.keys() and not ids.intersection(cfg.get("excluded_ids", [])), "Coverage mismatch")
    for i in ids:
        check(rows[i].keys() == {"example_id", field}, "Unexpected prediction fields")
        if field == INT:
            check(rows[i][field] in INTERVENTIONS, "Invalid intervention")
        else:
            validate_prediction({field: rows[i][field]}, TASKS[field])
    return {i: rows[i][field] for i in ids}


def load():
    """返回训练、开发、训练折号和相对项目根目录记录的 SHA-256 文件摘要。"""
    inputs = sources.FrozenInputs()
    inputs.source(Path(__file__).resolve())
    for path in (Path(review.__file__), Path(review.cli.__file__), "src/common.py",
                 "harness/policy.py", "data/policies/illustrative-v1.json"):
        inputs.source(path)
    pinned = {}
    for phase, hashes in CACHE.items():
        folder = review.OUT / phase
        for name, digest in zip(("inputs.json", "impact.jsonl", "mandate.jsonl"), hashes):
            path = inputs.source(folder / name)
            check(inputs.files[str(path.relative_to(ROOT))] == digest, "Changed review cache: " + str(path))
        pinned.update(inputs.read(folder / "inputs.json")["sources"])
    for name, digest in DEEPSEEK_DEV.items():
        pinned[str(Path("results") / held.DS / DEV["deepseek"][1] / name)] = digest

    train_ids = set(inputs.ids["tune"]) | set(inputs.ids["gate"])
    folds = {i: inputs.folds[i] for i in sorted(train_ids)}
    rows = {i: {} for i in sorted(train_ids)}
    dev = {i: {} for i in inputs.ids["dev"]}
    check(len(rows) == 434 and len(dev) == 143 and rows.keys().isdisjoint(dev)
          and set(folds.values()) == set(range(5)), "Unexpected cross-fit partitions")
    for table, mapping, split in ((rows, TRAIN, "train-cv"), (dev, DEV, "dev")):
        for name, (model, path, field) in mapping.items():
            values = column(inputs, Path("results") / model / path, field, split, set(table))
            for i, x in table.items():
                x[name] = values[i]
    for phase, (run, split) in ASTRA.items():
        table = dev if phase == "dev" else rows
        ids = set(inputs.ids[phase])
        values = column(inputs, Path("results") / held.ASTRA / "task1/zero-shot-facts-v5" / run,
                        LEV, split, ids)
        # 旧清单仅在 load 内用于验证缓存来源。丢弃旧特征，独立计算本次触发条件。
        _, cache = review.load(phase)
        for i in sorted(ids):
            table[i]["astra"] = values[i]
            attach(table[i], i, cache)
            check(table[i].keys() == {*TRAIN, "astra", "impact", "mandate"}, "Unexpected feature keys")
    for path, digest in inputs.files.items():
        if path.startswith("results/") and path.endswith(("/config.json", "/predictions.jsonl")):
            check(pinned.get(path) == digest, "Unverified static input: " + path)
    return rows, dev, folds, dict(sorted(inputs.files.items()))
