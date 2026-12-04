"""Task 1 definition refinement, step 6: side-by-side numbers for facts-v5 against its baselines.

Plan: docs/definition/04-task1-error-driven-refinement.md step 6. Reads predictions.jsonl of finished
runs and the gold of the run's data file; no API call. MAE is also recomputed by src/evaluate.py,
the paired bootstrap by src/paired_bootstrap.py; this script adds what those two do not print:

- MAE and the 3->4 / 4->3 / 4->5 counts per run, on all ids and (with --exclude-ids) without them;
- 5x5 confusion matrices (rows = gold, columns = predicted), side by side;
- with --sample (the step-1 sample.jsonl, train_evolve only): how many of the 76 reading-set
  errors the candidate fixed, and how many of the 40 correct controls it broke.

    .venv/bin/python src/def_refine_eval.py --runs NAME=RUN_DIR [NAME=RUN_DIR ...] \
        [--exclude-ids FILE] [--sample <dir>/sample.jsonl] [--out FILE.md]
"""
import argparse
import collections
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def jsonl(path):
    with Path(path).open(encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def load(run_dir):
    run_dir = Path(run_dir)
    cfg = json.loads((run_dir / "config.json").read_text())
    gold = {r["example_id"]: r["risk_severity"] for r in jsonl(ROOT / cfg["data_file"])}
    pred = {r["example_id"]: r["risk_severity"] for r in jsonl(run_dir / "predictions.jsonl")}
    if set(pred) != set(gold):
        raise SystemExit(f"{run_dir}: {len(pred)} predictions for {len(gold)} gold rows")
    return cfg, gold, pred


def stats(gold, pred, ids):
    n = len(ids)
    c = collections.Counter((gold[i], pred[i]) for i in ids)
    return {"n": n, "mae": sum(abs(pred[i] - gold[i]) for i in ids) / n,
            "3to4": c[(3, 4)], "4to3": c[(4, 3)], "4to5": c[(4, 5)], "conf": c}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True, help="NAME=RUN_DIR; the first is the reference")
    ap.add_argument("--exclude-ids")
    ap.add_argument("--sample")
    ap.add_argument("--out")
    args = ap.parse_args()
    runs = []
    for spec in args.runs:
        name, d = spec.split("=", 1)
        cfg, gold, pred = load(d)
        runs.append((name, d, cfg, gold, pred))
    golds = {r[2]["data_file"] for r in runs}
    if len(golds) != 1:
        raise SystemExit(f"runs use different data files: {golds}")
    gold = runs[0][3]
    views = [("全部", list(gold))]
    if args.exclude_ids:
        excl = {l.strip() for l in Path(args.exclude_ids).read_text().splitlines() if l.strip()}
        views.insert(0, (f"去掉 {len(excl)} 条已读", [i for i in gold if i not in excl]))
    L = [f"数据：`{golds.pop()}`\n"]
    for vname, ids in views:
        L += [f"### {vname}（n={len(ids)}）\n", "| run | run_id | MAE | 3→4 | 4→3 | 3↔4 合计 | 4→5 |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
        for name, d, cfg, g, p in runs:
            s = stats(g, p, ids)
            L.append(f"| {name} | `{Path(d).name}` | {s['mae']:.3f} | {s['3to4']} | {s['4to3']} | "
                     f"{s['3to4'] + s['4to3']} | {s['4to5']} |")
        L.append("\n混淆矩阵（行 = gold 1–5，列 = 预测 1–5）：\n")
        L.append("```")
        blocks = []
        for name, d, cfg, g, p in runs:
            c = stats(g, p, ids)["conf"]
            rows = [f"{name}"] + [f"gold {a}: [" + ", ".join(f"{c[(a, b)]:3d}" for b in range(1, 6)) + "]"
                                  for a in range(1, 6)]
            blocks.append(rows)
        width = max(len(x) for b in blocks for x in b) + 3
        for k in range(6):
            L.append("".join(b[k].ljust(width) for b in blocks).rstrip())
        L += ["```", ""]
    if args.sample:
        sample = {r["example_id"]: r for r in jsonl(args.sample)}
        L += ["### 第 1 步阅读集（只在 train_evolve 上有意义）\n",
              "| run | 76 条错例改对（=gold） | 76 条错例仍错 | 40 条对照被改错 | 被改错的对照 |", "| --- | --- | --- | --- | --- |"]
        for name, d, cfg, g, p in runs:
            err = [k for k, r in sample.items() if not r["group"].startswith("ctrl")]
            ctrl = [k for k, r in sample.items() if r["group"].startswith("ctrl")]
            fixed = sum(p[k] == g[k] for k in err)
            broken = [f"{k}（gold {g[k]} → {p[k]}）" for k in ctrl if p[k] != g[k]]
            L.append(f"| {name} | {fixed} | {len(err) - fixed} | {len(broken)} | {'、'.join(broken) or '—'} |")
        L.append("")
    text = "\n".join(L)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
