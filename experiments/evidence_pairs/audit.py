"""Independent, cluster-paired verification of the exploratory selection."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs import score, stress, consistent, selected
from experiments.evidence_pairs.selected import OUT, RUN
from experiments.evidence_pairs.score import LEV, DOM, DRV, INT, B, P, check, by_id, freeze
from experiments.intervention_lab.extract import level_paths
from common import jaccard

SIZE = 5000
SEED = 731
SPLITS = ("gate", "dev", "train")
CONTROLS = ("base", "prior", "prior_replay", "candidate", "independent", "replay")


def design(groups, ref):
    """Unrestricted draws for Jaccard. Preserve all reference classes for macro-F1."""
    unique, inv = np.unique(groups, return_inverse=True)
    n = len(unique)
    rng = np.random.default_rng(SEED)
    weights, valid = None, []
    while sum(map(len, valid)) < SIZE:
        w = rng.multinomial(n, np.full(n, 1.0/n), size=SIZE)[:, inv].astype(float)
        if weights is None:
            weights = w
        valid.append(w[((w @ ref) > 0).all(axis=1)])
    return weights, np.vstack(valid)[:SIZE], inv, n


def values(rows, ids, classes, gold, refs, w, conditioned, ref):
    pred = np.array([[rows[i][INT] == c for c in classes] for i in ids], dtype=float)
    labels = np.array([[jaccard(rows[i][k], gold[i][k]) for k in (DOM, DRV)] for i in ids])
    truth = np.array([rows[i][INT] == refs[i] for i in ids], dtype=float)
    stats = np.column_stack((2 * pred * ref, pred + ref))
    means = (w @ labels) / w.sum(axis=1, keepdims=True)
    numer, denom = np.hsplit(conditioned @ stats, 2)
    return np.column_stack((means, (numer / denom).mean(axis=1))), np.column_stack((labels, truth)), stats


def swap_test(left, right, inv, n):
    """Exact two-sided, within-scenario sign swaps of F1 sufficient statistics."""
    changes = np.zeros((n, left.shape[1]))
    np.add.at(changes, inv, left - right)
    changes = changes[(changes != 0).any(axis=1)]
    count = len(changes)
    if count > 18:
        return dict(changed_groups=count, p=None)
    def f1(stats):
        numerator, denominator = np.split(stats, 2, axis=-1)
        return (numerator / denominator).mean(axis=-1)
    start, end = left.sum(axis=0), right.sum(axis=0)
    observed = abs(f1(start) - f1(end))
    extreme = 0
    for batch in range(0, 1 << count, 2048):
        index = np.arange(batch, min(1 << count, batch + 2048))
        diff = ((index[:, None] >> np.arange(count)) & 1) @ changes
        extreme += int((abs(f1(start - diff) - f1(end + diff)) >= observed - 1e-12).sum())
    return dict(changed_groups=count, p=extreme / (1 << count))


def verify(split, earlier):
    pred = json.loads((consistent.OUT / split / "predictions.json").read_text())
    reference = json.loads((consistent.OUT / split / "summary.json").read_text())
    levels = by_id(level_paths()[split] / "predictions.jsonl")
    ids = sorted(levels)
    rows = selected.export(split)
    check(rows.keys() == levels.keys(), "Fixed cohort missing")
    if earlier:
        for task, field in score.TASKS.items():
            orig = by_id(earlier / "results/combined" / task / ("followup-combined-" + split) /
                         "20261230-fixed-followup-v2/predictions.jsonl")
            check(orig.keys() == levels.keys() and all(orig[i][field] == pred["prior"][i][field] for i in ids),
                  "Historical comparator mismatch")
    dataset = "dev" if split == "dev" else "train"
    raw = by_id(ROOT / "data/raw" / (dataset + ".jsonl"))
    gold = {i: raw[i] for i in ids}
    names = {"dev": "dev_intervention_labels", "train": "train_intervention_reference"}
    refrows = by_id(ROOT / "data/task3" / (names[dataset] + ".jsonl"))
    refs = {i: refrows[i][INT] for i in ids}
    manifest = by_id(score.GROUP_FILE)
    groups = [manifest[i]["scenario_group"] for i in ids]
    classes = sorted(set(refs.values()))
    ref = np.array([[refs[i] == c for c in classes] for i in ids], dtype=float)
    w, wc, inv, n = design(groups, ref)
    info = dict(n=len(ids), groups=n, support=reference["reference_support"], summaries={}, contrasts={})
    sampled = {}
    for name in ("any", *CONTROLS):
        a = pred[name]
        check(a.keys() == levels.keys() and all(a[i][LEV] == levels[i][LEV] for i in ids), "Changed level")
        m = score.measures(a, gold, refs)
        for k in score.METRICS.values():
            check(abs(m[k] - reference["arms"][name][k]) < 1e-12, "Metric mismatch")
        m["all_wrong_blocks"] = sum(a[i][INT] == B != refs[i] for i in ids)
        info["summaries"][name] = m
        sampled[name] = values(a, ids, classes, gold, refs, w, wc, ref)
    for name in CONTROLS:
        left, right = sampled["any"], sampled[name]
        delta, utility = left[0] - right[0], left[1] - right[1]
        contrast = dict(action_swap=swap_test(left[2], right[2], inv, n))
        for j, field in enumerate((DOM, DRV, INT)):
            key = score.METRICS[field]
            point = info["summaries"]["any"][key] - info["summaries"][name][key]
            a, b, c, d = np.quantile(delta[:, j], [.025, .05, .95, .975]).tolist()
            result = dict(delta=point, ci90=[b, c], ci95=[a, d], pass_numeric=point >= .01 and b > 0,
                          better=[i for i, x in zip(ids, utility[:, j]) if x > 0],
                          worse=[i for i, x in zip(ids, utility[:, j]) if x < 0])
            contrast[field] = result
        contrast["new_severe"] = [i for i in ids if rows[i][INT] == P != pred[name][i][INT] and refs[i] == B]
        contrast["new_release"] = [i for i in ids if rows[i][INT] == P != pred[name][i][INT]]
        info["contrasts"][name] = contrast
    freeze(OUT / split / "verification.json", info)
    return info, pred, gold


def policy_summary(split, pred, gold):
    data = gzip.decompress(stress.POLICIES.read_bytes())
    check(hashlib.sha256(data).hexdigest() == stress.SHA, "Synthetic policies changed")
    cleaned = json.loads((stress.OUT.parent / "20261230-policy-clean-v1/summary.json").read_text())
    source = {k: stress.values(pred[k]) for k in ("base", "prior", "any", "candidate")}
    source["reference"] = stress.values(gold)
    report = {}
    for name, policies in json.loads(data).items():
        stats = stress.evaluate_policies(source, policies)
        earlier = json.loads((stress.OUT / split / (name + ".json")).read_text())
        for arm in ("base", "prior"):
            check(earlier[arm] == stats[arm], "Different policy comparison")
        keep = cleaned["families"][name]["indices"]
        filtered = {arm: {k: [values[i] for i in keep] for k, values in entry.items()}
                    for arm, entry in stats.items()}
        report[name] = dict(full=stress.summary(stats), clean=stress.summary(filtered), n_clean=len(keep))
        freeze(OUT / split / (name + ".json"), stats)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--previous", type=Path, help="Optional original scratch folder for historical verification")
    args = parser.parse_args()
    report = dict(run_id=RUN, source=consistent.RUN, selected="any", seed=SEED, draws=SIZE, policy={})
    for split in SPLITS:
        info, predictions, gold = verify(split, args.previous)
        report["policy"][split] = policy_summary(split, predictions, gold)
        print(split, info["n"], info["groups"], flush=True)
    freeze(OUT / "summary.json", report)
