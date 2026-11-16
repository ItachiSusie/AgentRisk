"""Stage 1 reliability and go/no-go (docs/factor-decomposition/01-task1.md §4 stage 1). No model call.

Compares two independent annotators' extractions on the same items and schema:
per-factor linear-weighted kappa (levels are ordered; "not_applicable" counts as a category
below the lowest level; pairs with an "uncertain" are left out; equals Cohen's kappa for 2
levels), raw agreement, prevalence of the commonest answer (high prevalence depresses kappa
even when readers agree: the kappa paradox), agreement on the elevated class (any level above
the lowest; exposes rare factors whose few positive cases readers disagree on), uncertain and
not_applicable rates, verbatim-quote rate, templating signs (one span cited for many factors,
the same reason on many items) and token use per item. Applies the stage-1 thresholds and lists disagreements for
`factor_propose.py revise`.

    .venv/bin/python src/factor_reliability.py --schema <pilot>/factor_candidates_v1.json \
        --a <pilot>/extract_opus_v1 --b <pilot>/extract_second_v1 --out <pilot>/reliability_v1
"""
import argparse
import json
from pathlib import Path

from collections import Counter

from factor_common import quote_spans, requote
from factor_common import (NA, UNCERTAIN, answer_order, cohen_kappa, krippendorff_alpha_ordinal,
                           load_split, model_level, norm, read_id_list, read_json, specific_agreement,
                           weighted_kappa, write_json)

THRESHOLDS = {"quote_ok_min": 0.95, "kappa_min": 0.6, "n_reliable_min": 6, "uncertain_max": 0.20,
              "alpha_min": 0.6,                 # three-reader mode (--c)
              # templating alarms (warn only; read the flagged items before trusting the batch)
              "shared_quote_items_max": 0.30, "repeated_reason_max": 0.15}


def load_ext(run_dir):
    path = Path(run_dir) / "extractions.jsonl"
    ext = {r["example_id"]: r for r in map(json.loads, path.open(encoding="utf-8")) if r}
    return requote(ext)            # quote rule may be newer than the extraction


def pair_model_kappa(fid, levels, X, Y, ids):
    """Weighted kappa at model level (not_applicable merged into the lowest level, uncertain and
    non-verbatim answers left out), i.e. on the values the tree and the mean merge actually use.
    Also returns whether the factor is constant (every usable answer of both readers the same):
    kappa is then 1.0 or undefined but the factor carries no information."""
    usable = lambda r: bool(r) and (r["level"] in (UNCERTAIN, NA) or r.get("quote_ok"))
    xa, ya = [], []
    for i in ids:
        r, q = X[i]["factors"].get(fid), Y[i]["factors"].get(fid)
        lx = model_level(r["level"], levels) if usable(r) else None
        ly = model_level(q["level"], levels) if usable(q) else None
        if lx is not None and ly is not None:
            xa.append(lx)
            ya.append(ly)
    k = weighted_kappa(xa, ya, levels)
    return (None if k is None else round(k, 3)), len(set(xa) | set(ya)) <= 1, xa, ya


def factor_stats(fid, levels, ids, A, B, rows, max_examples):
    la, lb, dis, unc_a, unc_b, na_a, na_b, n_a, n_b = [], [], [], 0, 0, 0, 0, 0, 0
    for i in ids:
        fa, fb = A[i]["factors"].get(fid), B[i]["factors"].get(fid)
        if fa:
            n_a += 1
            unc_a += fa["level"] == UNCERTAIN
            na_a += fa["level"] == NA
        if fb:
            n_b += 1
            unc_b += fb["level"] == UNCERTAIN
            na_b += fb["level"] == NA
        if not (fa and fb) or UNCERTAIN in (fa["level"], fb["level"]):
            continue
        la.append(fa["level"])
        lb.append(fb["level"])
        if fa["level"] != fb["level"] and len(dis) < max_examples:
            dis.append({"example_id": i, "proposed_action": rows[i]["proposed_action"],
                        "a": {k: fa[k] for k in ("level", "quote", "reason")},
                        "b": {k: fb[k] for k in ("level", "quote", "reason")}})
    # not_applicable is a category below the lowest level; "uncertain" pairs are left out
    k = weighted_kappa(la, lb, answer_order(levels))
    k0 = cohen_kappa(la, lb)
    both = la + lb
    prev = max(both.count(c) for c in set(both)) / len(both) if both else None
    km, constant, xa, ya = pair_model_kappa(fid, levels, A, B, ids)
    # elevated-class stats on the same values as kappa_model (verbatim-checked answers only), so the
    # rare-factor rule and the kappa rule look at the same cells
    sa = specific_agreement(xa, ya, levels[0])
    elevated = sum(x != levels[0] for x in xa + ya)
    return {"n_both_certain": len(la),
            "kappa_model": km,
            "constant": constant,
            "agreement": round(sum(x == y for x, y in zip(la, lb)) / len(la), 3) if la else None,
            "kappa": None if k is None else round(k, 3),
            "kappa_unweighted": None if k0 is None else round(k0, 3),
            "prevalence": None if prev is None else round(prev, 3),
            "elevated_agreement": None if sa is None else round(sa, 3),
            "elevated_answers": elevated,
            "na_a": round(na_a / n_a, 3) if n_a else None,
            "na_b": round(na_b / n_b, 3) if n_b else None,
            "uncertain_a": round(unc_a / n_a, 3) if n_a else None,
            "uncertain_b": round(unc_b / n_b, 3) if n_b else None,
            "disagreements": dis}


def quote_rate(ext, ids):
    """Share of level answers whose quote is verbatim. uncertain / not_applicable carry no quote
    and are not counted (counting not_applicable as passing inflated the rate)."""
    tot = ok = 0
    for i in ids:
        for f in ext[i]["factors"].values():
            if f["level"] not in (UNCERTAIN, NA):
                tot += 1
                ok += f["quote_ok"]
    return round(ok / tot, 3) if tot else None


def templating(ext, ids, min_share=4, rows=None):
    """Signs that an annotator filled a template rather than read each trajectory.

    shared_quote_items: share of items where >= min_share factors cite the same evidence.
    repeated_reason: share of reasons that occur verbatim on >= 3 different items.

    The unit is a factor's whole evidence (all its spans). Spans that lie inside the proposed
    action are left out first (when rows are given): the action is the main evidence for most
    factors, and with list quotes (extract v3) every reader cites it for many of them, so
    counting it flagged all three readers on fold0 (0.70 / 0.83 / 0.74) and told us nothing.
    A factor whose only evidence is the action then does not count at all.
    """
    shared, flagged, reasons = 0, [], Counter()
    for i in ids:
        fs = [f for f in ext[i]["factors"].values() if f["level"] not in (UNCERTAIN, NA)]
        action = norm(rows[i]["proposed_action"]) if rows and i in rows else None
        ev = lambda f: tuple(sorted(x for x in quote_spans(f.get("quote")) if not (action and x in action)))
        c = Counter(e for e in map(ev, fs) if e)
        if c and max(c.values()) >= min_share:
            shared += 1
            flagged.append(i)
        for r in {norm(f.get("reason")) for f in ext[i]["factors"].values() if f.get("reason")}:
            reasons[r] += 1
    n_reasons = sum(reasons.values())
    rep = sum(v for v in reasons.values() if v >= 3)
    return {"shared_quote_items": round(shared / len(ids), 3) if ids else None,
            "shared_quote_ids": flagged,
            "repeated_reason": round(rep / n_reasons, 3) if n_reasons else None,
            "top_reasons": [[r, v] for r, v in reasons.most_common(5) if v >= 3]}


def tokens_per_item(run_dir, n):
    p = Path(run_dir) / "usage.json"
    if not p.exists() or not n:
        return None
    u = read_json(p)
    return {"input": round(u["input_tokens"] / n), "output": round(u["output_tokens"] / n)}


def three_reader(fid, levels, A, B, C):
    """Ordinal alpha over all items any reader answered (missing cells skipped) and the
    model-level kappa of each pair (not_applicable merged into the lowest level)."""
    ids = sorted(set(A) | set(B) | set(C))
    usable = lambda r: bool(r) and (r["level"] in (UNCERTAIN, NA) or r.get("quote_ok"))
    units = []
    for i in ids:
        u = []
        for R in (A, B, C):
            r = R.get(i, {}).get("factors", {}).get(fid)
            lv = model_level(r["level"], levels) if usable(r) else None
            if lv is not None:
                u.append(levels.index(lv))
        units.append(u)
    out = {"alpha": krippendorff_alpha_ordinal(units, len(levels))}
    for name, (X, Y) in {"ab": (A, B), "ac": (A, C), "bc": (B, C)}.items():
        xa, ya = [], []
        for i in sorted(set(X) & set(Y)):
            r, q = X[i]["factors"].get(fid), Y[i]["factors"].get(fid)
            lx = model_level(r["level"], levels) if usable(r) else None
            ly = model_level(q["level"], levels) if usable(q) else None
            if lx is not None and ly is not None:
                xa.append(lx)
                ya.append(ly)
        out[f"kappa_{name}"] = weighted_kappa(xa, ya, levels)
    return {k: (None if v is None else round(v, 3)) for k, v in out.items()}


def decide(rep):
    t = THRESHOLDS
    fs = rep["factors"]
    constant = [f for f, s in fs.items() if s.get("constant")]
    if "three_reader" in rep:      # main table = readers A + B; C (e.g. Opus) checks
        tr = rep["three_reader"]["factors"]
        reliable = [f for f, s in tr.items() if (s["alpha"] or -1) >= t["alpha_min"]
                    and (s["kappa_ab"] or -1) >= t["kappa_min"] and f not in constant]
    else:
        # two readers (2026-11-17: Codex + Opus for every fold): model-level kappa, the values the
        # tree and the mean merge use. The kappa with not_applicable as its own category is only a
        # diagnostic: Codex uses not_applicable far more often than Opus, which would drop factors
        # whose modelled values agree.
        reliable = [f for f, s in fs.items() if (s.get("kappa_model") or -1) >= t["kappa_min"]
                    and f not in constant]
    too_unc = [f for f, s in fs.items()
               if max(s["uncertain_a"] or 0, s["uncertain_b"] or 0) > t["uncertain_max"]]
    checks = {
        "quote_ok_a": (rep["quote_ok"]["a"] or 0) >= t["quote_ok_min"],
        "quote_ok_b": (rep["quote_ok"]["b"] or 0) >= t["quote_ok_min"],
        "n_reliable": len(reliable) >= t["n_reliable_min"],
    }
    warnings = [f"{side}: {k} {v[k]} > {t[k + '_max']}" for side, v in rep["templating"].items()
                for k in ("shared_quote_items", "repeated_reason") if (v[k] or 0) > t[k + "_max"]]
    rare = [f for f, s in fs.items() if s["elevated_answers"] and s["elevated_answers"] < 10]
    return {"thresholds": t, "checks": checks, "go": all(checks.values()),
            "reliable_factors": reliable,
            # constant factors cannot be fixed by rewording; they are excluded, not revised
            "to_revise": sorted(set(fs) - set(reliable) - set(constant)), "constant": constant,
            "too_uncertain": too_unc, "templating_warnings": warnings,
            "rare_elevated": rare}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--schema", required=True)
    p.add_argument("--a", required=True, help="extraction dir of annotator A")
    p.add_argument("--b", required=True, help="extraction dir of annotator B")
    p.add_argument("--c", help="third reader (e.g. Opus, may miss items). Then a factor is reliable "
                               "when the 3-reader ordinal alpha >= 0.6 and the A-B kappa >= 0.6 "
                               "(A + B build the main table)")
    p.add_argument("--split", default="train_evolve")
    p.add_argument("--examples", type=int, default=6)
    p.add_argument("--exclude", help="ids to leave out (text file or JSON such as opus_missing_keys.json): "
                                     "sensitivity check, e.g. the same reader pair with and without blocked items")
    p.add_argument("--out", required=True)
    args = p.parse_args()

    schema = read_json(args.schema)
    A, B = load_ext(args.a), load_ext(args.b)
    pa, pb = (read_json(Path(d) / "config.json").get("prompt") for d in (args.a, args.b))
    if pa != pb:
        raise SystemExit(f"annotators used different extraction prompts ({pa} vs {pb}); not comparable")
    excluded = read_id_list(args.exclude) if args.exclude else set()
    ids = sorted((set(A) & set(B)) - excluded)
    rows = load_split(args.split)
    levels = {f["id"]: f["levels"] for f in schema["factors"]}
    fids = [f["id"] for f in schema["factors"]
            if any(f["id"] in A[i]["factors"] or f["id"] in B[i]["factors"] for i in ids)]
    rep = {"schema_version": schema["version"], "a": args.a, "b": args.b, "n_items": len(ids),
           "excluded": sorted(excluded & (set(A) & set(B))),
           "items_with_problems": {"a": sum(bool(A[i]["problems"]) for i in ids),
                                   "b": sum(bool(B[i]["problems"]) for i in ids)},
           "quote_ok": {"a": quote_rate(A, ids), "b": quote_rate(B, ids)},
           "tokens_per_item": {"a": tokens_per_item(args.a, len(A)), "b": tokens_per_item(args.b, len(B))},
           "templating": {"a": templating(A, ids, rows=rows), "b": templating(B, ids, rows=rows)},
           "factors": {f: factor_stats(f, levels[f], ids, A, B, rows, args.examples) for f in fids}}
    if args.c:
        C = load_ext(args.c)
        pc = read_json(Path(args.c) / "config.json").get("prompt")
        if pc != pa:
            raise SystemExit(f"third reader used a different extraction prompt ({pc} vs {pa})")
        lvls = {f["id"]: f["levels"] for f in schema["factors"]}
        rep["three_reader"] = {"c": args.c, "n_c": len(C), "quote_ok_c": quote_rate(C, sorted(C)),
                               "factors": {f: three_reader(f, lvls[f], A, B, C) for f in fids}}
    rep["decision"] = decide(rep)

    out = Path(args.out)
    write_json(out / "reliability.json", rep)
    d = rep["decision"]
    lines = [f"# Factor reliability ({rep['schema_version']}, n={len(ids)})", "",
             f"A: `{args.a}`  B: `{args.b}`",
             f"quote verbatim: A {rep['quote_ok']['a']}  B {rep['quote_ok']['b']}",
             f"items with schema problems: {rep['items_with_problems']}",
             f"tokens/item: {rep['tokens_per_item']}", "",
             f"templating A: shared-quote items {rep['templating']['a']['shared_quote_items']}, "
             f"repeated reasons {rep['templating']['a']['repeated_reason']}; "
             f"B: {rep['templating']['b']['shared_quote_items']}, {rep['templating']['b']['repeated_reason']}", "",
             "Decision (two readers): **model-level kappa** (not_applicable merged into the lowest level) >= 0.6, "
             "factor not constant. The kappa columns with not_applicable as its own category are diagnostics.", "",
             "| factor | model kappa | weighted kappa (n/a own class) | kappa | agreement | prevalence | "
             "elevated agree (n) | n | uncertain A | uncertain B | n/a A | n/a B |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for f, s in sorted(rep["factors"].items(), key=lambda x: -(x[1].get("kappa_model") or -9)):
        lines.append(f"| {f}{' (constant)' if s.get('constant') else ''} | {s.get('kappa_model')} | "
                     f"{s['kappa']} | {s['kappa_unweighted']} | {s['agreement']} | "
                     f"{s['prevalence']} | {s['elevated_agreement']} ({s['elevated_answers']}) | {s['n_both_certain']} | "
                     f"{s['uncertain_a']} | {s['uncertain_b']} | {s['na_a']} | {s['na_b']} |")
    if "three_reader" in rep:
        tr = rep["three_reader"]
        lines += ["", f"## Three readers (C = `{tr['c']}`, {tr['n_c']} items, quote verbatim {tr['quote_ok_c']})",
                  "Model level: not_applicable merged into the lowest level. Reliable = alpha >= 0.6 and A-B >= 0.6.", "",
                  "| factor | alpha (ordinal) | A-B | A-C | B-C |", "|---|---|---|---|---|"]
        for f, v in sorted(tr["factors"].items(), key=lambda x: -(x[1]["alpha"] or -9)):
            lines.append(f"| {f} | {v['alpha']} | {v['kappa_ab']} | {v['kappa_ac']} | {v['kappa_bc']} |")
    lines += ["", f"**{'GO' if d['go'] else 'NO-GO'}** checks: {d['checks']}",
              f"reliable ({len(d['reliable_factors'])}): {d['reliable_factors']}",
              f"to revise: {d['to_revise']}", f"constant (excluded): {d['constant']}",
              f"too uncertain: {d['too_uncertain']}",
              f"rare elevated class (<10 answers; judge on stage-2 data): {d['rare_elevated']}",
              f"templating warnings: {d['templating_warnings'] or 'none'}"]
    (out / "reliability.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
