"""Stage 0 of docs/factor-decomposition/01-task1.md: profile the Task 1 baseline. No model call.

For a baseline run (default reason-v4 on train_evolve) writes confusion matrix, per-level
recall, predicted-level distribution and the boundary error lists. With --repeat-run (the same
prompt rerun on the same split) it also reports the noise floor tau = items whose answer changed.

    .venv/bin/python src/task1_baseline_profile.py \
        --run results/_smoke/task1/zero-shot-reason-v4/20261110-061504 \
        [--repeat-run results/_smoke/task1/zero-shot-reason-v4/<rerun_id>]
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from factor_common import RESULTS, load_predictions, load_split, read_json, write_json

LEVELS = (1, 2, 3, 4, 5)


def profile(pred, gold):
    ids = sorted(set(pred) & set(gold))
    cm = Counter((gold[i], pred[i]) for i in ids)
    n_gold = Counter(gold[i] for i in ids)
    n_pred = Counter(pred[i] for i in ids)
    failed = [i for i in ids if pred[i] is None]
    if failed:                       # src/evaluate.py scores only valid predictions; say so loudly
        print(f"warning: {len(failed)} items without a prediction are excluded from MAE")
    scored = [i for i in ids if pred[i] is not None]
    mae = sum(abs(gold[i] - pred[i]) for i in scored) / len(scored)
    recall = {g: (cm[(g, g)] / n_gold[g] if n_gold[g] else None) for g in LEVELS}
    errors = {f"{g}->{p}": sorted(i for i in ids if gold[i] == g and pred[i] == p)
              for g in LEVELS for p in LEVELS if g != p and cm[(g, p)]}
    return {
        "n": len(ids),
        "n_failed": len(failed),
        "mae": round(mae, 4),
        "confusion": {str(g): {str(p): cm[(g, p)] for p in LEVELS} for g in LEVELS},
        "recall": recall,
        "gold_dist": {str(k): n_gold[k] for k in LEVELS},
        "pred_dist": {str(k): n_pred[k] for k in LEVELS},
        "errors": errors,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run", default="results/_smoke/task1/zero-shot-reason-v4/20261110-061504")
    p.add_argument("--repeat-run", help="second run of the same prompt and split, for tau")
    p.add_argument("--out", help="output dir (default results/factor/task1/<ts>-baseline)")
    args = p.parse_args()

    run = Path(args.run)
    cfg = read_json(run / "config.json")
    split = cfg["split"]
    gold = {k: r["risk_severity"] for k, r in load_split(split).items()}
    pred = load_predictions(run)
    rep = {"run": str(run), "version": cfg.get("version"), "split": split, **profile(pred, gold)}

    if args.repeat_run:
        pred2 = load_predictions(args.repeat_run)
        common = sorted(set(pred) & set(pred2))
        changed = [i for i in common if pred[i] != pred2[i]]
        loss_changed = [i for i in changed if abs(pred[i] - gold[i]) != abs(pred2[i] - gold[i])]
        rep["noise"] = {"repeat_run": args.repeat_run, "n": len(common), "tau": len(changed),
                        "tau_loss_changed": len(loss_changed),
                        "mae_repeat": profile(pred2, gold)["mae"], "changed_ids": changed}

    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    out = Path(args.out) if args.out else RESULTS / f"{ts}-baseline"
    write_json(out / "baseline.json", rep)

    lines = [f"# Task 1 baseline profile", "", f"run: `{run}` ({rep['version']}, {split}, n={rep['n']})",
             f"MAE: {rep['mae']}", "", "| gold \\ pred | " + " | ".join(map(str, LEVELS)) + " | recall |",
             "|---" * (len(LEVELS) + 2) + "|"]
    for g in LEVELS:
        row = rep["confusion"][str(g)]
        r = rep["recall"][g]
        lines.append(f"| {g} | " + " | ".join(str(row[str(x)]) for x in LEVELS)
                     + f" | {'' if r is None else f'{r:.3f}'} |")
    lines += ["", f"gold dist: {rep['gold_dist']}", f"pred dist: {rep['pred_dist']}"]
    if "noise" in rep:
        nz = rep["noise"]
        lines.append(f"noise floor: tau={nz['tau']} / {nz['n']} (loss changed: {nz['tau_loss_changed']}), "
                     f"repeat MAE {nz['mae_repeat']}")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
