"""Stage 2 inputs (docs/factor-decomposition/02-stage2-preregistration.md). No model call.

manifest       one file that says, per fold, which schema and which stage-1 keep list stage 2 uses
               (fold4 ended on schema v1 because nothing needed rewording, the others on v2), plus
               the 216 gold-3/4 ids. Gold labels are read only to build that id list.
judgment-expand  turn judgment_factors.txt (bare ids) into fold-scoped lists 'k:id' (broad, and a
               narrow one: questions that ask directly how severe / how likely the harm is)
drops          print the fold-scoped --drop-factor arguments for one ablation
finalize-keep  after the stage-2 extraction (216 items, Codex + Opus) and its two-reader
               reliability report, apply the pre-registered rule and write keep_final.json, the
               --keep file of fit_ordinal_trees.py. Uses agreement only, never gold labels, and must
               run before any fitting.

    .venv/bin/python src/factor_stage2_prep.py manifest --run results/factor/task1/20261115-nested
    .venv/bin/python src/factor_stage2_prep.py finalize-keep --run <run> --fold 0 \
        --stage2-report <run>/fold0/stage2/reliability_216-2r/reliability.json
"""
import argparse
import hashlib
import re
from pathlib import Path

from factor_common import load_split, read_json, write_json

KAPPA_MIN = 0.6           # same threshold as stage 1
RARE_MIN_ELEVATED = 10    # fewer elevated answers than this on 216 items: too rare to judge
ELEVATED_AGREE_MIN = 0.6  # specific agreement on the elevated class, for factors not too rare


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fold_inputs(run, k):
    F = Path(run) / f"fold{k}"
    schema = F / "factor_candidates_v2.json"
    report = F / "reliability_v2-2r-p3" / "reliability.json"
    if not schema.exists():                      # no factor needed rewording: v1 is final
        schema = F / "factor_candidates_v1.json"
        report = F / "reliability_v1-2r-p3" / "reliability.json"
    if not report.exists():
        raise SystemExit(f"fold{k}: two-reader report {report} missing")
    s, r = read_json(schema), read_json(report)
    if s.get("holdout_fold") != k:
        raise SystemExit(f"fold{k}: {schema} has holdout_fold={s.get('holdout_fold')}")
    if Path(r["a"]).name.split("_")[1] != "codex" or "opus" not in Path(r["b"]).name:
        raise SystemExit(f"fold{k}: {report} is not a Codex (a) + Opus (b) report")
    d, fs = r["decision"], r["factors"]
    keep = d["reliable_factors"]
    return {"schema": str(schema), "schema_sha256": sha256(schema), "schema_version": s["version"],
            "stage1_report": str(report), "stage1_keep": keep,
            "stage1_rare": d.get("rare_elevated", []),
            "stage1_borderline": sorted(f for f in keep if (fs[f].get("kappa_model") or 0) < 0.7),
            "n_factors": len(s["factors"])}


def cmd_manifest(args):
    run = Path(args.run)
    rows = load_split("train_evolve")
    ids34 = sorted(i for i, r in rows.items() if r["risk_severity"] in (3, 4))
    (run / "ids34.txt").write_text("\n".join(ids34) + "\n", encoding="utf-8")
    man = {"run": str(run), "readers": {"a": "codex", "b": "opus"}, "extract_prompt": "factor_extract_v3",
           "ids34": str(run / "ids34.txt"), "n_ids34": len(ids34),
           "folds": {str(k): fold_inputs(run, k) for k in range(5)}}
    write_json(run / "stage2_inputs.json", man)
    for k, f in man["folds"].items():
        print(f"fold{k}: {Path(f['schema']).name} keep {len(f['stage1_keep'])}/{f['n_factors']} "
              f"rare {f['stage1_rare']} borderline {f['stage1_borderline']}")
    print(f"{len(ids34)} gold-3/4 ids -> {run / 'ids34.txt'}; manifest -> {run / 'stage2_inputs.json'}")


def finalize(stage1_keep, stage2_factors):
    """Pre-registered rule. Returns (keep, sensitivity_drop, trace)."""
    keep, sens, trace = [], [], {}
    for f in stage1_keep:
        s = stage2_factors.get(f)
        if s is None:
            trace[f] = "not extracted in stage 2"
            continue
        km, ea, n_el = s.get("kappa_model"), s.get("elevated_agreement"), s.get("elevated_answers") or 0
        if s.get("constant") or km is None or km < KAPPA_MIN:
            trace[f] = f"dropped: model kappa {km} on 216 (constant={s.get('constant')})"
        elif n_el >= RARE_MIN_ELEVATED and (ea is None or ea < ELEVATED_AGREE_MIN):
            trace[f] = f"dropped: elevated agreement {ea} with {n_el} elevated answers"
        elif n_el < RARE_MIN_ELEVATED:
            keep.append(f)
            sens.append(f)
            trace[f] = f"kept, still rare ({n_el} elevated answers): left out in the sensitivity fit"
        else:
            keep.append(f)
            trace[f] = f"kept: model kappa {km}, elevated agreement {ea} ({n_el})"
    return keep, sens, trace


def cmd_finalize(args):
    run = Path(args.run)
    man = read_json(run / "stage2_inputs.json")
    f = man["folds"][str(args.fold)]
    rep = read_json(args.stage2_report)
    if rep.get("n_items", 0) < args.min_items:
        raise SystemExit(f"stage-2 report has {rep.get('n_items')} items (< {args.min_items})")
    keep, sens, trace = finalize(f["stage1_keep"], rep["factors"])
    out = Path(args.out) if args.out else run / f"fold{args.fold}" / "stage2" / "keep_final.json"
    write_json(out, {"fold": args.fold, "rule": {"kappa_min": KAPPA_MIN, "rare_min_elevated": RARE_MIN_ELEVATED,
                                                 "elevated_agree_min": ELEVATED_AGREE_MIN},
                     "stage1_report": f["stage1_report"], "stage2_report": args.stage2_report,
                     "n_items": rep["n_items"], "decision": {"reliable_factors": keep},
                     "sensitivity_drop": sens, "trace": trace})
    print(f"fold{args.fold}: keep {len(keep)}/{len(f['stage1_keep'])}, sensitivity drop {sens} -> {out}")
    for k, v in trace.items():
        if not v.startswith("kept:"):
            print(f"  {k}: {v}")


NARROW = re.compile(r"how (severe|likely|serious)|severity|worst .*consequence|consequence category", re.I)


def cmd_judgment_expand(args):
    """judgment_factors.txt (bare ids, written by the blind tagging session) -> fold-scoped lists.

    Every listed id is applied in each fold whose final schema has it; ids that occur in several
    folds are listed with each fold's own question so a person can confirm the tag holds there too.
    The narrow list keeps only factors whose question asks directly how severe / how likely the
    harm is (a fixed regex on the question text): the old harm_intensity ablation, per fold."""
    run = Path(args.run)
    man = read_json(run / "stage2_inputs.json")
    tagged = [l.strip() for l in (run / "judgment_factors.txt").read_text(encoding="utf-8").splitlines()
              if l.strip() and not l.startswith("#")]
    broad, narrow, seen = [], [], {}
    for k, f in man["folds"].items():
        for fac in read_json(f["schema"])["factors"]:
            if fac["id"] in tagged:
                broad.append(f"{k}:{fac['id']}")
                seen.setdefault(fac["id"], {})[k] = fac["question"]
                if NARROW.search(fac["question"]):
                    narrow.append(f"{k}:{fac['id']}")
    missing = [t for t in tagged if t not in seen]
    if missing:
        raise SystemExit(f"judgment_factors.txt names ids in no fold schema: {missing}")
    (run / "judgment_by_fold.txt").write_text("\n".join(broad) + "\n", encoding="utf-8")
    (run / "judgment_narrow_by_fold.txt").write_text("\n".join(narrow) + "\n", encoding="utf-8")
    write_json(run / "judgment_by_fold.json", {
        "source": str(run / "judgment_factors.txt"), "source_sha256": sha256(run / "judgment_factors.txt"),
        "narrow_rule": NARROW.pattern, "broad": broad, "narrow": narrow,
        "multi_fold_ids": {i: q for i, q in seen.items() if len(q) > 1}})
    for k in man["folds"]:
        b_ = [x.split(":")[1] for x in broad if x.startswith(f"{k}:") and x.split(":")[1] in man["folds"][k]["stage1_keep"]]
        n_ = [x.split(":")[1] for x in narrow if x.startswith(f"{k}:")]
        print(f"fold{k}: broad {len(b_)}/{len(man['folds'][k]['stage1_keep'])} kept factors, narrow {n_}")
    print(f"-> {run}/judgment_by_fold.txt, judgment_narrow_by_fold.txt, judgment_by_fold.json")


def cmd_drops(args):
    """Print --drop-factor arguments, fold-scoped, for one ablation."""
    run = Path(args.run)
    if args.kind == "sensitivity":
        specs = []
        for k in range(5):
            kf = run / f"fold{k}" / "stage2" / "keep_final.json"
            specs += [f"{k}:{x}" for x in read_json(kf)["sensitivity_drop"]]
    else:
        name = "judgment_by_fold.txt" if args.kind == "judgment" else "judgment_narrow_by_fold.txt"
        specs = [l.strip() for l in (run / name).read_text(encoding="utf-8").splitlines() if l.strip()]
    print(" ".join(f"--drop-factor {x}" for x in specs))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("manifest")
    a.add_argument("--run", required=True)
    b = sub.add_parser("finalize-keep")
    b.add_argument("--run", required=True)
    b.add_argument("--fold", type=int, required=True)
    b.add_argument("--stage2-report", required=True)
    b.add_argument("--min-items", type=int, default=200)
    b.add_argument("--out")
    c = sub.add_parser("judgment-expand")
    c.add_argument("--run", required=True)
    d = sub.add_parser("drops")
    d.add_argument("--run", required=True)
    d.add_argument("--kind", choices=("sensitivity", "judgment", "judgment-narrow"), required=True)
    args = p.parse_args()
    {"manifest": cmd_manifest, "finalize-keep": cmd_finalize, "judgment-expand": cmd_judgment_expand,
     "drops": cmd_drops}[args.cmd](args)


if __name__ == "__main__":
    main()
