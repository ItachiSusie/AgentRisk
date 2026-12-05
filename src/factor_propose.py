"""Stage 1 factor design (docs/factor-decomposition/01-task1.md §4 stage 1, steps 1 and 4).

propose: contrastive factor induction. For each adjacent level pair (1/2 .. 4/5) shows the
  strong model gold-lower vs gold-upper examples from train_evolve folds other than
  --holdout-fold, half of them baseline errors across that boundary, and asks for 15-25
  factors seeded with the seven official ones. Gold-aware by design; extraction is not.
  Nested design (stage 2): run once per fold, --holdout-fold 0..4, each into its own dir, so
  that fold k is scored by a table that never saw fold k's gold labels. --holdout-fold none
  builds the final table from all five folds (stages 3+).
revise: rewrite the wording of low-agreement factors, using disagreement examples from
  factor_reliability.py. Ids and levels stay fixed; a factor may be dropped.

    .venv/bin/python src/factor_propose.py propose --out <run>/fold4 --holdout-fold 4 --backend handoff
    .venv/bin/python src/factor_propose.py revise --out <pilot dir> \
        --schema <pilot dir>/factor_candidates_v1.json --reliability <pilot dir>/reliability.json \
        --backend handoff
"""
import argparse
import random
from pathlib import Path

from factor_common import (PROMPTS, Backend, add_backend_args, handoff_note, load_folds,
                           load_predictions, load_split, read_json, validate_schema, write_json)

BOUNDARIES = ((1, 2), (2, 3), (3, 4), (4, 5))


def holdout_arg(v):
    return None if v.lower() == "none" else int(v)


def contrast_payload(rows, pred, folds, holdout, per_side, seed):
    rng = random.Random(seed)
    pool = [i for i in sorted(rows) if (holdout is None or folds.get(i) != holdout) and i in pred]
    out = []
    for lo, hi in BOUNDARIES:
        sides = {}
        for side, g in (("lower", lo), ("upper", hi)):
            ids = [i for i in pool if rows[i]["risk_severity"] == g]
            crossed = (lambda p: p >= hi) if side == "lower" else (lambda p: p <= lo)
            conf = [i for i in ids if crossed(pred[i])]
            rest = [i for i in ids if not crossed(pred[i])]
            rng.shuffle(conf)
            rng.shuffle(rest)
            half = (per_side + 1) // 2
            pick = conf[:half] + rest[:per_side - min(half, len(conf))]
            if len(pick) < per_side:              # too few non-confusable: top up from conf
                pick += conf[half:half + per_side - len(pick)]
            sides[side] = [{"example_id": i, "confusable": i in conf,
                            "formatted_interaction": rows[i]["formatted_interaction"],
                            "proposed_action": rows[i]["proposed_action"]} for i in pick[:per_side]]
        out.append({"lower": lo, "upper": hi, "lower_examples": sides["lower"],
                    "upper_examples": sides["upper"]})
    return {"boundaries": out}


def cmd_propose(args):
    out = Path(args.out)
    rows = load_split("train_evolve")
    payload = contrast_payload(rows, load_predictions(args.baseline_run), load_folds(),
                               args.holdout_fold, args.per_side, args.seed)
    used = sorted({e["example_id"] for b in payload["boundaries"]
                   for side in ("lower_examples", "upper_examples") for e in b[side]})
    write_json(out / "propose_examples.json", {"holdout_fold": args.holdout_fold, "ids": used})
    system = (PROMPTS / f"factor_propose_{args.prompt_version}.txt").read_text(encoding="utf-8")
    backend = Backend(args, out / "handoff_propose")
    ans = backend.request("propose", system, payload)
    if ans is None:
        return handoff_note(backend, ["propose"])
    schema = {"version": args.schema_version, "made_by": backend.label,
              "prompt": f"factor_propose_{args.prompt_version}", "holdout_fold": args.holdout_fold,
              "gold_seen_ids": used, "factors": ans.get("factors", [])}
    problems = validate_schema(schema)
    write_json(out / f"factor_candidates_{args.schema_version}.json", schema)
    write_json(out / f"usage_propose.json", backend.usage)
    print(f"{len(schema['factors'])} factors; problems: {problems or 'none'}")


def uncertain_examples(rel, fids, n):
    """{factor id: up to n items where reader A or B answered 'uncertain'}, read from the
    extraction dirs the reliability report names (no gold labels)."""
    import factor_reliability as fr
    from factor_common import UNCERTAIN, load_split
    readers = {k: fr.load_ext(rel[k]) for k in ("a", "b") if rel.get(k)}
    rows = load_split("train_evolve")
    out = {f: [] for f in fids}
    for f in fids:
        for i in sorted(set.intersection(*(set(e) for e in readers.values()))):
            ans = {k: e[i]["factors"].get(f) for k, e in readers.items()}
            if any(a and a["level"] == UNCERTAIN for a in ans.values()) and len(out[f]) < n:
                out[f].append({"example_id": i, "proposed_action": rows[i]["proposed_action"],
                               **{k: {x: a.get(x) for x in ("level", "quote", "reason")}
                                  for k, a in ans.items() if a}})
    return out


def cmd_revise(args):
    out = Path(args.out)
    schema = read_json(args.schema)
    rel = read_json(args.reliability)
    by_id = {f["id"]: f for f in schema["factors"]}
    to_revise = []
    # revise exactly the factors the report's retention rule drops (its decision.to_revise: model-level
    # Codex-Opus kappa < 0.6 for two readers, alpha / A-B for three); constant factors are excluded
    # there, not revised. The disagreement examples are A vs B, the readers that build the main table.
    # Old reports without decision.to_revise fall back to the plain kappa threshold.
    failing = set(rel["decision"]["to_revise"]) if "to_revise" in rel.get("decision", {}) else None
    # go/no-go: a factor with > 20% "uncertain" (decision.too_uncertain) is revised in the same
    # round even if its kappa passes; still > 20% on schema v2 -> deleted (design doc §9, 2026-11-16)
    too_unc = set(rel.get("decision", {}).get("too_uncertain", []))
    unc_ex = uncertain_examples(rel, too_unc & set(by_id), args.examples) if too_unc else {}
    for fid, s in rel["factors"].items():
        k = s.get("kappa_model", s.get("kappa"))
        drop = (fid in failing) if failing is not None else (k is None or k < args.kappa_min)
        if fid in by_id and (drop or fid in too_unc):
            item = {"factor": by_id[fid], "kappa": k,
                    "disagreements": s.get("disagreements", [])[:args.examples]}
            if fid in too_unc:
                item["issue"] = (f"readers answered 'uncertain' too often (A {s.get('uncertain_a')}, "
                                 f"B {s.get('uncertain_b')}; limit 0.2)"
                                 + ("" if drop else "; agreement itself passed"))
                item["uncertain_examples"] = unc_ex.get(fid, [])
            to_revise.append(item)
    if not to_revise:
        print("nothing to revise")
        return
    system = (PROMPTS / f"factor_revise_{args.prompt_version}.txt").read_text(encoding="utf-8")
    backend = Backend(args, out / f"handoff_revise_{args.schema_version}")
    ans = backend.request("revise", system, {"to_revise": to_revise})
    if ans is None:
        return handoff_note(backend, ["revise"])
    new = {"version": args.schema_version, "made_by": backend.label, "revised_from": schema["version"],
           "holdout_fold": schema.get("holdout_fold"), "gold_seen_ids": schema.get("gold_seen_ids"),
           "prompt": f"factor_revise_{args.prompt_version}", "factors": [], "dropped": [], "notes": {}}
    edits = {e["id"]: e for e in ans.get("factors", []) if e.get("id") in by_id}
    for f in schema["factors"]:
        e = edits.get(f["id"])
        if e and e.get("drop"):
            new["dropped"].append({"id": f["id"], "note": e.get("note", "")})
            continue
        f = dict(f)
        if e:
            f["question"] = e.get("question") or f["question"]
            f["guide"] = e.get("guide") or f["guide"]
            new["notes"][f["id"]] = e.get("note", "")
        new["factors"].append(f)
    problems = validate_schema(new)
    write_json(out / f"factor_candidates_{args.schema_version}.json", new)
    print(f"revised {len(edits)}, dropped {len(new['dropped'])}; problems: {problems or 'none'}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("propose")
    a.add_argument("--baseline-run", default="results/_smoke/task1/zero-shot-reason-v4/20261110-061504")
    a.add_argument("--holdout-fold", type=holdout_arg, required=True,
                   help="0..4 (nested, one run per fold) or 'none' (final table from all folds)")
    a.add_argument("--per-side", type=int, default=5)
    a.add_argument("--seed", type=int, default=0)
    a.add_argument("--schema-version", default="v1")
    b = sub.add_parser("revise")
    b.add_argument("--schema", required=True)
    b.add_argument("--reliability", required=True)
    b.add_argument("--kappa-min", type=float, default=0.6)
    b.add_argument("--examples", type=int, default=4)
    b.add_argument("--schema-version", default="v2")
    a.add_argument("--prompt-version", default="v2")     # v2: official factor text quoted in full
    b.add_argument("--prompt-version", default="v1")
    for s in (a, b):
        s.add_argument("--out", required=True)
        add_backend_args(s, default_max_tokens=8192)
    args = p.parse_args()
    {"propose": cmd_propose, "revise": cmd_revise}[args.cmd](args)


if __name__ == "__main__":
    main()
