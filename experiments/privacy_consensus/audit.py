"""独立核对原始披露复核前的对照，只向标准输出写汇总。"""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from experiments.privacy_consensus import score
from experiments.privacy_disclosure.score import domain_change


def audit(split):
    raw = score.ROOT / score.HISTORY / split
    original = {name: score.by_id(raw / f"{name}.jsonl") for name in ("astra", "specialist", "omission")}
    baseline = score.ROOT / score.COMBINED / "task3" / f"review-baseline-{split}" / "20261230-review-v1"
    opus = score.column(score.by_id(baseline / "predictions.jsonl"), "intervention")
    groups = score.by_id(score.ROOT / "data/raw/split_manifest.jsonl")
    arms = {"before": Path(f"disclosure-omission-before-{split}") / score.HISTORY.name,
            **{k: Path(f"consensus-{k}-{split}") / score.RUN for k in ("material", "privacy", "agreement")}}
    facts, decisions, scores = {}, {}, {}
    for name, suffix in arms.items():
        path = score.ROOT / score.COMBINED / "task3" / suffix
        facts[name] = score.by_id(path / "facts.jsonl")
        decisions[name] = score.column(score.by_id(path / "predictions.jsonl"), "intervention")
        score.restore_omission(score.column(facts[name], "intervention"), opus, decisions[name])
        scores[name] = {}
        for task, field, metric in (("task2a", "risk_domains", "task2a_mean_jaccard"),
                                    ("task3", "intervention", "task3_macro_f1")):
            folder = score.ROOT / score.COMBINED / task / suffix
            config = json.loads((folder / "config.json").read_text())
            if name == "before" and task == "task3":
                gold = score.by_id(score.ROOT / config["data_file"])
                refs = {i: score.policy_label(gold[i]) for i in sorted(opus)}
            pred = score.column(score.by_id(folder / "predictions.jsonl"), field)
            expected = decisions[name] if task == "task3" else score.column(facts[name], field)
            score.require(pred == expected, "Saved intervention or domain mismatch")
            with TemporaryDirectory() as tmp:
                values = score.evaluator_run(Path(tmp) / "check", config, field, pred)
            score.require(values == json.loads((folder / "metrics.json").read_text()), "Rescoring mismatch")
            scores[name][metric] = values[metric]
    score.require(facts["before"] == original["omission"], "Pre-disclosure baseline mismatch")
    score.require(decisions["privacy"] == decisions["agreement"], "Different policy decisions")
    for name in ("privacy", "agreement"):
        for i, row in facts["material"].items():
            match = all(original[k][i]["risk_severity"] == 1 and original[k][i]["risk_domains"] == score.NO_HARM
                        for k in ("astra", "specialist"))
            expected = row
            if match and (name == "agreement" or row["risk_domains"] == [score.PRIVACY]):
                expected = dict(row, risk_severity=1, risk_domains=score.NO_HARM,
                                risk_drivers=score.NO_DRIVER, intervention=score.PROCEED)
            score.require(facts[name][i] == expected, "Rule drift")
    change = score.compare(decisions["privacy"], decisions["before"], refs, groups)
    target = score.targets(original["omission"], gold)
    other = refs.keys() - target
    return dict(scores=scores, task3_vs_before=change,
                task2a_vs_before=domain_change(score.column(facts["before"], "risk_domains"),
                                               score.column(facts["privacy"], "risk_domains"), gold, groups),
                target=score.safety(decisions["privacy"], decisions["before"], refs, target),
                other=score.safety(decisions["privacy"], decisions["before"], refs, other))


if __name__ == "__main__":
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    print(json.dumps({s: audit(s) for s in score.SIZES}, indent=2))
