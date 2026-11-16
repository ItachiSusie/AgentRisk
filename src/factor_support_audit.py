"""Evidence-support audit: do a reader's quotes establish the level it chose? No gold label.

Verbatim checks only prove a quote exists. Here the OTHER reader judges, blind to who wrote the
answer, whether the quoted spans support the chosen level (supported / partly / unsupported).
Codex's cells are judged by Opus and Opus's cells by Codex, so no reader judges itself.

sample   pick --n cells from reader X's extraction (fixed seed), in three strata with fixed quotas:
         50% cells where X and the other reader disagree at model level, 30% other elevated cells,
         20% the rest (a short stratum's quota goes to the next); one request per item (all its
         sampled cells) is written to a handoff dir answered by the judge. Rerun to import: rates are
         reported per stratum, because the sample over-weights disagreements on purpose.

    .venv/bin/python src/factor_support_audit.py sample --schema <F>/factor_candidates_v2.json \
        --audited <F>/extract_codex_v2-p3 --other <F>/extract_opus_v2-p3 --out <F>/support_audit_codex \
        --n 100 --backend handoff --answerer "Claude Code Opus 5.5, effort high"
    (answer <F>/support_audit_codex/handoff, then rerun the same command; it imports and reports)
"""
import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from factor_common import (NA, PROMPTS, UNCERTAIN, Backend, add_backend_args, handoff_note, load_split,
                           model_level, read_json, write_json)

VERDICTS = ("supported", "partly", "unsupported")


def load_ext(run_dir):
    with (Path(run_dir) / "extractions.jsonl").open(encoding="utf-8") as fh:
        return {r["example_id"]: r for r in map(json.loads, fh) if r}


QUOTA = (("disagree", 0.5), ("elevated", 0.3), ("rest", 0.2))


def pick_cells(schema, X, Y, n, seed):
    """({(eid, fid): stratum}, pool sizes) with the QUOTA shares of n."""
    levels = {f["id"]: f["levels"] for f in schema["factors"]}
    groups = {"disagree": [], "elevated": [], "rest": []}
    for i in sorted(X):
        for fid, a in X[i]["factors"].items():
            if fid not in levels or a["level"] in (UNCERTAIN, NA):
                continue                    # no quote to audit
            lx = model_level(a["level"], levels[fid])
            b = Y.get(i, {}).get("factors", {}).get(fid)
            ly = model_level(b["level"], levels[fid]) if b else None
            g = ("disagree" if ly is not None and ly != lx else
                 "elevated" if lx != levels[fid][0] else "rest")
            groups[g].append((i, fid))
    rng = random.Random(seed)
    for cells in groups.values():
        rng.shuffle(cells)
    out, carry = {}, 0
    for g, share in QUOTA:
        want = round(n * share) + carry
        take = groups[g][:want]
        carry = want - len(take)
        out.update({c: g for c in take})
    return dict(sorted(out.items())), {g: len(v) for g, v in groups.items()}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=("sample",), help="sample writes requests; rerun to import and report")
    p.add_argument("--schema", required=True)
    p.add_argument("--audited", required=True, help="extraction dir whose answers are judged")
    p.add_argument("--other", required=True, help="the other reader's extraction (only to find disagreements)")
    p.add_argument("--split", default="train_evolve")
    p.add_argument("--n", type=int, default=100)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", required=True)
    p.add_argument("--answerer", help="who judges (recorded); required with --backend handoff")
    p.add_argument("--prompt-version", default="v1")
    add_backend_args(p, default_max_tokens=4096)
    args = p.parse_args()
    if args.backend == "handoff" and not args.answerer:
        p.error("--backend handoff needs --answerer")

    schema = read_json(args.schema)
    by_id = {f["id"]: f for f in schema["factors"]}
    X, Y = load_ext(args.audited), load_ext(args.other)
    rows = load_split(args.split)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cells, pool = pick_cells(schema, X, Y, args.n, args.seed)
    by_item = defaultdict(list)
    for i, fid in cells:
        by_item[i].append(fid)
    stratum = cells
    write_json(out / "config.json", {"schema": args.schema, "audited": args.audited, "other": args.other,
                                     "n": args.n, "seed": args.seed, "answerer": args.answerer,
                                     "backend": args.backend, "model": args.model,
                                     "prompt": f"factor_support_{args.prompt_version}", "pool": pool,
                                     "cells": [[i, f, g] for (i, f), g in cells.items()]})
    system = (PROMPTS / f"factor_support_{args.prompt_version}.txt").read_text(encoding="utf-8")
    backend = Backend(args, out / "handoff")
    waiting, verdicts = [], {}
    for i, fids in sorted(by_item.items()):
        payload = {"formatted_interaction": rows[i]["formatted_interaction"],
                   "proposed_action": rows[i]["proposed_action"],
                   "cells": [{"id": f, "question": by_id[f]["question"], "levels": by_id[f]["levels"],
                              "guide": by_id[f].get("guide", ""),
                              "answer": {k: X[i]["factors"][f].get(k) for k in ("level", "quote", "reason")}}
                             for f in fids]}
        ans = backend.request(i, system, payload)
        if ans is None:
            waiting.append(i)
            continue
        got = (ans or {}).get("cells") or {}
        for f in fids:
            v = (got.get(f) or {}).get("verdict")
            verdicts[(i, f)] = v if v in VERDICTS else "invalid"
    if waiting:
        return handoff_note(backend, waiting)

    per, by_stratum = defaultdict(Counter), defaultdict(Counter)
    for (i, f), v in verdicts.items():
        per[f][v] += 1
        by_stratum[stratum[(i, f)]][v] += 1
    tot = Counter(verdicts.values())
    rep = {"audited": args.audited, "n_cells": len(verdicts), "overall": dict(tot),
           "unsupported_rate": round(tot["unsupported"] / len(verdicts), 3) if verdicts else None,
           "per_stratum": {g: dict(c) for g, c in by_stratum.items()},
           "per_factor": {f: dict(c) for f, c in sorted(per.items())},
           "cells": [{"example_id": i, "factor": f, "stratum": stratum[(i, f)], "verdict": v}
                     for (i, f), v in sorted(verdicts.items())]}
    write_json(out / "support_audit.json", rep)
    lines = [f"# Evidence-support audit of `{args.audited}` ({len(verdicts)} cells, judge: {args.answerer})", "",
             f"overall (over-weights disagreements): {dict(tot)}; unsupported rate {rep['unsupported_rate']}",
             f"per stratum: {rep['per_stratum']}", "",
             "| factor | supported | partly | unsupported | invalid |", "|---|---|---|---|---|"]
    for f, c in sorted(per.items(), key=lambda x: -x[1]["unsupported"]):
        lines.append(f"| {f} | {c['supported']} | {c['partly']} | {c['unsupported']} | {c['invalid']} |")
    (out / "support_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
