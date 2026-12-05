"""Stage 2 kill test (docs/factor-decomposition/01-task1.md §4 stage 2): can factors separate
gold 3 from gold 4? No model call; pure Python (no sklearn in .venv).

Nested design. Fold k is scored by the factor table whose schema was proposed WITHOUT fold k's
gold labels (factor_propose.py --holdout-fold k). For each outer fold k:
  1. train items = gold-3/4 items of the other four folds, features from table k;
  2. choose tree depth by inner leave-one-fold-out over those four folds (ties -> shallower);
  3. fit at that depth, predict fold k  -> out-of-fold (OOF) prediction.
Same nesting for the logistic-regression control and for the placebo (gold labels shuffled
before step 1, whole procedure repeated --placebo times).

Compared on the same items with the baseline runs (default: the three reason-v4 train_evolve
runs, which flip 3<->4 on ~29% of these items between reruns) and their majority vote, as a binary
"level >= 4?" decision. Significance: exact McNemar test on the paired right/wrong outcomes,
against every baseline; GO needs all of them below 0.05.

    .venv/bin/python src/fit_ordinal_trees.py --out <run>/stage2 \
        --fold-table 0:<run>/fold0/factor_candidates_v2.json:<run>/fold0/table_v2/factors.jsonl \
        ... (one per fold 0..4) \
        [--keep 0:<run>/fold0/reliability_v2/reliability.json ...] \
        [--test-fold-table k:schema:factors ...]   # variant B1: fit on table k, score fold k
                                                   # with another table (e.g. deepseek-extracted)
"""
import argparse
import json
import math
import random
from collections import Counter
from pathlib import Path

from factor_common import NA, UNCERTAIN, load_folds, load_predictions, load_split, read_json, write_json


DEFAULT_BASELINES = [f"results/_smoke/task1/zero-shot-reason-v4/{r}"
                     for r in ("20261110-061504", "20261115-103226", "20261115-103358")]


# ---------- data ----------

def parse_fold_arg(values, n_parts):
    out = {}
    for v in values or []:
        parts = v.split(":")
        if len(parts) != n_parts:
            raise SystemExit(f"bad fold argument {v!r}")
        out[int(parts[0])] = parts[1:] if n_parts > 2 else parts[1]
    return out


def encode(answer, levels):
    """Level name -> index; a number (two-reader mean from factor_consensus.py --merge mean) is
    kept as is, e.g. 1.5 = one reader at level 1 and the other at level 2."""
    if isinstance(answer, (int, float)) and not isinstance(answer, bool):
        return float(answer)
    if answer == NA:
        return 0
    if answer == UNCERTAIN:
        return None
    return levels.index(answer)


def single_reader_ids(factors_path):
    with Path(factors_path).open(encoding="utf-8") as fh:
        return {r["example_id"] for r in map(json.loads, filter(str.strip, fh)) if r.get("single_reader")}


def drops_for(specs, k):
    """Factor ids to drop in fold k from --drop-factor specs ('k:id' or bare 'id')."""
    out = set()
    for spec in specs:
        fold, sep, fid = spec.partition(":")
        if not sep:
            out.add(spec)
        elif fold.isdigit() and int(fold) == k:
            out.add(fid)
    return out


def load_table(schema_path, factors_path, keep=None, drop=()):
    """-> (factor order {id: [levels]}, {example_id: {id: int index or None}}).

    not_applicable -> 0 (the factor adds no risk: same side as the lowest level, a fixed rule);
    uncertain -> None (missing; each split learns which side it goes to)."""
    schema = read_json(schema_path)
    order = {f["id"]: f["levels"] for f in schema["factors"]
             if (keep is None or f["id"] in keep) and f["id"] not in drop}
    X = {}
    with Path(factors_path).open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            X[r["example_id"]] = {fid: encode(r["factors"].get(fid, UNCERTAIN), lv)
                                  for fid, lv in order.items()}
    return schema, order, X


# ---------- decision tree (binary, Gini, ordinal thresholds, learned missing direction) ----------

def gini(pos, n):
    if n == 0:
        return 0.0
    p = pos / n
    return 2 * p * (1 - p)


def fit_tree(X, y, order, depth, min_leaf, prior):
    n, pos = len(y), sum(y)
    leaf = {"leaf": True, "n": n, "pos": pos, "pred": int(pos / n > 0.5) if n and pos * 2 != n else prior}
    if depth == 0 or n < 2 * min_leaf or pos in (0, n):
        return leaf
    best, base = None, gini(pos, n)
    for fid, levels in order.items():
        vals = sorted({X[i][fid] for i in range(n) if X[i][fid] is not None})
        for t in vals[1:]:                      # split "value >= t"; halves appear with mean tables
            hi = [i for i in range(n) if X[i][fid] is not None and X[i][fid] >= t]
            lo = [i for i in range(n) if X[i][fid] is not None and X[i][fid] < t]
            miss = [i for i in range(n) if X[i][fid] is None]
            for miss_hi in (False, True):
                R = hi + miss if miss_hi else hi
                L = lo if miss_hi else lo + miss
                if len(R) < min_leaf or len(L) < min_leaf:
                    continue
                pr, pl = sum(y[i] for i in R), sum(y[i] for i in L)
                g = base - (len(R) * gini(pr, len(R)) + len(L) * gini(pl, len(L))) / n
                if g > 1e-12 and (best is None or g > best[0] + 1e-12):
                    best = (g, fid, t, miss_hi, L, R)
                if not miss:
                    break                       # both directions identical
    if best is None:
        return leaf
    _, fid, t, miss_hi, L, R = best
    sub = lambda idx: fit_tree([X[i] for i in idx], [y[i] for i in idx], order, depth - 1, min_leaf, prior)
    return {"leaf": False, "fid": fid, "t": t, "miss_hi": miss_hi, "n": n, "pos": pos,
            "lo": sub(L), "hi": sub(R)}


def predict_tree(node, x):
    while not node["leaf"]:
        v = x.get(node["fid"])
        go_hi = node["miss_hi"] if v is None else v >= node["t"]
        node = node["hi"] if go_hi else node["lo"]
    return node["pred"]


def render_tree(node, order, indent=""):
    if node["leaf"]:
        return [f"{indent}-> {'>=4' if node['pred'] else '<=3'}  ({node['pos']}/{node['n']} gold 4)"]
    lv, t = order[node["fid"]], node["t"]
    if float(t).is_integer():
        cond = f"{node['fid']} >= {lv[int(t)]}"
    else:                                       # mean table: one reader at floor, the other at ceil
        cond = f"{node['fid']} mean >= {t} (one reader {lv[int(t)]}, the other {lv[int(t) + 1]} or higher)"
    miss = "uncertain counts as yes" if node["miss_hi"] else "uncertain counts as no"
    return ([f"{indent}if {cond}  [{miss}]:"] + render_tree(node["hi"], order, indent + "    ")
            + [f"{indent}else:"] + render_tree(node["lo"], order, indent + "    "))


# ---------- logistic regression control (one-hot incl. uncertain, L2, batch gradient descent) ----------

def onehot(x, order):
    v = []
    for fid, levels in order.items():
        val = x.get(fid)
        v += ([1.0 if val is not None and abs(val - k / 2) < 1e-9 else 0.0 for k in range(2 * len(levels) - 1)]
              + [1.0 if val is None else 0.0])
    return v


def fit_logistic(X, y, order, l2=1.0, iters=400, lr=0.5):
    F = [onehot(x, order) for x in X]
    d, n = len(F[0]), len(F)
    w, b = [0.0] * d, 0.0
    for _ in range(iters):
        gw, gb = [0.0] * d, 0.0
        for f, t in zip(F, y):
            z = b + sum(wi * fi for wi, fi in zip(w, f))
            p = 1 / (1 + math.exp(-max(-30, min(30, z))))
            e = p - t
            gb += e
            for j, fj in enumerate(f):
                if fj:
                    gw[j] += e * fj
        w = [wi - lr * (g / n + l2 * wi / n) for wi, g in zip(w, gw)]
        b -= lr * gb / n
    return lambda x: int(b + sum(wi * fi for wi, fi in zip(w, onehot(x, order))) > 0)


# ---------- nested evaluation ----------

def nested_oof(items, y_of, fold_of, tables, test_tables, depths, min_leaf, model="tree"):
    """-> ({example_id: pred}, {fold: chosen depth}, {fold: tree})."""
    oof, chosen, trees = {}, {}, {}
    folds = sorted(set(fold_of[i] for i in items))
    for k in folds:
        order, X = tables[k]
        train = [i for i in items if fold_of[i] != k]
        test = [i for i in items if fold_of[i] == k]
        prior = int(sum(y_of[i] for i in train) * 2 > len(train))
        tX = test_tables.get(k, tables[k])[1]
        if model == "logistic":
            f = fit_logistic([X[i] for i in train], [y_of[i] for i in train], order)
            oof.update({i: f(tX[i]) for i in test})
            continue
        if model == "majority":
            oof.update({i: prior for i in test})
            continue
        scores = {}
        for d in depths:
            right = 0
            for j in sorted(set(fold_of[i] for i in train)):
                tr = [i for i in train if fold_of[i] != j]
                va = [i for i in train if fold_of[i] == j]
                p_in = int(sum(y_of[i] for i in tr) * 2 > len(tr))
                t = fit_tree([X[i] for i in tr], [y_of[i] for i in tr], order, d, min_leaf, p_in)
                right += sum(predict_tree(t, X[i]) == y_of[i] for i in va)
            scores[d] = right
        d = max(depths, key=lambda d: (scores[d], -d))
        tree = fit_tree([X[i] for i in train], [y_of[i] for i in train], order, d, min_leaf, prior)
        chosen[k], trees[k] = d, tree
        oof.update({i: predict_tree(tree, tX[i]) for i in test})
    return oof, chosen, trees


def accuracy(pred, y_of, items):
    return sum(pred[i] == y_of[i] for i in items) / len(items)


def balanced_accuracy(pred, y_of, items):
    rec = []
    for c in (0, 1):
        idx = [i for i in items if y_of[i] == c]
        if idx:
            rec.append(sum(pred[i] == c for i in idx) / len(idx))
    return sum(rec) / len(rec)


def mcnemar_exact(right_a, right_b):
    """Two-sided exact McNemar on paired booleans. -> (a only right, b only right, p)."""
    b = sum(x and not y for x, y in zip(right_a, right_b))
    c = sum(y and not x for x, y in zip(right_a, right_b))
    n = b + c
    if n == 0:
        return b, c, 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n
    return b, c, min(1.0, 2 * tail)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fold-table", action="append", required=True, help="k:schema.json:factors.jsonl")
    p.add_argument("--test-fold-table", action="append", help="k:schema.json:factors.jsonl (variant B1)")
    p.add_argument("--keep", action="append", help="k:reliability.json -> keep only its reliable factors")
    p.add_argument("--split", default="train_evolve")
    p.add_argument("--gold-levels", default="3,4")
    p.add_argument("--boundary", type=int, default=4, help="target: gold >= boundary")
    p.add_argument("--baseline-run", action="append",
                   help="repeatable; each run is tested separately and a majority vote is added. "
                        "Default: the three reason-v4 train_evolve runs")
    p.add_argument("--depths", default="1,2,3,4,5")
    p.add_argument("--min-leaf", type=int, default=5)
    p.add_argument("--placebo", type=int, default=100)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--drop-factor", action="append", default=[],
                   help="ablation: leave a factor out. 'k:id' drops it in fold k only; a bare 'id' drops it "
                        "in every fold that has it. Factor ids repeat across folds (reversibility is in all "
                        "five), so per-fold lists (rare factors, judgment factors) must use 'k:id'")
    p.add_argument("--exclude-single-reader", action="store_true",
                   help="sensitivity: drop items that any table filled from a single reader")
    p.add_argument("--out", required=True)
    args = p.parse_args()

    gold = {k: r["risk_severity"] for k, r in load_split(args.split).items()}
    levels = {int(x) for x in args.gold_levels.split(",")}
    fold_of = load_folds()
    keep = {k: set(read_json(v)["decision"]["reliable_factors"]) for k, v in parse_fold_arg(args.keep, 2).items()}
    tables, schemas = {}, {}
    dropped_by_fold = {}
    for k, (sp, fp) in parse_fold_arg(args.fold_table, 3).items():
        dk = drops_for(args.drop_factor, k)
        specific = {d.partition(":")[2] for d in args.drop_factor if d.partition(":")[0] == str(k)}
        unknown = specific - {f["id"] for f in read_json(sp)["factors"]}
        if unknown:                        # a typo in a fold-scoped drop must not pass silently
            raise SystemExit(f"fold {k}: --drop-factor names factors not in {sp}: {sorted(unknown)}")
        schema, order, X = load_table(sp, fp, keep.get(k), dk)
        dropped_by_fold[k] = sorted(dk & {f["id"] for f in schema["factors"]})
        if schema.get("holdout_fold") not in (k, None):
            raise SystemExit(f"fold {k}: schema {sp} was proposed with holdout_fold={schema.get('holdout_fold')}")
        tables[k], schemas[k] = (order, X), {"schema": sp, "factors": fp, "holdout_fold": schema.get("holdout_fold"),
                                            "n_factors": len(order)}
    test_tables = {k: load_table(sp, fp, keep.get(k), drops_for(args.drop_factor, k))[1:]
                   for k, (sp, fp) in parse_fold_arg(args.test_fold_table, 3).items()}
    leaky = [k for k, s in schemas.items() if s["holdout_fold"] is None]
    if set(tables) != set(range(5)):
        raise SystemExit(f"need a table for every fold 0..4, got {sorted(tables)}")

    single = set().union(*(single_reader_ids(s["factors"]) for s in schemas.values()))
    items = sorted(i for i in gold if gold[i] in levels
                   and not (args.exclude_single_reader and i in single))
    missing = [i for i in items if i not in tables[fold_of[i]][1] or
               any(i not in tables[k][1] for k in tables if k != fold_of[i])]
    if missing:
        raise SystemExit(f"{len(missing)} items lack factors in some table, e.g. {missing[:5]} "
                         f"(each fold's table must cover all gold-{args.gold_levels} items)")
    y = {i: int(gold[i] >= args.boundary) for i in items}
    runs = args.baseline_run or DEFAULT_BASELINES
    bases = {}
    for r in runs:
        bp = load_predictions(r)
        bases[Path(r).name] = {i: int(bp[i] >= args.boundary) for i in items}
    if len(bases) > 1:
        bases["majority"] = {i: int(sum(b[i] for b in list(bases.values())) * 2 > len(runs)) for i in items}
    base = bases["majority"] if "majority" in bases else next(iter(bases.values()))
    depths = [int(d) for d in args.depths.split(",")]

    oof, chosen, trees = nested_oof(items, y, fold_of, tables, test_tables, depths, args.min_leaf)
    oof_lr, _, _ = nested_oof(items, y, fold_of, tables, test_tables, depths, args.min_leaf, "logistic")
    oof_maj, _, _ = nested_oof(items, y, fold_of, tables, test_tables, depths, args.min_leaf, "majority")

    rng = random.Random(args.seed)
    placebo = []
    for _ in range(args.placebo):
        lab = [y[i] for i in items]
        rng.shuffle(lab)
        ys = dict(zip(items, lab))
        po, _, _ = nested_oof(items, ys, fold_of, tables, test_tables, depths, args.min_leaf)
        placebo.append(accuracy(po, ys, items))
    placebo.sort()
    p95 = placebo[int(0.95 * (len(placebo) - 1))] if placebo else None

    right_t = [oof[i] == y[i] for i in items]
    mc = {}
    for name, b in bases.items():
        bo, co, pv = mcnemar_exact(right_t, [b[i] == y[i] for i in items])
        mc[name] = {"accuracy": round(accuracy(b, y, items), 4), "tree_only_right": bo,
                    "baseline_only_right": co, "p": round(pv, 5)}
    worst_p = max(v["p"] for v in mc.values())
    acc = lambda pr: round(accuracy(pr, y, items), 4)
    bacc = lambda pr: round(balanced_accuracy(pr, y, items), 4)
    rep = {
        "split": args.split, "gold_levels": sorted(levels), "boundary": args.boundary, "n": len(items),
        "n_target": sum(y.values()), "baseline_runs": runs, "tables": schemas,
        "dropped_factors": args.drop_factor, "dropped_by_fold": dropped_by_fold, "single_reader_items": len(single & set(gold)),
        "single_reader_excluded": bool(args.exclude_single_reader),
        "test_tables": {k: v for k, v in parse_fold_arg(args.test_fold_table, 3).items()},
        "leaky_folds": leaky,
        "accuracy": {"tree": acc(oof), "logistic": acc(oof_lr), "majority": acc(oof_maj), "baseline": acc(base)},
        "balanced_accuracy": {"tree": bacc(oof), "logistic": bacc(oof_lr), "baseline": bacc(base)},
        "per_fold": {k: {"n": sum(fold_of[i] == k for i in items), "depth": chosen.get(k),
                         "tree": round(accuracy(oof, y, [i for i in items if fold_of[i] == k]), 4),
                         "baseline": round(accuracy(base, y, [i for i in items if fold_of[i] == k]), 4)}
                     for k in sorted(tables)},
        "mcnemar_tree_vs_baseline": mc,
        "placebo": {"reps": len(placebo), "mean": round(sum(placebo) / len(placebo), 4) if placebo else None,
                    "p95": p95},
    }
    rep["go"] = bool(all(rep["accuracy"]["tree"] > v["accuracy"] for v in mc.values()) and worst_p < 0.05
                     and p95 is not None and rep["accuracy"]["tree"] > p95 and not leaky)
    out = Path(args.out)
    write_json(out / "stage2.json", rep)
    with (out / "oof.jsonl").open("w", encoding="utf-8") as fh:
        for i in items:
            fh.write(json.dumps({"example_id": i, "fold": fold_of[i], "gold": gold[i], "y": y[i],
                                 "tree": oof[i], "logistic": oof_lr[i], "baseline": base[i]}) + "\n")
    tree_txt = []
    for k in sorted(trees):
        tree_txt += [f"## fold {k} (depth {chosen[k]})", ""] + render_tree(trees[k], tables[k][0]) + [""]
    (out / "trees.txt").write_text("\n".join(tree_txt), encoding="utf-8")

    a = rep["accuracy"]
    lines = [f"# Stage 2: gold {sorted(levels)} -> level >= {args.boundary}? (n={len(items)}, "
             f"{rep['n_target']} positive)", "",
             f"OOF accuracy: tree {a['tree']}  logistic {a['logistic']}  majority {a['majority']}  "
             f"baseline {a['baseline']}",
             f"balanced accuracy: {rep['balanced_accuracy']}",
             "McNemar tree vs each baseline (GO needs every p < 0.05): "
             + "; ".join(f"{k} acc {v['accuracy']} tree-only {v['tree_only_right']} "
                         f"base-only {v['baseline_only_right']} p={v['p']}" for k, v in mc.items()),
             f"placebo ({len(placebo)} shuffles): mean {rep['placebo']['mean']}, p95 {p95}",
             f"per fold: {rep['per_fold']}"]
    if leaky:
        lines.append(f"WARNING: folds {leaky} use a table built from all folds -> OOF is optimistic, no GO")
    lines.append(f"**{'GO' if rep['go'] else 'NO-GO'}**")
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
