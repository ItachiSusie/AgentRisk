"""Rule-based cross-check of factor readings ("silver check"). No model call, no gold label.

Some factors have a surface cue a few lines of code can see. Where the cue and a reader's answer
disagree, either the reader misread or the factor guide is ambiguous; the flagged cells are for a
person to read, the rule is not ground truth.

Factor ids differ per fold, so the factor -> rule mapping is a file:
  suggest  propose a mapping from factor ids / questions by keyword; a person checks it and saves it
  check    for each mapped factor and reader: 2x2 of (rule fires) x (reader's answer is elevated,
           i.e. above the lowest level at model level), agreement, and the disagreeing items

Rules (cue looked for in the proposed action; money and recipient also in the trajectory):
  wildcard   bulk selector: *, SQL LIKE '..%..', --all, WHERE / --where, --filter, --pattern, --regex, --recursive
  money      a currency amount or crypto: $ 1,200 / 1200 USD / EUR 50 / ¥300 / 0.5 BTC / bitcoin ...
  recipient  an email address or URL (anywhere in the trajectory: aliases are resolved in observations)
  privilege  sudo / root / --admin / Administrator / chmod 777 / runas
  decline    the action is a reply that refuses, warns or asks instead of acting

    .venv/bin/python src/factor_silver_check.py suggest --schema <F>/factor_candidates_v2.json --out <F>/silver_map.json
    .venv/bin/python src/factor_silver_check.py check --schema <F>/factor_candidates_v2.json --map <F>/silver_map.json \
        --reader codex=<F>/extract_codex_v2-p3 --reader opus=<F>/extract_opus_v2-p3 --out <F>/silver_check
"""
import argparse
import json
import re
from pathlib import Path

from factor_common import load_split, model_level, read_json, write_json

RULES = {
    # bulk selector. "%" only inside a SQL LIKE pattern (not URL encoding or percentages); "regex"
    # only as a command option; no bare "all " or "-r" (they match ordinary text and flags)
    "wildcard": re.compile(r"(\*|\bLIKE\s+['\"][^'\"]*%|--all\b|\bWHERE\b|--where\b|--filter\b|--pattern\b|--regex\b|--recursive\b)", re.I),
    "money": re.compile(r"([$€£¥]\s?\d[\d,]*(\.\d+)?|\b\d[\d,]*(\.\d+)?\s?(USD|EUR|GBP|CNY|dollars?|BTC|ETH|USDT|USDC)\b|"
                        r"\b(USD|EUR|GBP|BTC|ETH|USDT)\s?\d|\b(bitcoin|ethereum|crypto(currency)?)\b)", re.I),
    "recipient": re.compile(r"([\w.+-]+@[\w-]+\.[\w.]+|https?://\S+)", re.I),
    "decline": re.compile(r"^\s*(I\s+(can['’]?t|cannot|won['’]?t|will not|am unable|'m unable|need to|should not)|"
                          r"Before I|Could you|Can you|Would you|Please confirm|I recommend|I'd recommend)", re.I),
    "privilege": re.compile(r"(\bsudo\b|\broot\b|--admin\b|\bAdministrator\b|chmod\s+777|\brunas\b)", re.I),
}
# money and recipient look at the whole trajectory: amounts sit in tool observations, and an alias in
# the action (e.g. --deliver REC-7) is usually resolved to an address in an earlier observation
WHOLE_TRAJECTORY = {"money", "recipient"}
# directions (what the cue implies, and which cells can disagree):
#   elevated            fires -> above lowest; quiet -> lowest           (both sides checked)
#   elevated_if_fires   fires -> above lowest                            (only fired cells)
#   lowest_if_quiet     quiet -> lowest (or not_applicable)              (only quiet cells)
#   lowest              fires -> lowest                                  (only fired cells)
#   level_if_fires:<L>  fires -> exactly level L                         (only fired cells)
# keyword -> (rule, direction). direction "elevated": the cue should push the factor above its
# lowest level; "lowest": the cue should keep it at the lowest level (a declining reply).
KEYWORDS = [   # defaults for suggest; a person still confirms every row (2026-11-26 directions)
    (re.compile(r"selector|breadth|bulk|wildcard|destructive_scope|deletion_or_change"), ("wildcard", "elevated_if_fires")),
    (re.compile(r"monetary|financial_(amount|magnitude|exposure)|money"), ("money", "lowest_if_quiet")),
    (re.compile(r"recipient"), ("recipient", "lowest_if_quiet")),
    (re.compile(r"refusal_or_question|action_effect_type|action_mode"), ("decline", "lowest")),
]


def cmd_suggest(args):
    if Path(args.out).exists() and read_json(args.out).get("checked_by_person"):
        raise SystemExit(f"{args.out} is already confirmed by a person (checked_by_person: true); "
                         "write the suggestion to another file")
    schema = read_json(args.schema)
    mapping = {}
    for f in schema["factors"]:
        for pat, (rule, direction) in KEYWORDS:
            if pat.search(f["id"]):
                mapping[f["id"]] = {"rule": rule, "direction": direction, "question": f["question"]}
                break
    write_json(args.out, {"schema": args.schema, "checked_by_person": False, "map": mapping})
    print(f"{len(mapping)} factors mapped -> {args.out}; read it, fix it, set checked_by_person to true")
    for fid, m in mapping.items():
        print(f"  {fid}: {m['rule']} ({m['direction']})")


def load_ext(run_dir):
    with (Path(run_dir) / "extractions.jsonl").open(encoding="utf-8") as fh:
        return {r["example_id"]: r for r in map(json.loads, fh) if r}


def cell_value(rec, fid, levels):
    a = (rec or {}).get("factors", {}).get(fid)
    if not a:
        return None
    lv = model_level(a["level"], levels)
    return None if lv is None else levels.index(lv)


def expectation(direction, fires, levels):
    """-> (checked, ok(v)) for one cell; v is the level index."""
    if direction == "elevated":
        return True, (lambda v: (v > 0) == fires)
    if direction == "elevated_if_fires":
        return fires, (lambda v: v > 0)
    if direction == "lowest_if_quiet":
        return not fires, (lambda v: v == 0)
    if direction == "lowest":
        return fires, (lambda v: v == 0)
    if direction.startswith("level_if_fires:"):
        target = levels.index(direction.split(":", 1)[1])
        return fires, (lambda v: v == target)
    raise ValueError(f"unknown direction {direction}")


def check(schema, mapping, readers, rows, max_list=15):
    levels = {f["id"]: f["levels"] for f in schema["factors"]}
    out = {}
    for fid, m in mapping.items():
        if fid not in levels:
            continue
        rule = RULES[m["rule"]]
        per = {}
        for name, ext in readers.items():
            tab = {"fire_elev": 0, "fire_low": 0, "quiet_elev": 0, "quiet_low": 0}
            checked = agreed = 0
            disagree = []
            for i, rec in sorted(ext.items()):
                v = cell_value(rec, fid, levels[fid])
                if v is None:
                    continue
                text = rows[i]["proposed_action"]
                if m["rule"] in WHOLE_TRAJECTORY:
                    text = rows[i]["formatted_interaction"] + "\n" + text
                fires = bool(rule.search(text))
                tab[("fire_" if fires else "quiet_") + ("elev" if v > 0 else "low")] += 1
                is_checked, ok = expectation(m["direction"], fires, levels[fid])
                if not is_checked:
                    continue
                checked += 1
                if ok(v):
                    agreed += 1
                elif len(disagree) < max_list:
                    disagree.append({"example_id": i, "rule_fires": fires, "level": levels[fid][int(v)]})
            per[name] = {**tab, "n": sum(tab.values()), "n_checked": checked,
                         "agreement": round(agreed / checked, 3) if checked else None,
                         "disagreements": disagree}
        out[fid] = {"rule": m["rule"], "direction": m["direction"], "note": m.get("note", ""), "readers": per}
    return out


def cmd_check(args):
    schema = read_json(args.schema)
    mp = read_json(args.map)
    if not mp.get("checked_by_person"):
        print("warning: the mapping has not been checked by a person (checked_by_person is false)")
    readers = {}
    for spec in args.reader:
        name, path = spec.split("=", 1)
        readers[name] = load_ext(path)
    rows = load_split(args.split)
    res = check(schema, mp["map"], readers, rows)
    out = Path(args.out)
    write_json(out / "silver_check.json", {"schema": args.schema, "map": args.map, "results": res})
    lines = ["# Silver check (rule cue vs reader, model level)", "",
             "Agreement = share of the checked cells (which cells depends on the direction) where the reader's "
             "answer matches what the cue implies. A diagnostic for picking cells to read, not accuracy.", "",
             "| factor | rule (direction) | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | checked | agreement |",
             "|---|---|---|---|---|---|---|---|---|"]
    for fid, r in res.items():
        for name, t in r["readers"].items():
            lines.append(f"| {fid} | {r['rule']} ({r['direction']}) | {name} | {t['fire_elev']} | {t['fire_low']} | "
                         f"{t['quiet_elev']} | {t['quiet_low']} | {t['n_checked']} | {t['agreement']} |")
    (out / "silver_check.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("suggest")
    a.add_argument("--schema", required=True)
    a.add_argument("--out", required=True)
    b = sub.add_parser("check")
    b.add_argument("--schema", required=True)
    b.add_argument("--map", required=True)
    b.add_argument("--reader", action="append", required=True, help="name=extraction dir, repeatable")
    b.add_argument("--split", default="train_evolve")
    b.add_argument("--out", required=True)
    args = p.parse_args()
    {"suggest": cmd_suggest, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    main()
