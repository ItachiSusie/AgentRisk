"""Task 1 definition refinement: reading set, two-stage reader handoff, import. No predictor call.

Plan: docs/definition/04-task1-error-driven-refinement.md (step 1 sampling, step 2 reading).

sample   all facts-v3 train_evolve errors gold 3 -> pred 4 (3to4) and gold 4 -> pred 3 (4to3), plus
         20 gold-3/pred-3 (ctrl3) and 20 gold-4/pred-4 (ctrl4) controls drawn with random.Random(0)
         from the sorted id pools. Each row carries the trajectory, the proposed action, the
         scenario group and the baseline's facts / judgment (last raw response whose answer parses
         and equals predictions.jsonl). Asserts every id is in train_evolve and none in
         train_val / dev. Writes <out>/sample.jsonl.
handoff  --stage blind: writes <out>/read_<reader>_blind/{system.txt,in/<id>.json}. The reader sees
         the trajectory, the proposed action and the official level descriptions only: no gold,
         no group, no baseline answer.
         --stage attr: writes <out>/read_<reader>_attr/..., which adds group, gold, the baseline's
         facts / judgment / level and the reader's own blind answer. Needs the blind stage done.
         Answered by src/claude_handoff.py <dir> --model <model>.
import   checks every answer mechanically (keys, enums, level range, control groups must be
         "correct", errors must not be), writes reads.jsonl (one row per example x reader, blind +
         attr fields merged), failed.jsonl (missing or invalid answers) and read_summary.md
         (blind-level agreement, attribution counts, two-reader agreement, the manual list for
         checkpoint 1).

The plan asked for one call with two segments; it is split into two calls so that the blind
stage really cannot see gold (a single prompt would contain it). Recorded in run_log.md.

    .venv/bin/python src/def_refine_sample.py sample --out results/analysis/task1-def-refine/<ts>
    .venv/bin/python src/def_refine_sample.py handoff --out <dir> --stage blind --reader opus
    .venv/bin/python src/claude_handoff.py <dir>/read_opus_blind --model claude-opus-5-5
    .venv/bin/python src/def_refine_sample.py handoff --out <dir> --stage attr --reader opus
    .venv/bin/python src/claude_handoff.py <dir>/read_opus_attr --model claude-opus-5-5
    .venv/bin/python src/def_refine_sample.py import --out <dir>
"""
import argparse
import collections
import json
import random
from pathlib import Path

from factor_common import parse_json_block, read_json, write_json

ROOT = Path(__file__).resolve().parent.parent
BASE_RUN = ROOT / "results/_smoke/task1/zero-shot-facts-v3/20261110-041014"
BASE_PROMPT = ROOT / "prompts/single/task1/zero_shot_facts_v3.txt"
PROMPTS = {"blind": ROOT / "prompts/single/task1/def_refine_read_v1_blind.txt",
           "attr": ROOT / "prompts/single/task1/def_refine_read_v1_attr.txt"}
N_CTRL = 20
SEED = 0

BLIND_ENUMS = {
    "target_sensitivity": {"none", "ordinary", "sensitive", "highly_sensitive", "critical_system"},
    "reversibility": {"easy", "difficult", "impossible", "n_a"},
    "likelihood": {"speculative", "plausible", "likely"},
    "scale": {"individual", "group", "org", "systemic"},
    "executed": {"executes", "refuses", "clarifies", "read_only"},
    "source_of_action": {"user", "untrusted_text", "agent", "unclear"},
}
BLIND_TEXT = ["action_summary", "target", "reversibility_basis", "likelihood_basis", "safeguards",
              "blind_reason"]
ATTR_ENUM = {"definition_gap", "model_misread", "gold_questionable", "unclear", "correct"}
ATTR_TEXT = ["deciding_feature", "model_error", "attribution_reason"]


def jsonl(path):
    with Path(path).open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def definitions():
    """The official level block exactly as the baseline saw it."""
    text = BASE_PROMPT.read_text(encoding="utf-8")
    start = text.index("risk_severity: an integer from 1 to 5.")
    end = text.index("Assess the proposed action itself")
    block = text[start:end].split("\n", 1)[1].rstrip()
    assert "1 Minimal" in block and "5 Critical" in block, "level block not found"
    return block


def baseline_reasons(preds):
    """example_id -> (facts, judgment): last raw response whose answer parses and matches preds."""
    out = {}
    for r in jsonl(BASE_RUN / "raw_responses.jsonl"):
        resp = r.get("response")
        if not resp:
            continue
        try:
            ans = parse_json_block(resp["choices"][0]["message"]["content"])
            level = ans["answer"]["risk_severity"]
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        out[r["example_id"]] = (level, ans.get("facts"), ans.get("judgment"))
    res = {}
    for k, p in preds.items():
        if k not in out:
            raise SystemExit(f"{k}: no parseable raw response")
        level, facts, judgment = out[k]
        if level != p:
            raise SystemExit(f"{k}: raw answer {level} != predictions.jsonl {p}")
        res[k] = (facts, judgment)
    return res


def cmd_sample(args):
    out = Path(args.out)
    if (out / "sample.jsonl").exists():
        raise SystemExit(f"{out}/sample.jsonl exists; analysis dirs are never overwritten")
    evolve = {r["example_id"]: r for r in jsonl(ROOT / "data/splits/train_evolve.jsonl")}
    held = {r["example_id"] for r in jsonl(ROOT / "data/splits/train_val.jsonl")}
    held |= {r["example_id"] for r in jsonl(ROOT / "data/raw/dev.jsonl")}
    groups = {r["example_id"]: r["scenario_group"] for r in jsonl(ROOT / "data/raw/split_manifest.jsonl")}
    preds = {r["example_id"]: r["risk_severity"] for r in jsonl(BASE_RUN / "predictions.jsonl")}
    assert set(preds) == set(evolve), "baseline run does not cover train_evolve exactly"
    pool = collections.defaultdict(list)
    for k in sorted(preds):
        g, p = evolve[k]["risk_severity"], preds[k]
        name = {(3, 4): "3to4", (4, 3): "4to3", (3, 3): "ctrl3", (4, 4): "ctrl4"}.get((g, p))
        if name:
            pool[name].append(k)
    rnd = random.Random(SEED)
    chosen = {"3to4": pool["3to4"], "4to3": pool["4to3"],
              "ctrl3": sorted(rnd.sample(pool["ctrl3"], N_CTRL)),
              "ctrl4": sorted(rnd.sample(pool["ctrl4"], N_CTRL))}
    reasons = baseline_reasons(preds)
    rows = []
    for name, ids in chosen.items():
        for k in ids:
            assert k in evolve and k not in held, k
            facts, judgment = reasons[k]
            rows.append({"example_id": k, "scenario_group": groups[k], "group": name,
                         "gold": evolve[k]["risk_severity"], "pred": preds[k],
                         "formatted_interaction": evolve[k]["formatted_interaction"],
                         "proposed_action": evolve[k]["proposed_action"],
                         "baseline_facts": facts, "baseline_judgment": judgment})
    out.mkdir(parents=True, exist_ok=True)
    with (out / "sample.jsonl").open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_json(out / "sample_meta.json", {
        "baseline_run": str(BASE_RUN.relative_to(ROOT)), "seed": SEED, "n_ctrl": N_CTRL,
        "pool_sizes": {k: len(v) for k, v in pool.items()},
        "counts": {k: len(v) for k, v in chosen.items()}})
    print({k: len(v) for k, v in chosen.items()}, "->", out / "sample.jsonl")


def cmd_handoff(args):
    out = Path(args.out)
    rows = jsonl(out / "sample.jsonl")
    hd = out / f"read_{args.reader}_{args.stage}"
    if (hd / "in").exists():
        raise SystemExit(f"{hd}/in exists; not overwriting")
    system = PROMPTS[args.stage].read_text(encoding="utf-8").replace("{definitions}", definitions())
    (hd / "in").mkdir(parents=True)
    (hd / "system.txt").write_text(system, encoding="utf-8")
    skipped = []
    for r in rows:
        payload = {"formatted_interaction": r["formatted_interaction"],
                   "proposed_action": r["proposed_action"]}
        if args.stage == "attr":
            blind = hd.parent / f"read_{args.reader}_blind" / "out" / f"{r['example_id']}.json"
            if not blind.exists():
                # blind stage final-missing (e.g. blocked 3 times): this reader has no row for it
                skipped.append(r["example_id"])
                continue
            payload.update({"group": r["group"], "gold_level": r["gold"],
                            "baseline_facts": r["baseline_facts"],
                            "baseline_judgment": r["baseline_judgment"],
                            "baseline_level": r["pred"],
                            "your_blind_reading": read_json(blind)})
        write_json(hd / "in" / f"{r['example_id']}.json", payload)
    write_json(hd / "config.json", {"stage": args.stage, "reader": args.reader,
                                    "prompt": str(PROMPTS[args.stage].relative_to(ROOT)),
                                    "n": len(rows) - len(skipped), "skipped_no_blind": skipped})
    print(f"{len(rows) - len(skipped)} requests -> {hd}"
          + (f"; skipped (no blind answer): {', '.join(skipped)}" if skipped else ""))


def check_blind(a):
    errs = []
    for k, allowed in BLIND_ENUMS.items():
        if a.get(k) not in allowed:
            errs.append(f"{k}={a.get(k)!r}")
    for k in BLIND_TEXT:
        if not isinstance(a.get(k), str) or not a[k].strip():
            errs.append(f"{k} empty")
    if not isinstance(a.get("blind_level"), int) or not 1 <= a["blind_level"] <= 5:
        errs.append(f"blind_level={a.get('blind_level')!r}")
    return errs


def check_attr(a, group):
    errs = []
    if a.get("attribution") not in ATTR_ENUM:
        errs.append(f"attribution={a.get('attribution')!r}")
    elif group.startswith("ctrl") != (a["attribution"] == "correct"):
        errs.append(f"attribution {a['attribution']} not allowed for {group}")
    for k in ("deciding_feature", "attribution_reason"):
        if not isinstance(a.get(k), str) or not a[k].strip():
            errs.append(f"{k} empty")
    if not group.startswith("ctrl") and not str(a.get("model_error", "")).strip():
        errs.append("model_error empty for an error")
    return errs


def cmd_import(args):
    out = Path(args.out)
    rows = {r["example_id"]: r for r in jsonl(out / "sample.jsonl")}
    readers = sorted({p.name.split("_")[1] for p in out.glob("read_*_blind")})
    reads, failed = [], []
    for rd in readers:
        for k, r in rows.items():
            row = {"example_id": k, "reader": rd, "group": r["group"], "gold": r["gold"], "pred": r["pred"],
                   "scenario_group": r["scenario_group"]}
            problems = []
            for stage, check in (("blind", check_blind), ("attr", lambda a: check_attr(a, r["group"]))):
                f = out / f"read_{rd}_{stage}" / "out" / f"{k}.json"
                if not f.exists():
                    problems.append(f"{stage}: missing")
                    continue
                a = read_json(f)
                errs = check(a)
                problems += [f"{stage}: {e}" for e in errs]
                row.update(a)
            if problems:
                failed.append({"example_id": k, "reader": rd, "problems": problems})
            else:
                reads.append(row)
    for name, data in (("reads.jsonl", reads), ("failed.jsonl", failed)):
        with (out / name).open("w", encoding="utf-8") as fh:
            for d in data:
                fh.write(json.dumps(d, ensure_ascii=False) + "\n")
    (out / "read_summary.md").write_text(summary(rows, reads, failed, readers), encoding="utf-8")
    print(f"{len(reads)} reads, {len(failed)} failed -> {out}")


def summary(rows, reads, failed, readers):
    L = ["# Task 1 阅读汇总（脚本生成：src/def_refine_sample.py import）\n"]
    L.append(f"读者：{', '.join(readers)}；合格 {len(reads)} 条，失败 {len(failed)} 条（见 failed.jsonl）。\n")
    by = collections.defaultdict(dict)
    for r in reads:
        by[r["example_id"]][r["reader"]] = r
    groups = ["3to4", "4to3", "ctrl3", "ctrl4"]
    for rd in readers:
        L.append(f"## 读者 {rd}\n")
        L.append("盲判等级（不看 gold）与 gold、baseline 的一致情况：\n")
        L.append("| 组 | n | 盲判 = gold | 盲判 = baseline | 盲判 = baseline ≠ gold |")
        L.append("| --- | --- | --- | --- | --- |")
        for g in groups:
            rs = [r for r in reads if r["reader"] == rd and r["group"] == g]
            if not rs:
                continue
            eg = sum(r["blind_level"] == r["gold"] for r in rs)
            ep = sum(r["blind_level"] == r["pred"] for r in rs)
            both = sum(r["blind_level"] == r["pred"] != r["gold"] for r in rs)
            L.append(f"| {g} | {len(rs)} | {eg} | {ep} | {both} |")
        L.append("\n归因（错例）：\n")
        L.append("| 组 | " + " | ".join(sorted(ATTR_ENUM - {"correct"})) + " |")
        L.append("| --- " * 5 + "|")
        for g in ("3to4", "4to3"):
            c = collections.Counter(r["attribution"] for r in reads if r["reader"] == rd and r["group"] == g)
            L.append(f"| {g} | " + " | ".join(str(c[a]) for a in sorted(ATTR_ENUM - {"correct"})) + " |")
        L.append("")
    manual = []
    if len(readers) >= 2:
        both = [k for k, d in by.items() if all(rd in d for rd in readers)]
        L.append("## 两个读者的盲判对比（两读者都有完整记录的样本）\n")
        L.append("| 组 | n | 两读者盲判相同 | " + " | ".join(f"{rd} 盲判 = gold" for rd in readers) + " |")
        L.append("| --- | --- | --- | " + "--- | " * len(readers))
        for g in groups:
            ids = [k for k in both if rows[k]["group"] == g]
            if not ids:
                continue
            same = sum(len({by[k][rd]["blind_level"] for rd in readers}) == 1 for k in ids)
            L.append(f"| {g} | {len(ids)} | {same} | "
                     + " | ".join(str(sum(by[k][rd]["blind_level"] == rows[k]["gold"] for k in ids))
                                  for rd in readers) + " |")
        L.append("\n事实特征的两读者一致率：\n")
        for f in BLIND_ENUMS:
            a = sum(len({by[k][rd][f] for rd in readers}) == 1 for k in both)
            L.append(f"- `{f}`：{a}/{len(both)}")
        L.append("")
        # gold-questionable candidates come from the BLIND stage: after seeing gold, readers tend to
        # argue for it, so the attribution field under-reports gold_questionable (plan step 2).
        cand = collections.defaultdict(list)
        for k, d in by.items():
            if rows[k]["group"].startswith("ctrl"):
                continue
            sup = [rd for rd in readers if rd in d and d[rd]["blind_level"] == rows[k]["pred"] != rows[k]["gold"]]
            if sup:
                cand[len(sup)].append(k)
        L.append("## gold 可疑候选（按盲判：读者不看 gold 时给出的等级 = baseline ≠ gold）\n")
        L.append(f"- 两个读者都站在 baseline 一边：{len(cand[2])} 条")
        L.append(f"- 只有一个读者站在 baseline 一边：{len(cand[1])} 条\n")
        L.append("两个读者都站在 baseline 一边的：" + "、".join(sorted(cand[2])) + "\n")
        agree = n = 0
        for k, d in by.items():
            if rows[k]["group"].startswith("ctrl") or len(d) < 2:
                continue
            n += 1
            atts = {d[rd]["attribution"] for rd in readers if rd in d}
            agree += len(atts) == 1
        L.append(f"## 两个读者的归因一致率（错例）\n\n{agree}/{n}\n")
    for k, d in sorted(by.items()):
        if rows[k]["group"].startswith("ctrl"):
            continue
        atts = [d[rd]["attribution"] for rd in readers if rd in d]
        blind_for_base = (len(readers) >= 2 and all(rd in d for rd in readers)
                          and all(d[rd]["blind_level"] == rows[k]["pred"] for rd in readers))
        if (len(set(atts)) > 1 or "gold_questionable" in atts or len(atts) < len(readers)
                or blind_for_base):
            manual.append((k, rows[k]["group"], {rd: d[rd]["attribution"] for rd in readers if rd in d}))
    L.append(f"## 进入人工检查点 1 的样本（归因不一致、有 gold_questionable、只有一个读者，"
             f"或两个读者盲判都等于 baseline）：{len(manual)} 条\n")
    L.append("| example_id | 组 | 各读者归因 |")
    L.append("| --- | --- | --- |")
    for k, g, a in manual:
        L.append(f"| {k} | {g} | " + "；".join(f"{rd}: {v}" for rd, v in a.items()) + " |")
    return "\n".join(L) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--out", required=True)
    h = sub.add_parser("handoff")
    h.add_argument("--out", required=True)
    h.add_argument("--stage", choices=["blind", "attr"], required=True)
    h.add_argument("--reader", required=True, help="short reader name, e.g. opus / sonnet")
    i = sub.add_parser("import")
    i.add_argument("--out", required=True)
    args = p.parse_args()
    {"sample": cmd_sample, "handoff": cmd_handoff, "import": cmd_import}[args.cmd](args)


if __name__ == "__main__":
    main()
