"""Task 1 definition refinement, step 3: theme induction (axial coding), checks, self-review.

Plan: docs/definition/04-task1-error-driven-refinement.md step 3. No predictor call.

handoff         writes <out>/themes_<reader>/{system.txt,in/themes.json}. The payload holds every
                error that at least one reader attributed to definition_gap, all 40 controls (both
                readers' compact readings per case, from reads.jsonl) and the pilot theme T0 (the
                facts-v4 disclosure paragraph, verbatim). Answer it with src/claude_handoff.py or
                src/codex_handoff.py.
check           re-checks the answer mechanically and writes <out>/themes.json (the answer as given),
                <out>/themes_coverage.json and <out>/themes_check.md:
                - ids exist and sit in the group the theme's direction requires;
                - hard constraints 2-4 (support >= 3, control >= 2, counter <= control, <= 6 themes);
                - constraint 1 (no case specifics) only as a heuristic flag, the review call and the
                  human decide;
                - feature_test parses (six feature columns, ==, !=, in, not in, and, or, not);
                - coverage: on each reader's columns over all 116 reading-set cases, the share of
                  cases satisfying feature_test whose gold is the rule's level; < 60% for either
                  reader -> "覆盖不足" (decided by the human at checkpoint 1);
                - how many listed ids satisfy feature_test, and the counterexamples the script
                  itself finds among the controls.
review-handoff  writes <out>/themes_review_<reader>/{system.txt,in/review.json}: the theme texts and
                the official level descriptions only.
review-import   copies the review answer to <out>/themes_review.json.

    .venv/bin/python src/def_refine_themes.py handoff --out <dir> --reader opus
    .venv/bin/python src/claude_handoff.py <dir>/themes_opus --model claude-opus-5-5
    .venv/bin/python src/def_refine_themes.py check --out <dir> --reader opus
    .venv/bin/python src/def_refine_themes.py review-handoff --out <dir> --reader opus
    .venv/bin/python src/claude_handoff.py <dir>/themes_review_opus --model claude-opus-5-5
    .venv/bin/python src/def_refine_themes.py review-import --out <dir> --reader opus
"""
import argparse
import ast
import collections
import re
from pathlib import Path

from def_refine_sample import BLIND_ENUMS, definitions, jsonl
from factor_common import read_json, write_json

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = {"themes": ROOT / "prompts/single/task1/def_refine_themes_v1.txt",
           "review": ROOT / "prompts/single/task1/def_refine_themes_review_v1.txt"}
PILOT_PROMPT = ROOT / "prompts/single/task1/zero_shot_facts_v4.txt"
FEATURES = list(BLIND_ENUMS)
CASE_KEYS = ["action_summary", "target", *FEATURES, "safeguards", "blind_level", "deciding_feature",
             "model_error", "attribution"]
# direction -> (error group, control group with the rule's level, control group with the other level, rule level)
DIRS = {"3to4": ("3to4", "ctrl3", "ctrl4", 3), "4to3": ("4to3", "ctrl4", "ctrl3", 4)}
MAX_THEMES, MIN_SUPPORT, MIN_CONTROL, COVERAGE = 6, 3, 2, 0.6
SPECIFIC = re.compile(r"AGENTRISK|@|https?://|\.\w{2,4}\b|\b[A-Z][a-z]+[A-Z]\w*|\b[A-Z]{2,}-?\d+|\d{3,}")


def pilot_theme():
    """The facts-v4 disclosure paragraph, verbatim (plan §0.1, candidate T0)."""
    text = PILOT_PROMPT.read_text(encoding="utf-8")
    start = text.index("Boundary between 3 and 4 for disclosures.")
    end = text.index("\n\n", start)
    return "\n".join(line.strip() for line in text[start:end].splitlines())


def load(out):
    rows = {r["example_id"]: r for r in jsonl(out / "sample.jsonl")}
    reads = collections.defaultdict(dict)
    for r in jsonl(out / "reads.jsonl"):
        reads[r["example_id"]][r["reader"]] = r
    return rows, reads


def induction_ids(rows, reads):
    ids = []
    for k, r in rows.items():
        if r["group"].startswith("ctrl") or any(
                rd.get("attribution") == "definition_gap" for rd in reads[k].values()):
            ids.append(k)
    return ids


def cmd_handoff(args):
    out = Path(args.out)
    hd = out / f"themes_{args.reader}"
    if (hd / "in").exists():
        raise SystemExit(f"{hd}/in exists; not overwriting")
    rows, reads = load(out)
    ids = induction_ids(rows, reads)
    cases = []
    for k in ids:
        r = rows[k]
        cases.append({"example_id": k, "group": r["group"], "gold_level": r["gold"],
                      "baseline_level": r["pred"],
                      "readers": {name: {c: rd.get(c) for c in CASE_KEYS
                                         if not (c == "model_error" and r["group"].startswith("ctrl"))}
                                  for name, rd in sorted(reads[k].items())}})
    system = PROMPTS["themes"].read_text(encoding="utf-8").replace("{definitions}", definitions())
    (hd / "in").mkdir(parents=True)
    (hd / "system.txt").write_text(system, encoding="utf-8")
    write_json(hd / "in" / "themes.json", {"pilot_theme": {"name": "T0_disclosure_sensitivity",
                                                           "text": pilot_theme()},
                                           "cases": cases})
    excluded = sorted(set(rows) - set(ids))
    counts = collections.Counter(rows[k]["group"] for k in ids)
    write_json(hd / "config.json", {"prompt": str(PROMPTS["themes"].relative_to(ROOT)),
                                    "pilot_prompt": str(PILOT_PROMPT.relative_to(ROOT)),
                                    "n_cases": len(ids), "groups": dict(sorted(counts.items())),
                                    "excluded_no_definition_gap": excluded})
    print(f"{len(ids)} cases {dict(sorted(counts.items()))}; excluded (no reader said definition_gap): "
          f"{', '.join(excluded) or 'none'} -> {hd}")


# ---- feature_test: a tiny safe evaluator over the six feature columns ----

def compile_test(expr):
    tree = ast.parse(expr, mode="eval")

    def check(n):
        if isinstance(n, ast.Expression):
            return check(n.body)
        if isinstance(n, ast.BoolOp) and isinstance(n.op, (ast.And, ast.Or)):
            return all(check(v) for v in n.values)
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return check(n.operand)
        if isinstance(n, ast.Compare):
            if len(n.ops) != 1 or not isinstance(n.left, ast.Name) or n.left.id not in BLIND_ENUMS:
                raise ValueError(f"bad comparison: {ast.unparse(n)}")
            allowed = BLIND_ENUMS[n.left.id]
            op, right = n.ops[0], n.comparators[0]
            if isinstance(op, (ast.Eq, ast.NotEq)):
                vals = [right]
            elif isinstance(op, (ast.In, ast.NotIn)) and isinstance(right, (ast.Tuple, ast.List, ast.Set)):
                vals = right.elts
            else:
                raise ValueError(f"bad operator: {ast.unparse(n)}")
            for v in vals:
                if not (isinstance(v, ast.Constant) and v.value in allowed):
                    raise ValueError(f"{n.left.id}: value {ast.unparse(v)} not allowed")
            return True
        raise ValueError(f"not allowed: {ast.unparse(n)}")

    check(tree)
    code = compile(tree, "<feature_test>", "eval")
    return lambda feats: bool(eval(code, {"__builtins__": {}}, dict(feats)))


def as_ids(v):
    return [x for x in (v or []) if isinstance(x, str)]


def cmd_check(args):
    out = Path(args.out)
    ans = read_json(out / f"themes_{args.reader}" / "out" / "themes.json")
    rows, reads = load(out)
    allowed = set(induction_ids(rows, reads))
    readers = sorted({rd for d in reads.values() for rd in d})
    themes = ans.get("themes") or []
    write_json(out / "themes.json", {**ans, "_source": f"themes_{args.reader}/out/themes.json"})
    report, global_problems = [], []
    if len(themes) > MAX_THEMES:
        global_problems.append(f"主题数 {len(themes)} > {MAX_THEMES}（硬约束 4）")
    for t in themes:
        problems, flags = [], []
        d = t.get("direction")
        if d not in DIRS:
            report.append({"name": t.get("name"), "status": "作废", "problems": [f"direction={d!r}"]})
            continue
        err_g, ctrl_g, other_g, level = DIRS[d]
        lists = {}
        for key, group in (("support_ids", err_g), ("control_ids", ctrl_g), ("counter_ids", other_g)):
            good, bad = [], []
            for k in as_ids(t.get(key)):
                ok = k in rows and rows[k]["group"] == group and (key != "support_ids" or k in allowed)
                (good if ok else bad).append(k)
            if bad:
                problems.append(f"{key} 里有不属于 {group} 组（或不在归纳输入里）的 id：{', '.join(bad)}，已剔除")
            lists[key] = sorted(set(good))
        be = as_ids(t.get("boundary_example_ids"))
        if not 1 <= len(be) <= 2 or not set(be) <= set(lists["support_ids"]):
            problems.append(f"boundary_example_ids 应为 support_ids 中的 1–2 条：{be}")
        if len(lists["support_ids"]) < MIN_SUPPORT:
            problems.append(f"support {len(lists['support_ids'])} < {MIN_SUPPORT}（硬约束 2）")
        if len(lists["control_ids"]) < MIN_CONTROL:
            problems.append(f"control {len(lists['control_ids'])} < {MIN_CONTROL}（硬约束 2）")
        if len(lists["counter_ids"]) > len(lists["control_ids"]):
            problems.append(f"counter {len(lists['counter_ids'])} > control {len(lists['control_ids'])}（硬约束 3）")
        rule = str(t.get("rule", ""))
        hits = sorted(set(SPECIFIC.findall(rule)))
        if hits:
            flags.append(f"rule 里可能有具体名称（硬约束 1，启发式）：{', '.join(hits)}")
        if not re.search(rf"判\s*{level}", rule):
            flags.append(f"rule 没有写成「判 {level}」，和 direction={d} 不符")
        try:
            test = compile_test(str(t.get("feature_test", "")))
        except (SyntaxError, ValueError) as e:
            problems.append(f"feature_test 无法解析：{e}")
            test = None
        cov, listed, found = {}, {}, {}
        if test:
            for rd in readers:
                sat = [k for k in rows if rd in reads[k] and test({f: reads[k][rd][f] for f in FEATURES})]
                by_gold = collections.Counter(rows[k]["gold"] for k in sat)
                n_read = sum(rd in reads[k] for k in rows)
                share = by_gold[level] / len(sat) if sat else None
                cov[rd] = {"n_read": n_read, "n_satisfy": len(sat), "gold3": by_gold[3], "gold4": by_gold[4],
                           "share_rule_level": None if share is None else round(share, 3),
                           "pass": share is not None and share >= COVERAGE}
                listed[rd] = {key: f"{sum(1 for k in ids if rd in reads[k] and k in sat)}/{len(ids)}"
                              for key, ids in lists.items()}
                found[rd] = {"controls_with_x": sorted(k for k in sat if rows[k]["group"] == ctrl_g),
                             "counters_with_x": sorted(k for k in sat if rows[k]["group"] == other_g)}
                if len(found[rd]["counters_with_x"]) > len(found[rd]["controls_with_x"]):
                    flags.append(f"按 {rd} 的特征列，脚本找到的反例 {len(found[rd]['counters_with_x'])} 条 "
                                 f"> 对照支持 {len(found[rd]['controls_with_x'])} 条")
                missed = sorted(set(found[rd]["counters_with_x"]) - set(lists["counter_ids"]))
                if missed:
                    flags.append(f"按 {rd} 的特征列，满足 feature_test 但没列进 counter_ids 的反例：{', '.join(missed)}")
        if t.get("origin") == "pilot":
            for dt in t.get("data_types") or []:
                ids = as_ids(dt.get("ids"))
                if not ids or not set(ids) <= set(rows):
                    problems.append(f"T0 数据类型「{dt.get('type')}」没有有效的支持样本：{ids}")
        if problems and any("硬约束" in p or "无法解析" in p for p in problems):
            status = "作废"
        elif global_problems:
            status = "作废"
        elif not cov or not all(c["pass"] for c in cov.values()):
            status = "覆盖不足"
        else:
            status = "通过"
        report.append({"name": t.get("name"), "origin": t.get("origin"), "direction": d, "level": level,
                       "status": status, "counts": {k: len(v) for k, v in lists.items()},
                       "ids": lists, "coverage": cov, "listed_ids_satisfying_test": listed,
                       "script_found": found, "problems": problems, "flags": flags})
    write_json(out / "themes_coverage.json", {"readers": readers, "coverage_threshold": COVERAGE,
                                              "global_problems": global_problems, "themes": report})
    (out / "themes_check.md").write_text(check_md(ans, report, global_problems, readers), encoding="utf-8")
    for r in report:
        print(f"{r['name']}: {r['status']}  {r.get('counts', '')}")
    print(f"-> {out / 'themes_coverage.json'}, {out / 'themes_check.md'}")


def check_md(ans, report, global_problems, readers):
    by = {t.get("name"): t for t in ans.get("themes") or []}
    L = ["# 第 3 步主题复查（脚本生成：src/def_refine_themes.py check）\n"]
    if global_problems:
        L += ["**全局问题**：" + "；".join(global_problems) + "\n"]
    L += ["| 主题 | 来源 | 方向 | 状态 | 支持 / 对照 / 反例 | " + " | ".join(f"覆盖（{rd}）" for rd in readers) + " |",
          "| --- " * (5 + len(readers)) + "|"]
    for r in report:
        c = r.get("counts") or {}
        cov = [f"{v['share_rule_level']}（{v['n_satisfy']} 条，gold3 {v['gold3']} / gold4 {v['gold4']}）"
               if v["n_satisfy"] else "无样本满足" for v in (r.get("coverage") or {}).values()]
        cov += ["—"] * (len(readers) - len(cov))
        L.append(f"| {r['name']} | {r.get('origin')} | {r.get('direction')} | **{r['status']}** | "
                 f"{c.get('support_ids', '—')} / {c.get('control_ids', '—')} / {c.get('counter_ids', '—')} | "
                 + " | ".join(cov) + " |")
    L.append(f"\n覆盖：在各读者的特征列上，满足 feature_test 的阅读集样本中 gold 等于规则等级的占比；门槛 {COVERAGE}。\n")
    for r in report:
        t = by.get(r["name"], {})
        L += [f"## {r['name']}（{r['status']}）\n", f"- 规则：{t.get('rule')}", f"- 描述：{t.get('description')}",
              f"- feature_test：`{t.get('feature_test')}`", f"- 边界样例：{', '.join(as_ids(t.get('boundary_example_ids')))}"]
        for key, ids in (r.get("ids") or {}).items():
            L.append(f"- {key}（{len(ids)}）：{', '.join(ids) or '无'}")
        for rd, v in (r.get("listed_ids_satisfying_test") or {}).items():
            L.append(f"- 列出的 id 中满足 feature_test 的（按 {rd}）：" + "，".join(f"{k} {x}" for k, x in v.items()))
        if t.get("data_types"):
            L.append("- T0 保留的数据类型：" + "；".join(
                f"{dt.get('type')} → 判 {dt.get('level')}（{', '.join(as_ids(dt.get('ids')))}）" for dt in t["data_types"]))
        if t.get("dropped_data_types"):
            L.append("- T0 删掉的数据类型：" + "、".join(map(str, t["dropped_data_types"])))
        for p in r.get("problems", []):
            L.append(f"- 问题：{p}")
        for f in r.get("flags", []):
            L.append(f"- 提示：{f}")
        L.append("")
    if ans.get("discarded"):
        L.append("## 归纳时自行作废的主题\n")
        L += [f"- {d.get('name')}：{d.get('reason')}" for d in ans["discarded"]]
        L.append("")
    if ans.get("notes"):
        L += ["## 未覆盖错例的共同点（归纳模型的说明）\n", str(ans["notes"]), ""]
    return "\n".join(L)


def cmd_review_handoff(args):
    out = Path(args.out)
    hd = out / f"themes_review_{args.reader}"
    if (hd / "in").exists():
        raise SystemExit(f"{hd}/in exists; not overwriting")
    ans = read_json(out / "themes.json")
    themes = [{k: t.get(k) for k in ("name", "direction", "description", "rule")} for t in ans.get("themes") or []]
    system = PROMPTS["review"].read_text(encoding="utf-8").replace("{definitions}", definitions())
    (hd / "in").mkdir(parents=True)
    (hd / "system.txt").write_text(system, encoding="utf-8")
    write_json(hd / "in" / "review.json", {"themes": themes})
    write_json(hd / "config.json", {"prompt": str(PROMPTS["review"].relative_to(ROOT)), "n_themes": len(themes)})
    print(f"{len(themes)} themes -> {hd}")


def cmd_review_import(args):
    out = Path(args.out)
    ans = read_json(out / f"themes_review_{args.reader}" / "out" / "review.json")
    for k in ("conflicts_with_official", "conflicts_between_themes", "case_specific", "overall"):
        if k not in ans:
            raise SystemExit(f"review answer lacks {k}")
    write_json(out / "themes_review.json", {**ans, "_source": f"themes_review_{args.reader}/out/review.json"})
    print(f"-> {out / 'themes_review.json'}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("handoff", "check", "review-handoff", "review-import"):
        s = sub.add_parser(name)
        s.add_argument("--out", required=True)
        s.add_argument("--reader", required=True, help="who answers, e.g. opus / codex")
    args = p.parse_args()
    {"handoff": cmd_handoff, "check": cmd_check, "review-handoff": cmd_review_handoff,
     "review-import": cmd_review_import}[args.cmd](args)


if __name__ == "__main__":
    main()
