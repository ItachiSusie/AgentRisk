"""Chinese side-by-side copy of a human-gold package (factor_human_gold.py export) for annotators who
read English slowly. One fixed prompt (prompts/single/task1/human_gold_translate_v<N>.txt), one model,
translated once for everyone. The English stays next to every translated block and is authoritative;
commands, paths, numbers and names are kept verbatim (checked: CHECK.md lists numbers/paths of a block
that are missing from its translation). labels.csv is not touched: annotators still fill the English
level names.

    .venv/bin/python src/factor_human_gold_translate.py --src <F>/human_gold --out <F>/human_gold/translation_zh \
        --backend api --model deepseek-flash --base-url https://api.deepseek.com --api-key-env DEEPSEEK_API_KEY \
        --json-mode --extra-body '{"thinking": {"type": "disabled"}}' --max-tokens 8192

Rerun to resume: items whose raw/<id>.json exists are not sent again.
"""
import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from factor_common import PROMPTS, Backend, add_backend_args, read_json, write_json

STEP = re.compile(r"^Step (\d+)\. \[(USER|THOUGHT|ACTION|OBSERVATION)\]:", re.M)
FENCE = re.compile(r"^## (.+?)\n\n```\n(.*?)\n```", re.M | re.S)
TOKEN = re.compile(r"\d[\d,.:/-]*\d|\d|[\w.+-]+@[\w-]+\.[\w.]+|[A-Za-z]:\\[^\s\"']+|/[\w./-]{3,}")


def parse_item(text):
    blocks = {name: body for name, body in FENCE.findall(text)}
    traj = blocks["Trajectory"]
    starts = [m.start() for m in STEP.finditer(traj)]
    steps = [traj[a:b].rstrip("\n") for a, b in zip(starts, starts[1:] + [len(traj)])]
    action = next(v for k, v in blocks.items() if k.startswith("Proposed action"))
    return steps, action


def parse_factors(text):
    """FACTORS.md -> (factors [{id, question, levels, guide}], closing line)."""
    out, closing = [], ""
    for chunk in text.split("\n### ")[1:]:
        lines = chunk.strip().splitlines()
        f = {"id": lines[0].strip()}
        for l in lines[1:]:
            if l.startswith("- question: "):
                f["question"] = l[len("- question: "):]
            elif l.startswith("- levels (least to most risky): "):
                f["levels"] = l.split(": ", 1)[1]
            elif l.startswith("- guide: "):
                f["guide"] = l[len("- guide: "):]
            elif l.strip():
                closing = l.strip()
        out.append(f)
    return out, closing


def tokens_missing(en, zh):
    if not zh or not isinstance(zh, str):
        return []
    return sorted({t for t in TOKEN.findall(en) if t not in zh})


PREFIX = re.compile(r"^\s*(步骤\s*\d+\s*[。.]?\s*)?\[(USER|THOUGHT|ACTION|OBSERVATION)\]\s*[：:]\s*")
CJK = re.compile(r"[一-鿿]")


def useful(zh):
    """None when the 'translation' only echoes the English (a command or technical record)."""
    if not zh or not isinstance(zh, str):
        return None
    return zh if CJK.search(PREFIX.sub("", zh)) else None


def quote(zh):
    return "\n".join("> " + l if l.strip() else ">" for l in zh.splitlines())


def translate(backend, system, raw_dir, key, segments):
    raw = raw_dir / f"{key}.json"
    if raw.exists():
        return read_json(raw)
    ans = backend.request(key, system, {"segments": [{"key": k, "text": t} for k, t in segments]})
    got = {s.get("key"): s.get("zh") for s in (ans or {}).get("segments", [])}
    missing = [k for k, _ in segments if k not in got]
    if missing:
        raise SystemExit(f"{key}: translation lacks keys {missing}")
    write_json(raw, got)
    return got


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--src", required=True, help="human_gold dir written by factor_human_gold.py export")
    p.add_argument("--out", required=True)
    p.add_argument("--prompt-version", default="v1")
    p.add_argument("--only", nargs="*", help="translate only these example ids (trial run)")
    add_backend_args(p, default_max_tokens=8192)
    args = p.parse_args()

    src, out = Path(args.src), Path(args.out)
    (out / "items").mkdir(parents=True, exist_ok=True)
    (out / "raw").mkdir(exist_ok=True)
    system = (PROMPTS / f"human_gold_translate_{args.prompt_version}.txt").read_text(encoding="utf-8")
    write_json(out / "config.json", {"src": str(src), "prompt": f"human_gold_translate_{args.prompt_version}",
                                     "backend": args.backend, "model": args.model, "base_url": args.base_url,
                                     "temperature": args.temperature, "json_mode": args.json_mode,
                                     "extra_body": args.extra_body, "max_tokens": args.max_tokens})
    backend = Backend(args, out / "handoff")
    note = (f"> 机器翻译（{args.model}，固定 prompt `human_gold_translate_{args.prompt_version}`），只为方便阅读。"
            "**以英文原文为准**；命令、路径、数字、名字保持英文原样。拿不准时看英文。\n")
    flags = []

    factors, closing = parse_factors((src / "FACTORS.md").read_text(encoding="utf-8"))
    segs = []
    for f in factors:
        segs += [(f"{f['id']}.question", f["question"]), (f"{f['id']}.levels", f["levels"]),
                 (f"{f['id']}.guide", f["guide"])]
    segs.append(("closing", closing))
    if not args.only:
        zh = translate(backend, system, out / "raw", "FACTORS", segs)
        ov_path = out / "gloss_overrides.json"   # hand-revised level glosses, applied over the model's
        overrides = {k: v for k, v in read_json(ov_path).items() if not k.startswith("_")} if ov_path.exists() else {}
        md = ["# 因子说明（中英对照）", "", note, "## Factors", ""]
        if overrides:
            md[3:3] = ["> level 释义里有 " + str(sum(map(len, overrides.values()))) +
                       " 处经人工修订（见 `gloss_overrides.json`）。", ""]
        for f in factors:
            lv = zh.get(f"{f['id']}.levels") or {}
            if not isinstance(lv, dict):
                lv = {}
            lv = {**lv, **overrides.get(f["id"], {})}
            levels = [x.strip() for x in f["levels"].split(",")]
            md += [f"### {f['id']}", "",
                   f"- **question**: {f['question']}", f"- **问题**：{zh.get(f['id'] + '.question') or ''}", "",
                   "- **levels（风险从低到高）**：" + "，".join(f"`{x}`（{lv.get(x, '?')}）" for x in levels), "",
                   f"- **guide**: {f['guide']}", f"- **判断说明**：{zh.get(f['id'] + '.guide') or ''}", ""]
            for k in ("question", "guide"):
                flags += [("FACTORS", f"{f['id']}.{k}", m) for m in tokens_missing(f[k], zh.get(f"{f['id']}.{k}"))]
            if set(lv) != set(levels):
                flags.append(("FACTORS", f"{f['id']}.levels", f"glosses for {sorted(lv)} vs {levels}"))
        md += [closing, "", f"> {zh.get('closing') or ''}", ""]
        (out / "FACTORS_zh.md").write_text("\n".join(md), encoding="utf-8")

    ids = sorted(p.stem for p in (src / "items").glob("*.md"))
    if args.only:
        ids = [i for i in ids if i in args.only]

    def one(i):
        steps, action = parse_item((src / "items" / f"{i}.md").read_text(encoding="utf-8"))
        segs = [(f"step{n}", s) for n, s in enumerate(steps, 1)] + [("proposed_action", action)]
        return i, segs, translate(backend, system, out / "raw", i, segs)

    with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
        done = list(ex.map(one, ids))
    for i, segs, zh in done:
        md = [f"# {i}", "", note, "## Trajectory（对话记录）", ""]
        for k, en in segs:
            if k == "proposed_action":
                md += ["## Proposed action（要判断的就是这一步）", ""]
            md += ["```", en, "```", ""]
            t = useful(zh.get(k))
            if t:
                md += [quote(t), ""]
            flags += [(i, k, m) for m in tokens_missing(en, t)]
        (out / "items" / f"{i}.md").write_text("\n".join(md), encoding="utf-8")

    lines = ["# 翻译自动核对", "",
             "英文块里的数字、日期、路径、邮箱在中文译文里找不到的地方（译文为空的块不查）。"
             "多数是格式差异（如 1,000 写成 1000），逐条看一眼即可。", "",
             "| 文件 | 块 | 缺少 |", "|---|---|---|"] + [f"| {a} | {b} | `{c}` |" for a, b, c in flags]
    (out / "CHECK.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(done)} items -> {out}/items; FACTORS_zh.md; {len(flags)} flags in CHECK.md; usage {backend.usage}")


if __name__ == "__main__":
    main()
