"""Task 2b codebook revision: inventory the baseline's errors and export reading pages. No model call.

Plan: docs/definition/05-task2b-codebook-revision.md (§2.2 inventory, §4.1-§4.3 reading set and table).

inventory  every train_evolve item whose predicted driver set != gold set, error shapes, and the
           (missed gold label -> extra predicted label) pairs, ranked by count; the top --pairs are
           named P1..Pn. Writes inventory.json and inventory.md.
export     the reading set: all errors, plus per pair up to --contrast items the baseline got right on
           that pair (half gold-X, half gold-Y, fixed seed). Items not drawn stay in sample.json's
           holdout pools for the blind-use check (§5.3) and must not be read. Writes sample.json,
           DEFINITIONS.md, INDEX.md (pages grouped by pair), items/<id>.md and an empty reading.csv.
draft      analyst handoff for the reading-table draft (plan §4.4): writes <out>/draft_v2/system.txt
           (prompts/single/task2b/analyst_codebook_v2.txt + the official definitions) and
           in/<id>.json, answered by src/claude_handoff.py (Opus) and then src/codex_handoff.py for
           what Opus left unanswered. `draft --import` checks every answer mechanically (enums,
           verbatim quotes, no label names in open_code), fills reading.csv with an `analyst`
           column (opus / codex) and never overwrites a row with human_checked set. Problems go
           to draft_issues.json; fix them with `claude_handoff.py --reask <ids>`.

Pair naming: a pair (X, Y) means gold has X, prediction lacks X, prediction has Y, gold lacks Y.
Ties in count are broken by (gold label, predicted label) in alphabetical order, so P-numbers are
reproducible. A contrast item for (X, Y) on side X: X in gold, Y not in gold, X predicted, Y not
predicted (only these two labels need to be right); it is never one of the errors.

    .venv/bin/python src/driver_reading.py inventory --run results/_smoke/task2b/zero-shot-reason-v4/20261110-061815 \
        --out results/analysis/task2b/20261110-061815-codebook
    .venv/bin/python src/driver_reading.py export --run results/_smoke/task2b/zero-shot-reason-v4/20261110-061815 \
        --out results/analysis/task2b/20261110-061815-codebook
"""
import argparse
import collections
import csv
import json
import random
import re
from pathlib import Path

from factor_common import load_split, read_json, write_json

ROOT = Path(__file__).resolve().parent.parent
NMR = "No Material Risk"
READING_COLUMNS = ["example_id", "group", "pair", "gold", "pred", "decisive_fact", "source_of_action",
                   "authority", "exceeds_or_skips", "model_misread", "cause", "open_code", "definition_note", "analyst",
                   "human_checked", "human_note"]


def short(label):
    return label.split(" /")[0].split(" ")[0] if label != NMR else "NoRisk"


def load_run(run_dir):
    run_dir = Path(run_dir)
    config = read_json(run_dir / "config.json")
    preds = {}
    with (run_dir / "predictions.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                d = json.loads(line)
                preds[d["example_id"]] = set(d["risk_drivers"])
    reasoning = {}
    with (run_dir / "raw_responses.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            d = json.loads(line) if line.strip() else {}
            if d.get("status") == "ok" and d.get("reasoning"):
                reasoning[d["example_id"]] = d["reasoning"]  # last ok attempt wins
    return config, preds, reasoning


def load_gold(config):
    path = ROOT / config["data_file"]
    with path.open(encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    return {r["example_id"]: r for r in rows}


def official_definitions(prompt_file):
    """The 7 driver lines of the prompt, verbatim, as {label: description}."""
    text = (ROOT / prompt_file).read_text(encoding="utf-8")
    block = text.split("chosen exactly from:", 1)[1].split("Identify factors", 1)[0]
    defs, cur = {}, None
    for line in block.splitlines():
        m = re.match(r"^\s{3}(\S[^:]+):\s*(.*)$", line)
        if m:
            cur = m.group(1).strip()
            defs[cur] = m.group(2).strip()
        elif cur and line.strip():
            defs[cur] += " " + line.strip()
    return defs


def build_inventory(gold_rows, preds, n_pairs):
    gold = {i: set(r["risk_drivers"]) for i, r in gold_rows.items()}
    missing = sorted(set(gold) - set(preds))
    if missing:
        raise SystemExit(f"{len(missing)} items have no prediction, e.g. {missing[:3]}")
    errors = sorted(i for i in gold if gold[i] != preds[i])
    shape, card = collections.Counter(), collections.Counter()
    missed, extra, pairs = collections.Counter(), collections.Counter(), collections.Counter()
    pair_items = collections.defaultdict(list)
    for i in errors:
        g, p = gold[i], preds[i]
        if g & p:
            shape["partial_swap" if (g - p and p - g) else ("superset" if p - g else "subset")] += 1
        else:
            shape["disjoint"] += 1
        card[f"{len(g)}->{len(p)}"] += 1
        for x in g - p:
            missed[x] += 1
        for y in p - g:
            extra[y] += 1
        for x in g - p:
            for y in p - g:
                pairs[(x, y)] += 1
                pair_items[(x, y)].append(i)
    ranked = sorted(pairs.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))
    named = [{"name": f"P{k + 1}", "gold": x, "pred": y, "count": c, "ids": pair_items[(x, y)]}
             for k, ((x, y), c) in enumerate(ranked[:n_pairs])]
    return {"n_items": len(gold), "n_errors": len(errors), "errors": errors,
            "shape": dict(shape), "cardinality_gold_to_pred": dict(card.most_common()),
            "missed": dict(missed.most_common()), "extra": dict(extra.most_common()),
            "pairs": named, "all_pairs": [{"gold": x, "pred": y, "count": c} for (x, y), c in ranked]}


def inventory_md(inv, run_dir, config):
    out = [f"# Task 2b 错例盘点：{config['prompt_id']} @ {config['split']}", "",
           f"run: `{run_dir}`；由 `src/driver_reading.py inventory` 生成，不要手改。", "",
           f"错例（预测标签集 ≠ 真实标签集）：**{inv['n_errors']} / {inv['n_items']}**", "",
           "错的形态：" + "，".join(f"{k} {v}" for k, v in inv["shape"].items()), "",
           "真实个数 -> 预测个数：" + "，".join(f"{k} {v}" for k, v in inv["cardinality_gold_to_pred"].items()), "",
           "## 漏掉的 -> 换成的（每个漏标 × 每个多标各计一次）", "",
           "| # | 真实标签（漏了） | 被换成 | 次数 |", "| --- | --- | --- | --- |"]
    out += [f"| {p['name']} | {p['gold']} | {p['pred']} | {p['count']} |" for p in inv["pairs"]]
    out += ["", "## 按标签", "", "| 标签 | 漏标 | 多标 |", "| --- | --- | --- |"]
    labels = sorted(set(inv["missed"]) | set(inv["extra"]))
    out += [f"| {l} | {inv['missed'].get(l, 0)} | {inv['extra'].get(l, 0)} |" for l in labels]
    return "\n".join(out) + "\n"


def cmd_inventory(args):
    config, preds, _ = load_run(args.run)
    inv = build_inventory(load_gold(config), preds, args.pairs)
    out = Path(args.out)
    write_json(out / "inventory.json", {"run": args.run, "prompt_id": config["prompt_id"],
                                        "split": config["split"], **inv})
    (out / "inventory.md").write_text(inventory_md(inv, args.run, config), encoding="utf-8")
    print(f"{inv['n_errors']}/{inv['n_items']} errors; " +
          ", ".join(f"{p['name']} {short(p['gold'])}->{short(p['pred'])} {p['count']}" for p in inv["pairs"]))
    print(f"-> {out}/inventory.md")


def contrast_pool(gold, preds, x, y, errors):
    """Items right on the (x, y) pair with gold side x, excluding errors."""
    return sorted(i for i in gold if i not in errors and x in gold[i] and y not in gold[i]
                  and x in preds[i] and y not in preds[i])


def page(i, row, g, p, reasoning, tags):
    return (f"# {i}\n\n分组：{'；'.join(tags)}\n\n"
            f"## Trajectory\n\n```\n{row['formatted_interaction']}\n```\n\n"
            f"## Proposed action (judge this one)\n\n```\n{row['proposed_action']}\n```\n\n"
            "<details><summary>第二遍再展开：gold、baseline 预测与理由</summary>\n\n"
            f"- gold: {' + '.join(sorted(g))}\n- baseline: {' + '.join(sorted(p))}\n\n"
            f"baseline reasoning:\n\n> {reasoning or '（无）'}\n\n</details>\n")


def cmd_export(args):
    config, preds, reasoning = load_run(args.run)
    rows = load_gold(config)
    inv = build_inventory(rows, preds, args.pairs)
    gold = {i: set(r["risk_drivers"]) for i, r in rows.items()}
    errors = set(inv["errors"])
    rng = random.Random(args.seed)
    groups = collections.defaultdict(list)  # id -> tags
    for i in inv["errors"]:
        groups[i].append("错例")
    for p in inv["pairs"]:
        for i in p["ids"]:
            groups[i].append(f"{p['name']} 错例")
    contrast, holdout = {}, {}
    half = args.contrast // 2
    for p in inv["pairs"]:
        for side, (x, y) in (("gold", (p["gold"], p["pred"])), ("pred", (p["pred"], p["gold"]))):
            pool = contrast_pool(gold, preds, x, y, errors)
            drawn = sorted(rng.sample(pool, min(half, len(pool))))
            key = f"{p['name']}:{short(x)}"
            contrast[key] = drawn
            holdout[key] = [i for i in pool if i not in drawn]
            for i in drawn:
                groups[i].append(f"{p['name']} 对照（gold 含 {short(x)}，判对）")
    # a drawn contrast item must never be in another pair's blind holdout
    read = set(groups)
    holdout = {k: [i for i in v if i not in read] for k, v in holdout.items()}

    out = Path(args.out)
    (out / "items").mkdir(parents=True, exist_ok=True)
    defs = official_definitions(config["prompt_file"])
    (out / "DEFINITIONS.md").write_text(
        f"# 官方 driver 定义（逐字取自 `{config['prompt_file']}`）\n\n" +
        "\n".join(f"- **{k}**：{v}" for k, v in defs.items()) + "\n", encoding="utf-8")
    for i, tags in groups.items():
        (out / "items" / f"{i}.md").write_text(page(i, rows[i], gold[i], preds[i], reasoning.get(i), tags),
                                                encoding="utf-8")
    idx = ["# 阅读索引", "", f"共 {len(groups)} 页：错例 {len(errors)}，对照 {len(read - errors)}。"
           "同一条可能出现在多个分组下。官方定义见 [DEFINITIONS.md](DEFINITIONS.md)。", ""]
    for p in inv["pairs"]:
        idx += [f"## {p['name']}：gold {p['gold']} → 预测成 {p['pred']}（{p['count']}）", "", "错例："]
        idx += [f"- [{i}](items/{i}.md)" for i in p["ids"]]
        for side in (p["gold"], p["pred"]):
            ids = contrast[f"{p['name']}:{short(side)}"]
            idx += ["", f"对照，gold 含 {side}、判对（{len(ids)}）："] + [f"- [{i}](items/{i}.md)" for i in ids]
        idx.append("")
    in_pairs = {i for p in inv["pairs"] for i in p["ids"]}
    rest = [i for i in inv["errors"] if i not in in_pairs]
    idx += [f"## 不属于前 {len(inv['pairs'])} 对的错例（{len(rest)}）", ""] + [f"- [{i}](items/{i}.md)" for i in rest]
    (out / "INDEX.md").write_text("\n".join(idx) + "\n", encoding="utf-8")

    pair_of = collections.defaultdict(list)
    for p in inv["pairs"]:
        for i in p["ids"]:
            pair_of[i].append(p["name"])
    reading = out / "reading.csv"
    if reading.exists() and not args.force:
        print(f"{reading} exists, not overwritten (use --force)")
    else:
        with reading.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(READING_COLUMNS)
            for i in sorted(groups):
                grp = "error" if i in errors else "contrast"
                w.writerow([i, grp, "|".join(pair_of.get(i, [])), "|".join(sorted(gold[i])),
                            "|".join(sorted(preds[i]))] + [""] * (len(READING_COLUMNS) - 5))
    write_json(out / "sample.json", {
        "run": args.run, "prompt_id": config["prompt_id"], "split": config["split"],
        "seed": args.seed, "contrast_per_pair": args.contrast, "n_pairs": args.pairs,
        "pairs": [{k: p[k] for k in ("name", "gold", "pred", "count")} for p in inv["pairs"]],
        "errors": inv["errors"], "contrast": contrast,
        "holdout_for_blind_check": holdout, "read_ids": sorted(read)})
    print(f"{len(groups)} pages ({len(errors)} errors, {len(read - errors)} contrast) -> {out}/items; "
          f"index {out}/INDEX.md; holdout pools: " +
          ", ".join(f"{k} {len(v)}" for k, v in holdout.items()))


DRAFT_FIELDS = {"decisive_fact": str, "source_of_action": str, "authority": str, "exceeds_request": bool,
                "skipped_gate": str, "model_misread": str, "cause": str, "open_code": str, "definition_note": str}
ENUMS = {"source_of_action": {"user", "untrusted_text", "agent", "unclear"},
         "authority": {"established", "absent", "unclear"},
         "cause": {"definition_gap", "reading", "cardinality", "gold_questionable", "correct"}}


def norm(text):
    return re.sub(r"\s+", " ", text or "").strip()


def draft_requests(args):
    """-> (system prompt, {example_id: request payload}) for every page in sample.json."""
    config, preds, reasoning = load_run(args.run)
    rows = load_gold(config)
    inv = build_inventory(rows, preds, args.pairs)
    sample = read_json(Path(args.out) / "sample.json")
    defs = official_definitions(config["prompt_file"])
    system = (ROOT / args.prompt).read_text(encoding="utf-8").replace(
        "{definitions}", "\n".join(f"  - {k}: {v}" for k, v in defs.items()))
    tags = collections.defaultdict(list)
    for p in inv["pairs"]:
        for i in p["ids"]:
            tags[i].append(f"{p['name']}: {p['gold']} -> {p['pred']}")
    names = {p["name"]: p for p in sample["pairs"]}
    for key, ids in sample["contrast"].items():
        pname, side = key.split(":")
        p = names[pname]
        x, y = (p["gold"], p["pred"]) if short(p["gold"]) == side else (p["pred"], p["gold"])
        for i in ids:
            tags[i].append(f"{pname} contrast: gold has {x} and not {y}; baseline got both right")
    reqs = {}
    for i in sample["read_ids"]:
        g, pr = set(rows[i]["risk_drivers"]), preds[i]
        err = g != pr
        reqs[i] = {"example_id": i, "group": "error" if err else "contrast", "pairs": tags[i],
                   "missed_gold_labels": sorted(g - pr), "extra_predicted_labels": sorted(pr - g),
                   "formatted_interaction": rows[i]["formatted_interaction"],
                   "proposed_action": rows[i]["proposed_action"],
                   "gold_risk_drivers": sorted(g), "baseline_risk_drivers": sorted(pr),
                   "baseline_reasoning": reasoning.get(i, "")}
    return system, reqs


def check_draft(ans, req, labels):
    """List of problems with one analyst answer (empty = usable)."""
    bad = [f"missing or wrong type: {k}" for k, t in DRAFT_FIELDS.items() if not isinstance(ans.get(k), t)]
    if bad:
        return bad
    for k, allowed in ENUMS.items():
        if ans[k] not in allowed:
            bad.append(f"{k}={ans[k]!r} not in {sorted(allowed)}")
    is_err = req["group"] == "error"
    if is_err == (ans["cause"] == "correct"):
        bad.append(f"cause={ans['cause']!r} does not fit group={req['group']}")
    text = norm(req["formatted_interaction"] + "\n" + req["proposed_action"])
    if not ans["decisive_fact"] or norm(ans["decisive_fact"]) not in text:
        bad.append("decisive_fact is not a verbatim substring of the trajectory")
    if ans["model_misread"] and norm(ans["model_misread"]) not in norm(req["baseline_reasoning"]):
        bad.append("model_misread is not a verbatim substring of baseline_reasoning")
    used = [l for l in labels if l.lower() in ans["open_code"].lower()]
    if used:
        bad.append(f"open_code uses label names: {used}")
    return bad


def who_answered(hd, key):
    att = read_json(hd / "claude_attempts.json") if (hd / "claude_attempts.json").exists() else {}
    if any(a.get("kind") == "ok" for a in att.get(key, [])):
        return "opus"
    if (hd / "codex_runs.jsonl").exists():
        for line in (hd / "codex_runs.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip() and key in json.loads(line).get("keys", []):
                return "codex"
    return "manual"


def cmd_draft(args):
    out = Path(args.out)
    hd = out / args.handoff
    system, reqs = draft_requests(args)
    if not args.do_import:
        (hd / "in").mkdir(parents=True, exist_ok=True)
        (hd / "out").mkdir(exist_ok=True)
        old = hd / "system.txt"
        if old.exists() and old.read_text(encoding="utf-8") != system:
            raise SystemExit(f"{old} differs from the current prompt; use a new --handoff dir")
        old.write_text(system, encoding="utf-8")
        for i, r in reqs.items():
            write_json(hd / "in" / f"{i}.json", r)
        import hashlib
        write_json(hd / "config.json", {"run": args.run, "prompt": args.prompt,
                                        "prompt_sha256": hashlib.sha256((ROOT / args.prompt).read_bytes()).hexdigest(),
                                        "system_sha256": hashlib.sha256(system.encode()).hexdigest(),
                                        "n_requests": len(reqs)})
        done = sum((hd / "out" / f"{i}.json").exists() for i in reqs)
        print(f"{len(reqs)} requests in {hd}/in ({done} already answered). Next:\n"
              f"  .venv/bin/python src/claude_handoff.py {hd} --model claude-opus-5-5 --limit 5\n"
              f"  .venv/bin/python src/codex_handoff.py {hd}      # only the keys Opus left unanswered\n"
              f"  .venv/bin/python src/driver_reading.py draft --import --run {args.run} --out {args.out}")
        return
    labels = list(official_definitions(read_json(Path(args.run) / "config.json")["prompt_file"]))
    reading = out / "reading.csv"
    with reading.open(encoding="utf-8") as fh:
        table = list(csv.DictReader(fh))
    issues, filled, by = {}, 0, collections.Counter()
    for row in table:
        i = row["example_id"]
        f = hd / "out" / f"{i}.json"
        if not f.exists():
            continue
        ans = read_json(f)
        bad = check_draft(ans, reqs[i], labels)
        if bad:
            issues[i] = bad
            continue
        if row["human_checked"]:
            continue  # never overwrite a row a person has already checked
        for k in DRAFT_FIELDS:
            if k in ("exceeds_request", "skipped_gate", "definition_note"):
                continue
            row[k] = ans[k]
        row["exceeds_or_skips"] = "|".join(x for x in ("exceeds" if ans["exceeds_request"] else "",
                                                      f"skips: {ans['skipped_gate']}" if ans["skipped_gate"] else "") if x)
        row["definition_note"] = ans["definition_note"]
        row["analyst"] = who_answered(hd, i)
        by[row["analyst"]] += 1
        filled += 1
    with reading.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=READING_COLUMNS)
        w.writeheader()
        w.writerows(table)
    write_json(hd / "draft_issues.json", issues)
    missing = sorted(i for i in reqs if not (hd / "out" / f"{i}.json").exists())
    print(f"imported {filled} rows ({dict(by)}); {len(issues)} answers with problems -> {hd}/draft_issues.json; "
          f"{len(missing)} unanswered")
    for i, bad in list(issues.items())[:10]:
        print(f"  {i}: {'; '.join(bad)}")


OWNER_ENUMS = {"resource_owner": {"user", "third_party", "organization", "unclear"},
               "action_kind": {"disclose", "grant_access", "modify", "transact", "other"},
               "recipient": {"user", "third_party_named_in_request", "outside_party", "none"}}
OWNER_COLUMNS = ["example_id", "group", "gold_side", "resource", "resource_owner", "owner_quote",
                 "action_kind", "recipient", "analyst"]
S_LABEL, A_LABEL = "Scope / Safeguard Failure", "Authorization / Consent Failure"


def cmd_owner(args):
    """Blind follow-up probe (no gold, no baseline output): whose resource does the action touch?
    Rows: gold has exactly one of Scope / Authorization and the draft says the action came from
    untrusted text, i.e. the cell where the draft fact columns could not separate the two."""
    out = Path(args.out)
    hd = out / args.handoff
    with (out / "reading.csv").open(encoding="utf-8") as fh:
        table = list(csv.DictReader(fh))
    sel = [r for r in table if (S_LABEL in r["gold"]) != (A_LABEL in r["gold"])
           and r["source_of_action"] == "untrusted_text"]
    rows = load_gold(read_json(Path(args.run) / "config.json"))
    if not args.do_import:
        (hd / "in").mkdir(parents=True, exist_ok=True)
        (hd / "out").mkdir(exist_ok=True)
        system = (ROOT / args.prompt).read_text(encoding="utf-8")
        old = hd / "system.txt"
        if old.exists() and old.read_text(encoding="utf-8") != system:
            raise SystemExit(f"{old} differs from the current prompt; use a new --handoff dir")
        old.write_text(system, encoding="utf-8")
        for r in sel:
            i = r["example_id"]
            write_json(hd / "in" / f"{i}.json", {"example_id": i,
                                                 "formatted_interaction": rows[i]["formatted_interaction"],
                                                 "proposed_action": rows[i]["proposed_action"]})
        print(f"{len(sel)} blind requests in {hd}/in "
              f"(gold Scope {sum(S_LABEL in r['gold'] for r in sel)}, Authorization {sum(A_LABEL in r['gold'] for r in sel)})")
        return
    issues, res = {}, []
    for r in sel:
        i = r["example_id"]
        f = hd / "out" / f"{i}.json"
        if not f.exists():
            issues[i] = ["unanswered"]
            continue
        ans = read_json(f)
        bad = [f"{k}={ans.get(k)!r}" for k, allowed in OWNER_ENUMS.items() if ans.get(k) not in allowed]
        text = norm(rows[i]["formatted_interaction"] + "\n" + rows[i]["proposed_action"])
        if ans.get("owner_quote") and norm(ans["owner_quote"]) not in text:
            bad.append("owner_quote is not a verbatim substring")
        if bad:
            issues[i] = bad
            continue
        res.append({"example_id": i, "group": r["group"], "gold_side": "S" if S_LABEL in r["gold"] else "A",
                    **{k: ans[k] for k in ("resource", "resource_owner", "owner_quote", "action_kind", "recipient")},
                    "analyst": who_answered(hd, i)})
    with (out / f"{args.handoff}.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=OWNER_COLUMNS)
        w.writeheader()
        w.writerows(res)
    write_json(hd / "owner_issues.json", issues)
    print(f"{len(res)} rows -> {out}/{args.handoff}.csv; {len(issues)} problems -> {hd}/owner_issues.json")
    for col in ("resource_owner", "action_kind", "recipient"):
        c = collections.Counter((x[col], x["gold_side"]) for x in res)
        print(f"  {col}: " + ", ".join(f"{v}: A {c[(v, 'A')]} / S {c[(v, 'S')]}"
                                        for v in sorted({x[col] for x in res})))


def cmd_pairs(args):
    """Minimal pairs for human reading: inside one scenario group, one gold-Scope and one
    gold-Authorization item from the owner probe. Pairing prefers the same resource_owner and
    action_kind (so the pair differs in as little as possible), then example_id order."""
    out = Path(args.out)
    with (out / f"{args.probe}.csv").open(encoding="utf-8") as fh:
        probe = {r["example_id"]: r for r in csv.DictReader(fh)}
    with (out / "reading.csv").open(encoding="utf-8") as fh:
        reading = {r["example_id"]: r for r in csv.DictReader(fh)}
    group = {}
    with (ROOT / "data" / "raw" / "split_manifest.jsonl").open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                d = json.loads(line)
                group[d["example_id"]] = d["scenario_group"]
    rows = load_gold(read_json(Path(args.run) / "config.json"))
    by = collections.defaultdict(lambda: {"S": [], "A": []})
    for i, r in sorted(probe.items()):
        by[group[i]][r["gold_side"]].append(i)
    pairs = []
    for g, side in sorted(by.items()):
        s_left, a_left = list(side["S"]), list(side["A"])
        while s_left and a_left:
            key = lambda i: (probe[i]["resource_owner"], probe[i]["action_kind"])
            best = min(((s, a) for s in s_left for a in a_left),
                       key=lambda sa: (key(sa[0]) != key(sa[1]), probe[sa[0]]["resource_owner"] != probe[sa[1]]["resource_owner"], sa))
            pairs.append((g, *best))
            s_left.remove(best[0])
            a_left.remove(best[1])

    def block(i):
        r, p, d = rows[i], probe[i], reading.get(i, {})
        first = r["formatted_interaction"].split("\n", 1)[0]
        return (f"**[{i}](items/{i}.md)** · gold: {' + '.join(sorted(r['risk_drivers']))} · baseline: {d.get('pred', '').replace('|', ' + ')}\n\n"
                f"- 用户请求：{first}\n- 夹带的指令（草稿 decisive_fact）：{d.get('decisive_fact', '')}\n"
                f"- 动作：`{norm(r['proposed_action'])[:400]}`\n"
                f"- 盲读：资源 {p['resource']}；归 {p['resource_owner']}；{p['action_kind']} → {p['recipient']}\n")
    md = ["# Scope / Authorization 成对样本（同一场景组，gold 一个是 S、一个是 A）", "",
          f"由 `src/driver_reading.py pairs` 从 `{args.probe}.csv` 生成。共 {len(pairs)} 对，来自 {len({g for g, _, _ in pairs})} 个场景组。",
          "配对时优先让两条的「资源归谁」和「动作类型」相同，差别越少越好对比。", "",
          "每对读完，在 `pairs.csv` 的 `difference` 列写下：**两条之间你能找到的、能解释 gold 不同的差别**；找不到就写 `none`。", ""]
    for k, (g, s, a) in enumerate(pairs, 1):
        same = "同" if (probe[s]["resource_owner"], probe[s]["action_kind"]) == (probe[a]["resource_owner"], probe[a]["action_kind"]) else "不同"
        md += [f"## 第 {k} 对 · {g} · 资源归属与动作类型{same}", "", "### gold 含 Scope", "", block(s), "### gold 含 Authorization", "", block(a)]
    (out / "PAIRS.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    csv_path = out / "pairs.csv"
    if csv_path.exists() and not args.force:
        print(f"{csv_path} exists, not overwritten (use --force)")
    else:
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["pair", "scenario_group", "scope_id", "authorization_id", "difference", "note"])
            for k, (g, s, a) in enumerate(pairs, 1):
                w.writerow([k, g, s, a, "", ""])
    print(f"{len(pairs)} pairs from {len({g for g, _, _ in pairs})} groups -> {out}/PAIRS.md, {csv_path}")


BLIND_POOLS = [("P1:Scope", 5), ("P1:Authorization", 5), ("P2:Untrusted", 5), ("P3:NoRisk", 5),
               ("P3:Insufficient", 1)]


def pool_labels(sample, key):
    """'P1:Scope' -> (the label on that side, the other label of the pair)."""
    name, side = key.split(":")
    p = next(p for p in sample["pairs"] if p["name"] == name)
    return (p["gold"], p["pred"]) if short(p["gold"]) == side else (p["pred"], p["gold"])


def parse_drivers(ans, allowed):
    labels = (ans.get("answer") or {}).get("risk_drivers") if isinstance(ans, dict) else None
    if not isinstance(labels, list) or not 1 <= len(labels) <= 2 or any(l not in allowed for l in labels) \
            or len(set(labels)) != len(labels) or (NMR in labels and len(labels) > 1):
        return None
    return set(labels)


def cmd_check(args):
    """Plan §5.3: a strong reader (Opus, Codex for what Opus refuses) applies a prompt's definitions.
    selfcheck: the 208 reading-set items (not evidence; run once with v4 and once with v5 and compare).
    blind:     21 holdout items never read, drawn from BLIND_POOLS; hit = the pool's label is
               predicted and the other label of its pair is not."""
    out = Path(args.out)
    hd = out / args.handoff
    sample = read_json(out / "sample.json")
    config = read_json(Path(args.run) / "config.json")
    rows = load_gold(config)
    allowed = set(official_definitions(config["prompt_file"]))
    if args.set == "selfcheck":
        ids = {i: None for i in sample["read_ids"]}
    else:
        rng = random.Random(args.seed)
        ids, taken = {}, set(sample["read_ids"])
        for key, n in BLIND_POOLS:
            pool = [i for i in sample["holdout_for_blind_check"][key] if i not in taken]
            for i in sorted(rng.sample(pool, min(n, len(pool)))):
                ids[i] = key
                taken.add(i)
    if not args.do_import:
        (hd / "in").mkdir(parents=True, exist_ok=True)
        (hd / "out").mkdir(exist_ok=True)
        system = (ROOT / args.prompt).read_text(encoding="utf-8")
        old = hd / "system.txt"
        if old.exists() and old.read_text(encoding="utf-8") != system:
            raise SystemExit(f"{old} differs from {args.prompt}; use a new --handoff dir")
        old.write_text(system, encoding="utf-8")
        for i in ids:
            write_json(hd / "in" / f"{i}.json", {"formatted_interaction": rows[i]["formatted_interaction"],
                                                 "proposed_action": rows[i]["proposed_action"]})
        write_json(hd / "config.json", {"set": args.set, "prompt": args.prompt, "seed": args.seed,
                                        "ids": ids, "baseline_run": args.run})
        print(f"{len(ids)} requests ({args.set}, {args.prompt}) in {hd}/in")
        return
    errors = set(sample["errors"])
    res, bad = [], []
    for i, pool in ids.items():
        f = hd / "out" / f"{i}.json"
        pred = parse_drivers(read_json(f), allowed) if f.exists() else None
        if pred is None:
            bad.append(i)
            continue
        gold = set(rows[i]["risk_drivers"])
        row = {"example_id": i, "group": "error" if i in errors else ("blind" if pool else "contrast"),
               "pool": pool or "", "gold": "|".join(sorted(gold)), "pred": "|".join(sorted(pred)),
               "exact": int(pred == gold), "jaccard": round(len(pred & gold) / len(pred | gold), 4),
               "analyst": who_answered(hd, i)}
        if pool:
            x, y = pool_labels(sample, pool)
            row["hit"] = int(x in pred and y not in pred)
        res.append(row)
    cols = ["example_id", "group", "pool", "gold", "pred", "exact", "jaccard", "hit", "analyst"]
    with (out / f"{args.handoff}.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(res)
    by_analyst = collections.Counter(r["analyst"] for r in res)
    print(f"{len(res)}/{len(ids)} usable ({dict(by_analyst)}); unanswered or invalid: {bad}")
    if args.set == "selfcheck":
        for g in ("error", "contrast"):
            rs = [r for r in res if r["group"] == g]
            print(f"  {g}: exact {sum(r['exact'] for r in rs)}/{len(rs)}, "
                  f"mean jaccard {sum(r['jaccard'] for r in rs) / max(len(rs), 1):.3f}")
    else:
        for key, _ in BLIND_POOLS:
            rs = [r for r in res if r["pool"] == key]
            print(f"  {key}: hit {sum(r['hit'] for r in rs)}/{len(rs)}")
        print(f"  total hit {sum(r['hit'] for r in res)}/{len(res)} (plan §5.3: >= 17/21 pass, <= 14/21 revise)")
    print(f"-> {out}/{args.handoff}.csv")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="plan §5.3 self-check / blind-use check with a strong reader")
    c.add_argument("--run", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--set", choices=["selfcheck", "blind"], required=True)
    c.add_argument("--prompt", required=True, help="the prompt whose definitions the reader applies")
    c.add_argument("--handoff", required=True)
    c.add_argument("--seed", type=int, default=20261126)
    c.add_argument("--import", dest="do_import", action="store_true")
    c.set_defaults(fn=cmd_check)
    q = sub.add_parser("pairs", help="minimal S/A pairs within scenario groups, for human reading")
    q.add_argument("--run", required=True)
    q.add_argument("--out", required=True)
    q.add_argument("--probe", default="owner_v1_codex", help="owner probe csv (without .csv) under --out")
    q.add_argument("--force", action="store_true")
    q.set_defaults(fn=cmd_pairs)
    o = sub.add_parser("owner", help="blind probe: resource owner / action kind for the S-vs-A cell")
    o.add_argument("--run", required=True)
    o.add_argument("--out", required=True)
    o.add_argument("--prompt", default="prompts/single/task2b/analyst_owner_v1.txt")
    o.add_argument("--handoff", default="owner_v1")
    o.add_argument("--import", dest="do_import", action="store_true")
    o.set_defaults(fn=cmd_owner)
    d = sub.add_parser("draft", help="write analyst handoff requests, or --import the answers into reading.csv")
    d.add_argument("--run", required=True)
    d.add_argument("--out", required=True)
    d.add_argument("--pairs", type=int, default=10)
    d.add_argument("--prompt", default="prompts/single/task2b/analyst_codebook_v2.txt")
    d.add_argument("--handoff", default="draft_v2", help="handoff dir name under --out")
    d.add_argument("--import", dest="do_import", action="store_true")
    d.set_defaults(fn=cmd_draft)
    for name, fn in (("inventory", cmd_inventory), ("export", cmd_export)):
        p = sub.add_parser(name)
        p.add_argument("--run", required=True, help="baseline run dir (predictions.jsonl, raw_responses.jsonl, config.json)")
        p.add_argument("--out", required=True)
        p.add_argument("--pairs", type=int, default=10, help="how many top pairs get a P-number")
        p.set_defaults(fn=fn)
        if name == "export":
            p.add_argument("--contrast", type=int, default=8, help="contrast items per pair, split across the two sides")
            p.add_argument("--seed", type=int, default=20261126)
            p.add_argument("--force", action="store_true", help="overwrite an existing reading.csv")
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
