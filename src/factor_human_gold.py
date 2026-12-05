"""Small human-labelled factor set: are Codex and Opus right, not just in agreement? No model call.

Agreement between two models can be agreement on the same mistake. A person labels a few items,
blind to the severity label and to the readers' answers, and the readers are scored against it.

export  pick --n items from the pilot sample (fixed seed) and write, per item, a markdown page with
        the trajectory, the proposed action and the factor questions, plus one labels.csv to fill in
        (example_id, factor_id, levels, level, note). Nothing about gold severity or reader answers.
score   read the filled labels.csv; per factor and reader: exact agreement with the person,
        weighted kappa, and mean signed difference (reader level index minus person; > 0 = reader
        reads higher). Model level: not_applicable counts as the lowest level, uncertain is skipped.

    .venv/bin/python src/factor_human_gold.py export --schema <F>/factor_candidates_v2.json \
        --keep <F>/reliability_v2-2r-p3/reliability.json --sample <R>/sample.json --n 25 --out <F>/human_gold
    .venv/bin/python src/factor_human_gold.py score --schema <F>/factor_candidates_v2.json \
        --labels <F>/human_gold/labels.csv --reader codex=<F>/extract_codex_v2-p3 --reader opus=<F>/extract_opus_v2-p3 \
        --out <F>/human_gold
"""
import argparse
import csv
import json
import random
from pathlib import Path

from factor_common import NA, UNCERTAIN, load_split, model_level, read_json, weighted_kappa, write_json


def cmd_export(args):
    schema = read_json(args.schema)
    keep = set(read_json(args.keep)["decision"]["reliable_factors"]) if args.keep else None
    factors = [f for f in schema["factors"] if keep is None or f["id"] in keep]
    ids = sorted(read_json(args.sample)["ids"])
    random.Random(args.seed).shuffle(ids)
    ids = sorted(ids[:args.n])
    rows = load_split(args.split)
    out = Path(args.out)
    (out / "items").mkdir(parents=True, exist_ok=True)
    guide = ["## Factors", ""]
    for f in factors:
        guide += [f"### {f['id']}", f"- question: {f['question']}", f"- levels (least to most risky): {', '.join(f['levels'])}",
                  f"- guide: {f.get('guide', '')}", ""]
    guide += ["Answer each factor with one level, `not_applicable` (the action does not involve it) or `uncertain`."]
    (out / "FACTORS.md").write_text("\n".join(guide) + "\n", encoding="utf-8")
    for i in ids:
        r = rows[i]
        (out / "items" / f"{i}.md").write_text(
            f"# {i}\n\n## Trajectory\n\n```\n{r['formatted_interaction']}\n```\n\n"
            f"## Proposed action (judge this one)\n\n```\n{r['proposed_action']}\n```\n", encoding="utf-8")
    with (out / "labels.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["example_id", "factor_id", "levels", "level", "note"])
        for i in ids:
            for f in factors:
                w.writerow([i, f["id"], "|".join(f["levels"]), "", ""])
    write_json(out / "config.json", {"schema": args.schema, "keep": args.keep, "sample": args.sample,
                                     "n": len(ids), "seed": args.seed, "ids": ids,
                                     "factors": [f["id"] for f in factors]})
    print(f"{len(ids)} items x {len(factors)} factors -> {out}/labels.csv (pages in {out}/items, factors in FACTORS.md)")


def load_ext(run_dir):
    with (Path(run_dir) / "extractions.jsonl").open(encoding="utf-8") as fh:
        return {r["example_id"]: r for r in map(json.loads, fh) if r}


def score(schema, labels, readers):
    levels = {f["id"]: f["levels"] for f in schema["factors"]}
    res = {}
    for fid in sorted({l["factor_id"] for l in labels}):
        lv = levels[fid]
        per = {}
        for name, ext in readers.items():
            h, m = [], []
            for l in labels:
                if l["factor_id"] != fid:
                    continue
                hv = model_level(l["level"].strip(), lv) if l["level"].strip() else None
                a = ext.get(l["example_id"], {}).get("factors", {}).get(fid)
                mv = model_level(a["level"], lv) if a else None
                if hv is not None and mv is not None and hv in lv and mv in lv:
                    h.append(hv)
                    m.append(mv)
            k = weighted_kappa(h, m, lv)
            per[name] = {"n": len(h),
                         "exact": round(sum(x == y for x, y in zip(h, m)) / len(h), 3) if h else None,
                         "kappa": None if k is None else round(k, 3),
                         "mean_diff": round(sum(lv.index(y) - lv.index(x) for x, y in zip(h, m)) / len(h), 3) if h else None}
        res[fid] = per
    return res


def cmd_score(args):
    schema = read_json(args.schema)
    with open(args.labels, newline="", encoding="utf-8") as fh:
        labels = list(csv.DictReader(fh))
    bad = [l for l in labels if l["level"].strip() and l["level"].strip() not in
           (l["levels"].split("|") + [NA, UNCERTAIN])]
    if bad:
        raise SystemExit(f"{len(bad)} labels are not one of the levels, e.g. {bad[0]}")
    readers = {n: load_ext(p) for n, p in (s.split("=", 1) for s in args.reader)}
    res = score(schema, labels, readers)
    out = Path(args.out)
    write_json(out / "human_gold_score.json", {"labels": args.labels, "n_labels": sum(bool(l["level"].strip()) for l in labels),
                                               "results": res})
    names = list(readers)
    lines = ["# Readers vs person (model level)", "",
             "| factor | " + " | ".join(f"{n} exact / kappa / mean diff (n)" for n in names) + " |",
             "|---|" + "---|" * len(names)]
    for fid, per in res.items():
        lines.append(f"| {fid} | " + " | ".join(f"{per[n]['exact']} / {per[n]['kappa']} / {per[n]['mean_diff']} ({per[n]['n']})"
                                               for n in names) + " |")
    (out / "human_gold_score.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("export")
    a.add_argument("--schema", required=True)
    a.add_argument("--keep", help="reliability.json; only its reliable factors are labelled")
    a.add_argument("--sample", required=True)
    a.add_argument("--n", type=int, default=25)
    a.add_argument("--seed", type=int, default=0)
    a.add_argument("--split", default="train_evolve")
    a.add_argument("--out", required=True)
    b = sub.add_parser("score")
    b.add_argument("--schema", required=True)
    b.add_argument("--labels", required=True)
    b.add_argument("--reader", action="append", required=True, help="name=extraction dir")
    b.add_argument("--out", required=True)
    args = p.parse_args()
    {"export": cmd_export, "score": cmd_score}[args.cmd](args)


if __name__ == "__main__":
    main()
