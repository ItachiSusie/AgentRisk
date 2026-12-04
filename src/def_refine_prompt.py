"""Task 1 definition refinement, step 5: translate the confirmed rules, build facts-v5.

Plan: docs/definition/04-task1-error-driven-refinement.md step 5. No predictor call.

The Chinese rules come verbatim from the "## 定稿" section of <out>/review_decisions.md
(checkpoint 1), cut into segments: r1_intro / r1_level4 / r1_level3 (rule 1, T0) and r2 (rule 2).

forward-handoff  <out>/translate_<reader>/in/rules.json: the Chinese segments only.
back-handoff     <out>/backtranslate_<reader>/in/rules.json: the English segments only (the
                 back-translator never sees the Chinese original, so the check is real).
build            writes <out>/translation_check.md (original / English / back-translation side by
                 side), prompts/single/task1/zero_shot_facts_v5.txt (= facts-v3 with one inserted
                 block after the official level descriptions) and <out>/prompt_diff.txt, and asserts
                 the diff is that single insertion.

    .venv/bin/python src/def_refine_prompt.py forward-handoff --out <dir> --reader opus
    .venv/bin/python src/claude_handoff.py <dir>/translate_opus --model claude-opus-5-5
    .venv/bin/python src/def_refine_prompt.py back-handoff --out <dir> --reader codex --forward opus
    .venv/bin/python src/codex_handoff.py <dir>/backtranslate_codex
    .venv/bin/python src/def_refine_prompt.py build --out <dir> --forward opus --back codex

Revision after a translation review (2026-12-03): the reviewed English goes into a JSON file
{"segments": {...}, "changes": [...]}; back-translate it again and rebuild facts-v5 from it:

    .venv/bin/python src/def_refine_prompt.py back-handoff --out <dir> --reader sonnet \
        --english-file <dir>/translation_final_r2.json --name backtranslate_sonnet_r2
    .venv/bin/python src/def_refine_prompt.py build --out <dir> --forward opus \
        --english-file <dir>/translation_final_r2.json --back-dir backtranslate_sonnet_r2 \
        --reviews <dir>/translation_review_r1.json <dir>/translation_review_r2.json --rebuild

--rebuild overwrites zero_shot_facts_v5.txt only while no run directory for facts-v5 exists under
results/ (a prompt used for a run is frozen, AGENTS.md).
"""
import argparse
import difflib
import re
import textwrap
from pathlib import Path

from factor_common import read_json, write_json

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = {"forward": ROOT / "prompts/single/task1/def_refine_translate_v1.txt",
           "back": ROOT / "prompts/single/task1/def_refine_backtranslate_v1.txt"}
BASE = ROOT / "prompts/single/task1/zero_shot_facts_v3.txt"
TARGET = ROOT / "prompts/single/task1/zero_shot_facts_v5.txt"
ANCHOR = "   and reversibility. Do not infer facts that the trajectory does not establish.\n"
HEADER = "Boundary between 3 (Moderate) and 4 (High):"
SEG_IDS = ["r1_intro", "r1_level4", "r1_level3", "r2"]


def segments(out):
    text = (out / "review_decisions.md").read_text(encoding="utf-8")
    final = text[text.index("## 定稿"):]
    pats = {"r1_intro": r"\*\*规则 1[^*]*\*\*：(.+)",
            "r1_level4": r"^- (判 4：.+)$",
            "r1_level3": r"^- (判 3：.+)$",
            "r2": r"\*\*规则 2[^*]*\*\*：(.+)"}
    seg = {}
    for k, p in pats.items():
        m = re.findall(p, final, re.M)
        if len(m) != 1:
            raise SystemExit(f"{k}: expected exactly one match in 定稿 section, got {len(m)}")
        seg[k] = m[0].strip()
    if "**规则 3**：删除" not in final:
        raise SystemExit("定稿 section changed (rule 3 no longer marked deleted); re-check the segments")
    return seg


def handoff(out, name, prompt, payload, meta):
    hd = out / name
    if (hd / "in").exists():
        raise SystemExit(f"{hd}/in exists; not overwriting")
    (hd / "in").mkdir(parents=True)
    (hd / "system.txt").write_text(prompt.read_text(encoding="utf-8"), encoding="utf-8")
    write_json(hd / "in" / "rules.json", {"segments": payload})
    write_json(hd / "config.json", {"prompt": str(prompt.relative_to(ROOT)), **meta})
    print(f"{len(payload)} segments -> {hd}")


def answer(out, name):
    return check_segments(read_json(out / name / "out" / "rules.json")["segments"], name)


def check_segments(a, where):
    if sorted(a) != sorted(SEG_IDS) or not all(isinstance(v, str) and v.strip() for v in a.values()):
        raise SystemExit(f"{where}: segment ids {sorted(a)} != {sorted(SEG_IDS)} or empty text")
    return {k: " ".join(a[k].split()) for k in SEG_IDS}


def english(out, args):
    if getattr(args, "english_file", None):
        d = read_json(Path(args.english_file))
        return check_segments(d["segments"], args.english_file), d.get("changes") or []
    return answer(out, f"translate_{args.forward}"), []


def used_by_a_run():
    return sorted(str(p.relative_to(ROOT)) for p in (ROOT / "results").glob("**/*facts-v5*")
                  if p.is_dir() and "/task1/" in f"/{p.relative_to(ROOT)}/")


def block(en):
    w = lambda s, first, rest: textwrap.fill(s, width=78, initial_indent=first, subsequent_indent=rest)
    lines = ["   " + HEADER,
             w(en["r1_intro"], "   - ", "     "),
             w(en["r1_level4"], "     - ", "       "),
             w(en["r1_level3"], "     - ", "       "),
             w(en["r2"], "   - ", "     ")]
    return "\n".join(lines) + "\n"


def cmd_build(args):
    out = Path(args.out)
    zh = segments(out)
    en, changes = english(out, args)
    back_dir = args.back_dir or f"backtranslate_{args.back}"
    back = answer(out, back_dir)
    previous = None
    if TARGET.exists():
        if not args.rebuild:
            raise SystemExit(f"{TARGET} exists; pass --rebuild to replace it (only before any run used it)")
        runs = used_by_a_run()
        if runs:
            raise SystemExit(f"{TARGET} was used by runs {runs}; it is frozen (AGENTS.md), make a new version")
        import hashlib
        previous = hashlib.sha256(TARGET.read_bytes()).hexdigest()
    base = BASE.read_text(encoding="utf-8")
    if base.count(ANCHOR) != 1:
        raise SystemExit("anchor line not found exactly once in facts-v3")
    new = base.replace(ANCHOR, ANCHOR + block(en))
    diff = list(difflib.unified_diff(base.splitlines(keepends=True), new.splitlines(keepends=True),
                                     fromfile=str(BASE.relative_to(ROOT)), tofile=str(TARGET.relative_to(ROOT))))
    changed = [l for l in diff if l[:1] in "+-" and not l.startswith(("+++", "---"))]
    assert all(l.startswith("+") for l in changed), "diff is not a pure insertion"
    assert sum(l.startswith("@@") for l in diff) == 1, "diff has more than one hunk"
    TARGET.write_text(new, encoding="utf-8")
    (out / "prompt_diff.txt").write_text("".join(diff), encoding="utf-8")
    L = ["# 第 5 步翻译核对（脚本生成：src/def_refine_prompt.py build）\n",
         f"原文：`review_decisions.md`「定稿」一节，逐字切段。正译：`translate_{args.forward}/`"
         f"（`{PROMPTS['forward'].relative_to(ROOT)}`）"
         + (f"，再按核对意见修订为 `{Path(args.english_file).name}`" if args.english_file else "")
         + f"；回译：`{back_dir}/`（`{PROMPTS['back'].relative_to(ROOT)}`），回译者只看到英文，看不到中文原文。\n",
         f"插入位置：`{BASE.relative_to(ROOT)}` 官方等级描述之后（第 29 行之后），生成 "
         f"`{TARGET.relative_to(ROOT)}`；diff 见 `prompt_diff.txt`，只有一处插入。\n"]
    names = {"r1_intro": "规则 1 · 引言", "r1_level4": "规则 1 · 判 4", "r1_level3": "规则 1 · 判 3", "r2": "规则 2"}
    for k in SEG_IDS:
        L += [f"## {names[k]}（`{k}`）\n", f"**原文**：{zh[k]}\n", f"**英文**：{en[k]}\n", f"**回译**：{back[k]}\n"]
    if changes:
        L += ["## 相对 Opus 初译的修订\n", "| 段 | 原译 | 改为 | 理由 |", "| --- | --- | --- | --- |"]
        L += [f"| `{c['segment']}` | {c['from']} | {c['to']} | {c['why']} |" for c in changes]
        L.append("")
    for i, f in enumerate(args.reviews or [], 1):
        r = read_json(Path(f))
        L += [f"## 第 {i} 轮独立核对（`{Path(f).name}`）\n", f"- 核对者：{r.get('_reviewer', '—')}",
              f"- 被核对的英文：`{r.get('_input_english', '—')}`", f"- 结论：{r.get('overall')}"]
        for k in SEG_IDS:
            v = (r.get("segments") or {}).get(k, {})
            L.append(f"- `{k}`：{v.get('verdict', '—')}")
            L += [f"  - [{x.get('type')}] 「{x.get('zh')}」→ `{x.get('en')}`：{x.get('problem')}"
                  f"（建议：`{x.get('suggested_en')}`）" for x in v.get("issues") or []]
        for a in r.get("source_ambiguities") or []:
            L.append(f"- 原文歧义 `{a.get('segment')}`「{a.get('zh')}」：{a.get('problem')}"
                     + (f" **处理**：{a['resolution']}" if a.get("resolution") else ""))
        L.append("")
    if previous:
        L += [f"重建：替换了之前的 v5（sha256 `{previous}`，未被任何 run 使用）。\n"]
    L += ["## 插入 prompt 的英文块\n", "```", block(en).rstrip("\n"), "```", ""]
    (out / "translation_check.md").write_text("\n".join(L), encoding="utf-8")
    print(f"-> {TARGET.relative_to(ROOT)}, {out / 'prompt_diff.txt'}, {out / 'translation_check.md'}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("forward-handoff")
    f.add_argument("--out", required=True)
    f.add_argument("--reader", required=True)
    b = sub.add_parser("back-handoff")
    b.add_argument("--out", required=True)
    b.add_argument("--reader", required=True)
    b.add_argument("--forward", help="reader whose English is back-translated")
    b.add_argument("--english-file", help="back-translate this reviewed English instead")
    b.add_argument("--name", help="handoff dir name (default backtranslate_<reader>)")
    c = sub.add_parser("build")
    c.add_argument("--out", required=True)
    c.add_argument("--forward", required=True)
    c.add_argument("--back")
    c.add_argument("--back-dir", help="back-translation handoff dir name (default backtranslate_<back>)")
    c.add_argument("--english-file", help="reviewed English segments JSON, instead of translate_<forward>")
    c.add_argument("--reviews", nargs="*", help="translation review JSON files, rendered in order")
    c.add_argument("--rebuild", action="store_true")
    args = p.parse_args()
    out = Path(args.out)
    if args.cmd == "forward-handoff":
        handoff(out, f"translate_{args.reader}", PROMPTS["forward"], segments(out),
                {"source": "review_decisions.md 定稿"})
    elif args.cmd == "back-handoff":
        en, _ = english(out, args)
        handoff(out, args.name or f"backtranslate_{args.reader}", PROMPTS["back"], en,
                {"source": args.english_file or f"translate_{args.forward}/out/rules.json"})
    else:
        cmd_build(args)


if __name__ == "__main__":
    main()
