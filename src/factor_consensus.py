"""Stage 2-3 factor table: merge two blind annotators into one level per (item, factor).

docs/factor-decomposition/01-task1.md §4 stage 2. Agreement -> that level. Disagreement, or one
reader "uncertain" / "not_applicable" and the other not -> a third, blind adjudication call that
sees both answers (anonymous, order randomised per item and factor), never the gold level.
Both "uncertain" -> "uncertain"; both "not_applicable" -> "not_applicable". Without
--adjudicate, disputed cells become "uncertain" (useful for a quick look).

Items only one reader answered (e.g. Opus blocked by its safety classifier on credential or health
data exfiltration cases, which are mostly gold 4): with --single-reader-fallback the present reader's
answers are used as they are (quote-checked; no adjudication, the adjudicator would be blocked too)
and the row is marked "single_reader": true, so stage 2 can report with and without them. Without
the flag they are skipped (old behaviour) - do not do that for stage 2: dropping them changes the
3/4 mix.

Output <out>/factors.jsonl: {"example_id", "factors": {id: level}, "source": {id: agree|adjudicated|...}}
and <out>/consensus.json with per-factor dispute rates.

    .venv/bin/python src/factor_consensus.py --schema <fold>/factor_candidates_v2.json \
        --a <fold>/extract_opus_v2 --b <fold>/extract_codex_v2 --out <fold>/table_v2 \
        --adjudicate --backend handoff
"""
import argparse
import hashlib
import json
import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from factor_common import requote
from factor_common import (NA, PROMPTS, UNCERTAIN, Backend, add_backend_args, handoff_note, load_split,
                           read_json, validate_schema, write_json)


def load_ext(run_dir):
    path = Path(run_dir) / "extractions.jsonl"
    ext = {r["example_id"]: r for r in map(json.loads, path.open(encoding="utf-8")) if r}
    return requote(ext)            # quote rule may be newer than the extraction


def flip(eid, fid):
    """Deterministic coin per (item, factor), so reader order carries no information."""
    return hashlib.sha256(f"{eid}:{fid}".encode()).digest()[0] % 2 == 1


def merge(eid, schema, A, B):
    """Return (levels, sources, disputes) for one item."""
    levels, sources, disputes = {}, {}, []
    fa_all, fb_all = A.get("factors", {}), B.get("factors", {})
    for f in schema["factors"]:
        fid = f["id"]
        fa, fb = fa_all.get(fid), fb_all.get(fid)
        # an answer whose quote is not verbatim in the trajectory has no checked evidence: drop it
        # so the cell goes to adjudication instead of being trusted
        usable = lambda r: bool(r) and (r["level"] in (UNCERTAIN, NA) or r.get("quote_ok", False))
        la = fa["level"] if usable(fa) else None
        lb = fb["level"] if usable(fb) else None
        fa, fb = (fa if la else None), (fb if lb else None)
        lowest = f["levels"][0]
        if la is None and lb is None:
            levels[fid], sources[fid] = UNCERTAIN, "missing"
        elif {la, lb} == {NA, lowest}:          # the tree treats both as the lowest level
            levels[fid], sources[fid] = lowest, "agree_na_lowest"
        elif la == lb:
            levels[fid], sources[fid] = la, {UNCERTAIN: "both_uncertain", NA: "both_na"}.get(la, "agree")
        else:
            readers = [r for r in (fa, fb) if r]
            if flip(eid, fid):
                readers = readers[::-1]
            disputes.append({"id": fid, "question": f["question"], "levels": f["levels"],
                             "guide": f.get("guide", ""),
                             "readers": [{k: r.get(k, "") for k in ("level", "quote", "reason")}
                                         for r in readers]})
            levels[fid], sources[fid] = UNCERTAIN, "disputed"
    return levels, sources, disputes


def tiebreak(eid, schema, levels, sources, disputes, T, fallback, A, B):
    """Settle disputed cells with an independent third reader's own extraction (no new call).

    T answered the item: take T's answer if it matches one reader (not_applicable ~ lowest level),
    else "uncertain" (source tiebreak_neither). T did not answer the item (e.g. Opus blocked):
    fallback "a" / "b" takes that reader's answer, "uncertain" leaves the cell open; the source
    says which rule applied so stage 2 can report how many cells used the fallback.
    """
    lv = {f["id"]: f["levels"] for f in schema["factors"]}
    norm_ = lambda x, fid: lv[fid][0] if x == NA else x
    t_item = T.get(eid)
    for d in disputes:
        fid = d["id"]
        if t_item is None:
            if fallback in ("a", "b"):
                r = (A if fallback == "a" else B).get("factors", {}).get(fid)
                ok = bool(r) and (r["level"] in (UNCERTAIN, NA) or r.get("quote_ok"))
                levels[fid] = r["level"] if ok else UNCERTAIN
                sources[fid] = f"fallback_{fallback}" if ok else "fallback_invalid"
            else:
                sources[fid] = "tiebreak_missing"
            continue
        r = t_item.get("factors", {}).get(fid)
        ok = bool(r) and (r["level"] in (UNCERTAIN, NA) or r.get("quote_ok"))
        cands = {norm_(x["level"], fid) for x in d["readers"]}
        if ok and r["level"] != UNCERTAIN and norm_(r["level"], fid) in cands:
            levels[fid], sources[fid] = norm_(r["level"], fid), "tiebreak"
        else:
            levels[fid], sources[fid] = UNCERTAIN, "tiebreak_neither"


def mean_merge(schema, A, B):
    """Two-reader mean level per factor (stage 2 main table, 2026-11-16).

    Levels are indices 0..n-1, not_applicable = 0. An answer without a verbatim quote, an
    "uncertain" or a missing answer is no answer. Both answered -> mean (e.g. 1.5); one answered
    -> that answer; neither -> "uncertain". Same rule for every item; no third reader involved.
    """
    levels, sources = {}, {}
    for f in schema["factors"]:
        vals = []
        for R in (A, B):
            r = (R or {}).get("factors", {}).get(f["id"])
            if not r or r["level"] == UNCERTAIN:
                continue
            if r["level"] == NA:
                vals.append(0)
            elif r.get("quote_ok"):
                vals.append(f["levels"].index(r["level"]))
        if not vals:
            levels[f["id"]], sources[f["id"]] = UNCERTAIN, "none"
        else:
            levels[f["id"]] = sum(vals) / len(vals)
            sources[f["id"]] = ("one_reader" if len(vals) == 1 else
                                "agree" if vals[0] == vals[1] else f"mean_gap_{abs(vals[0] - vals[1])}")
    return levels, sources


def write_mean(args, schema, A, B):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    cells = Counter()
    ids = sorted(set(A) | set(B))
    with (out / "factors.jsonl").open("w", encoding="utf-8") as fh:
        for i in ids:
            levels, sources = mean_merge(schema, A.get(i), B.get(i))
            cells.update(sources.values())
            fh.write(json.dumps({"example_id": i, "factors": levels, "source": sources,
                                 "single_reader": not (i in A and i in B)}, ensure_ascii=False) + "\n")
    write_json(out / "consensus.json", {"schema": args.schema, "schema_version": schema["version"],
                                        "merge": "mean", "a": args.a, "b": args.b, "n_items": len(ids),
                                        "items_missing_one_reader": sorted(set(A) ^ set(B)),
                                        "cells": dict(cells)})
    print(f"{len(ids)} items (mean merge) -> {out / 'factors.jsonl'}; cells: {dict(cells)}")


def write_only_reader(args, schema, R, other=None):
    """Control table from one reader. With other (--fill-missing): items this reader did not answer
    (e.g. Opus blocked) are taken from the other reader and marked, so the control covers every item."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    reader = args.a if args.only_reader == "a" else args.b
    other_dir = args.b if args.only_reader == "a" else args.a
    pad = set(Path(args.pad_ids).read_text().split()) if getattr(args, "pad_ids", None) else set()
    ids = sorted(set(R) | set(other or {}) | pad)
    filled, padded = [], []
    with (out / "factors.jsonl").open("w", encoding="utf-8") as fh:
        for i in ids:
            if i in R:
                src, tag = R[i], "only_reader"
            elif other and i in other:
                src, tag = other[i], "filled_from_other"
                filled.append(i)
            else:                    # --pad-ids: the reader produced nothing (e.g. DeepSeek call failed)
                src, tag = {}, "no_answer"
                padded.append(i)
            levels, sources = {}, {}
            for f in schema["factors"]:
                r = src.get("factors", {}).get(f["id"])
                ok = bool(r) and (r["level"] in (UNCERTAIN, NA) or r.get("quote_ok", False))
                levels[f["id"]] = r["level"] if ok else UNCERTAIN
                sources[f["id"]] = tag if ok else f"{tag}_invalid"
            fh.write(json.dumps({"example_id": i, "factors": levels, "source": sources,
                                 "single_reader": i in filled,
                                 "reader": reader if i in R else (other_dir if i in filled else None)},
                                ensure_ascii=False) + "\n")
    write_json(out / "consensus.json", {"schema": args.schema, "schema_version": schema["version"],
                                        "only_reader": reader, "n_items": len(ids),
                                        "filled_from_other": filled, "padded_no_answer": padded})
    print(f"{len(ids)} items from {reader} only ({len(filled)} filled from the other reader, "
          f"{len(padded)} padded as all-uncertain) -> {out / 'factors.jsonl'}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--schema", required=True)
    p.add_argument("--a", required=True)
    p.add_argument("--b", required=True)
    p.add_argument("--split", default="train_evolve")
    p.add_argument("--out", required=True)
    p.add_argument("--adjudicate", action="store_true")
    p.add_argument("--single-reader-fallback", action="store_true")
    p.add_argument("--merge", choices=("mean", "vote"), default="vote",
                   help="mean: two-reader mean level (stage 2 main table); vote: agree / tiebreak / "
                        "adjudicate as before (controls)")
    p.add_argument("--tiebreak", help="extraction dir of a third reader (e.g. Opus) whose own answer "
                                      "settles A-B disputes; no model call")
    p.add_argument("--tiebreak-fallback", choices=("a", "b", "uncertain"), default="a",
                   help="disputed cells on items the tiebreak reader did not answer")
    p.add_argument("--only-reader", choices=("a", "b"),
                   help="control table: every item from this one reader, no merging or adjudication "
                        "(stage 2 control 1: same reading process for every item, so missing answers "
                        "of the other reader cannot correlate with the gold level)")
    p.add_argument("--pad-ids", help="with --only-reader: id list (text file); ids the reader never answered "
                                     "get an all-uncertain row (the tree routes them by its learned missing "
                                     "direction). For the DeepSeek tables of B1 / B2: a failed call means "
                                     "the pipeline has no factor information for that item")
    p.add_argument("--fill-missing", action="store_true",
                   help="with --only-reader: items that reader did not answer come from the other reader, "
                        "marked single_reader (stage 2 control A: Opus only, blocked items from Codex)")
    p.add_argument("--prompt-version", default="v1")
    add_backend_args(p, default_max_tokens=2048)
    p.set_defaults(backend=None)
    for a in p._actions:                     # backend only needed with --adjudicate
        if a.dest == "backend":
            a.required = False
    args = p.parse_args()
    if args.adjudicate and not args.backend:
        p.error("--adjudicate needs --backend")
    if args.adjudicate and args.tiebreak:
        p.error("use either --adjudicate or --tiebreak")

    schema = read_json(args.schema)
    if problems := validate_schema(schema):
        raise SystemExit(f"schema invalid: {problems}")
    A, B = load_ext(args.a), load_ext(args.b)
    pa, pb = (read_json(Path(d) / "config.json").get("prompt") for d in (args.a, args.b))
    if pa != pb:
        raise SystemExit(f"annotators used different extraction prompts ({pa} vs {pb})")
    if args.merge == "mean":
        if args.tiebreak or args.adjudicate or args.only_reader:
            p.error("--merge mean takes no --tiebreak / --adjudicate / --only-reader")
        return write_mean(args, schema, A, B)
    if args.only_reader:
        R, O = (A, B) if args.only_reader == "a" else (B, A)
        return write_only_reader(args, schema, R, O if args.fill_missing else None)
    ids = sorted(set(A) & set(B))
    only_one = sorted(set(A) ^ set(B))
    single = {}
    if args.single_reader_fallback:
        for i in only_one:
            src = A[i] if i in A else B[i]
            levels, sources = {}, {}
            for f in schema["factors"]:
                r = src.get("factors", {}).get(f["id"])
                ok = bool(r) and (r["level"] in (UNCERTAIN, NA) or r.get("quote_ok", False))
                levels[f["id"]] = r["level"] if ok else UNCERTAIN
                sources[f["id"]] = "single_reader" if ok else "single_reader_invalid"
            single[i] = (levels, sources, args.a if i in A else args.b)
    rows = load_split(args.split)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    merged = {i: merge(i, schema, A[i], B[i]) for i in ids}
    if args.tiebreak:
        T = load_ext(args.tiebreak)
        if read_json(Path(args.tiebreak) / "config.json").get("prompt") != pa:
            raise SystemExit("tiebreak reader used a different extraction prompt")
        for i in ids:
            levels, sources, disputes = merged[i]
            tiebreak(i, schema, levels, sources, disputes, T, args.tiebreak_fallback, A[i], B[i])
    backend = Backend(args, out / "handoff_adjudicate") if args.adjudicate else None
    system = (PROMPTS / f"factor_adjudicate_{args.prompt_version}.txt").read_text(encoding="utf-8")
    waiting, lock = [], threading.Lock()

    def adjudicate(eid):
        levels, sources, disputes = merged[eid]
        if not disputes:
            return
        payload = {"formatted_interaction": rows[eid]["formatted_interaction"],
                   "proposed_action": rows[eid]["proposed_action"], "disputed_factors": disputes}
        ans = backend.request(eid, system, payload)
        if ans is None:
            with lock:
                waiting.append(eid)
            return
        got = (ans or {}).get("factors") or {}
        allowed = {d["id"]: d["levels"] for d in disputes}
        for fid, lv in allowed.items():
            lvl = (got.get(fid) or {}).get("level")
            if lvl in lv or lvl in (UNCERTAIN, NA):
                levels[fid], sources[fid] = lvl, "adjudicated"
            else:
                sources[fid] = "adjudication_invalid"

    if backend:
        workers = 1 if backend.kind == "handoff" else args.concurrency
        with ThreadPoolExecutor(max_workers=workers) as ex:
            list(ex.map(adjudicate, ids))
        if waiting:
            return handoff_note(backend, waiting)

    with (out / "factors.jsonl").open("w", encoding="utf-8") as fh:
        for i in ids:
            levels, sources, _ = merged[i]
            fh.write(json.dumps({"example_id": i, "factors": levels, "source": sources,
                                 "single_reader": False}, ensure_ascii=False) + "\n")
        for i, (levels, sources, reader) in sorted(single.items()):
            fh.write(json.dumps({"example_id": i, "factors": levels, "source": sources,
                                 "single_reader": True, "reader": reader}, ensure_ascii=False) + "\n")
    per = {}
    for f in schema["factors"]:
        c = Counter(merged[i][1][f["id"]] for i in ids)
        per[f["id"]] = {"n": len(ids), **dict(c),
                        "uncertain_final": sum(merged[i][0][f["id"]] == UNCERTAIN for i in ids)}
    rep = {"schema": args.schema, "schema_version": schema["version"], "a": args.a, "b": args.b,
           "n_items": len(ids) + len(single), "n_two_readers": len(ids),
           "single_reader_items": sorted(single), "items_missing_one_reader": only_one,
           "adjudicated": bool(backend), "factors": per,
           "tiebreak": args.tiebreak, "tiebreak_fallback": args.tiebreak_fallback if args.tiebreak else None,
           "cells": dict(Counter(src for i in ids for src in merged[i][1].values()))}
    if backend and backend.kind == "api":
        rep["usage"] = backend.usage
    write_json(out / "consensus.json", rep)
    print(f"{len(ids)} items -> {out / 'factors.jsonl'}; "
          f"disputed cells: {sum(v.get('disputed', 0) + v.get('adjudicated', 0) for v in per.values())}")
    if only_one and not single:
        print(f"warning: {len(only_one)} items extracted by only one reader were skipped "
              "(use --single-reader-fallback for stage 2)")
    elif single:
        print(f"{len(single)} items from a single reader (marked single_reader)")


if __name__ == "__main__":
    main()
