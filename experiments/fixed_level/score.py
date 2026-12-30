"""Score frozen interventions and labels. Only --write publishes the staged outputs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import load_jsonl
from experiments.evidence_calibration import score as evidence
from experiments.fixed_level.data import OUT, RUN, digest
from experiments.group_holdout import score as holdout
from experiments.static_crossfit.score import absolute
from experiments.task2b_gpt_prompt.score import by_id, evaluator_run
from experiments.task3_review.score import finish, policy_label
from harness.policy import DEFAULT_POLICY

FILES = {"tune": ("data/raw/train_tune_01.jsonl", holdout.REFERENCE), **evidence.FILES}
SIZES = {"tune": 181, **evidence.SIZES}
SPLITS = {"tune": "train_tune_01", "gate": "train-cv", "dev": "dev"}
EXTRA_PAIRS = (
    ("static_candidate", "static"),
    *((name, "replay") for name in ("replay_domain", "replay_driver", "replay_labels")),
    *(("candidate", name) for name in ("strong", "labels", "driver_judge", "domain_judge", "judge", "replay_labels")),
)


def pairs(arms):
    """Additional arms get the same comparison to base as the original arms."""
    return ([(name, "base") for name in sorted(arms) if name != "base"]
            + [(a, b) for a, b in EXTRA_PAIRS if a in arms and b in arms])


def partitions(split, ids, gold, manifest):
    expected_split = "dev" if split == "dev" else "train"
    if (len(ids) != SIZES[split] or any(i not in gold or i not in manifest
            or manifest[i]["split"] != expected_split or not manifest[i]["scenario_group"] for i in ids)):
        raise ValueError(f"{split}: invalid evaluation cohort")
    if split == "dev":
        if set(ids) != gold.keys():
            raise ValueError("Incomplete development set")
        return {}
    expected = json.loads((ROOT / evidence.COHORT).read_text())["ids"][split]
    index = json.loads((ROOT / evidence.FOLDS).read_text())["folds"]
    folds = {str(f): [] for f in ((0, 1) if split == "tune" else (2, 3, 4))}
    groups = {}
    for i in ids:
        f = str(index.get(i))
        if f not in folds or groups.setdefault(manifest[i]["scenario_group"], f) != f:
            raise ValueError(f"{split}: invalid fold or scenario overlap")
        folds[f].append(i)
    if sorted(ids) != sorted(expected) or not all(folds.values()):
        raise ValueError(f"{split}: wrong frozen cohort")
    return folds


def score_arm(dest, split, name, rows, gold, refs, config):
    # Match the official evaluator's summation order, including after exclusions.
    stats = absolute(rows, gold, refs, [i for i in gold if i in rows])
    for task, field in holdout.FIELDS.items():
        folder = Path("results/combined") / task / f"fixed-{name}-{split}" / config["run_id"]
        cfg = dict(config, task=task, arm=name)
        if task == "task3":
            cfg.update(policy_id=DEFAULT_POLICY, reference_file=FILES[split][1])
        metrics = evaluator_run(dest / folder, cfg, field, {i: row[field] for i, row in rows.items()})
        if (not metrics["complete"] or metrics["n_success"] != len(rows)
                or any(stats[k] != v for k, v in metrics.items() if k.startswith(task + "_"))):
            raise ValueError(f"Incomplete or inconsistent evaluation at {folder}")
        stats[task + "_path"] = str(folder)
    return stats


def support(ids, refs, manifest):
    return dict(n=len(ids), groups=len({manifest[i]["scenario_group"] for i in ids}),
                support=Counter(refs[i] for i in ids))


def comparisons(arms, scores, gold, refs, manifest, folds):
    values = {a: {i: evidence.values(r, gold[i]) for i, r in rows.items()} for a, rows in arms.items()}
    draws, attempts = evidence.bootstrap(values, refs, manifest)
    results = {}
    for name, control in pairs(arms):
        new, old = values[name], values[control]
        change = evidence.compare(new, old, refs, list(refs))
        for task, metric in holdout.METRICS.items():
            gaps = sorted(x - y for x, y in zip(draws[name][task], draws[control][task]))
            n = len(gaps)
            change[task].update(delta=scores[name][metric] - scores[control][metric], accepted=n,
                                attempted=attempts if task == "task3" else n,
                                ci90=[gaps[int(q*n)] for q in (.05, .95)],
                                ci95=[gaps[int(q*n)] for q in (.025, .975)])
        change["by_fold"] = {f: {**support(part, refs, manifest), **evidence.compare(new, old, refs, part)}
                             for f, part in folds.items()}
        results[f"{name}_vs_{control}"] = change
    return results


def stage(dest, split, folder=OUT, run=RUN):
    """Create a repository-relative output tree inside dest, including for later frozen runs."""
    if split not in FILES or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", run):
        raise ValueError("Invalid split or run ID")
    folder = (ROOT / folder).resolve().relative_to(ROOT.resolve())
    source = folder / split / "predictions.jsonl"
    arms = holdout.index(load_jsonl(ROOT / source))
    frozen = ROOT / folder / "inputs.json"
    if not frozen.exists():
        frozen = OUT / "inputs.json"
    levels = json.loads(frozen.read_text())["levels"][split]
    for name, rows in arms.items():
        if rows.keys() != levels.keys() or any(type(levels[i]) is not int or
                                               row["risk_severity"] != levels[i] for i, row in rows.items()):
            raise ValueError(f"{split}/{name}: changed Task 1 levels or coverage")

    gold, stored, manifest = (by_id(ROOT / p) for p in (*FILES[split], holdout.MANIFEST))
    ids = list(arms["base"])
    folds = partitions(split, ids, gold, manifest)
    refs = {i: policy_label(gold[i]) for i in ids}
    if any(i not in stored or stored[i]["intervention"] != ref for i, ref in refs.items()):
        raise ValueError(f"{split}: policy reference mismatch")
    config = dict(run_id=run, model="combined", evaluation_subset=split, split=SPLITS[split],
                  data_file=FILES[split][0], excluded_ids=sorted(gold.keys() - levels.keys()),
                  source=str(source), source_sha256=digest(ROOT / source), inputs_sha256=digest(frozen))
    scores = {a: score_arm(dest, split, a, rows, gold, refs, config) for a, rows in arms.items()}
    summary = dict(run_id=run, split=split, policy_id=DEFAULT_POLICY, **support(ids, refs, manifest),
                   arms=scores, comparisons={}, by_fold={})
    if split != "tune":
        summary["bootstrap"] = dict(unit="scenario_group", seed=731, task3_require_all_reference_classes=True)
        summary["comparisons"] = comparisons(arms, scores, gold, refs, manifest, folds)
        for f, part in folds.items():
            stats = {a: absolute(rows, gold, refs, part) for a, rows in arms.items()}
            summary["by_fold"][f] = dict(**support(part, refs, manifest), arms=stats)
    target = dest / source.parent / "summary.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x") as stream:
        json.dump(summary, stream, indent=2)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=tuple(FILES))
    parser.add_argument("--write", action="store_true", help="Publish once, never replace a saved score.")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        for split in ((args.split,) if args.split else ("gate", "dev")):
            stage(Path(tmp), split)
        finish(Path(tmp), args.write)
    print("Wrote" if args.write else "Verified", RUN, args.split or "gate and dev")


if __name__ == "__main__":
    main()
