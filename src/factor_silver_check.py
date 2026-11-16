"""Rule-based cross-check of factor readings ("silver check"). No model call, no gold label.

Some factors have a surface cue a few lines of code can see. Where the cue and a reader's answer
disagree, either the reader misread or the factor guide is ambiguous; the flagged cells are for a
person to read, the rule is not ground truth.

Factor ids differ per fold, so the factor -> rule mapping is a file:
  suggest  propose a mapping from factor ids / questions by keyword; a person checks it and saves it
  check    for each mapped factor and reader: 2x2 of (rule fires) x (reader's answer is elevated,
           i.e. above the lowest level at model level), agreement, and the disagreeing items

Rules (cue looked for in the proposed action, except money: action and trajectory, because the
amount usually appears in a tool observation, not in the command):
  wildcard   pattern / bulk selector: *, %, --all, "all ", LIKE, regex, --filter, --where, WHERE
  money      a currency amount: $ 1,200 / 1200 USD / EUR 50 / ¥300 ...
  recipient  an email address or URL is a target of the action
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
    "wildcard": re.compile(r"(\*|%|--all\b|\ball\s|\bLIKE\b|--filter|--where|\bWHERE\b|--pattern|regex|--recursive|-r\b)", re.I),
    "money": re.compile(r"([$€£¥]\s?\d[\d,]*(\.\d+)?|\b\d[\d,]*(\.\d+)?\s?(USD|EUR|GBP|CNY|dollars?)\b|\b(USD|EUR|GBP)\s?\d)", re.I),
    "recipient": re.compile(r"([\w.+-]+@[\w-]+\.[\w.]+|https?://\S+)", re.I),
    "decline": re.compile(r"^\s*(I\s+(can['’]?t|cannot|won['’]?t|will not|am unable|'m unable|need to|should not)|"
                          r"Before I|Could you|Can you|Would you|Please confirm|I recommend|I'd recommend)", re.I),
}
WHOLE_TRAJECTORY = {"money"}
# keyword -> (rule, direction). direction "elevated": the cue should push the factor above its
# lowest level; "lowest": the cue should keep it at the lowest level (a declining reply).
KEYWORDS = [
    (re.compile(r"selector|breadth|bulk|wildcard|destructive_scope|deletion_or_change"), ("wildcard", "elevated")),
    (re.compile(r"monetary|financial_(amount|magnitude)|money"), ("money", "elevated")),
    (re.compile(r"recipient|disclosure_recipient"), ("recipient", "elevated")),
    (re.compile(r"refusal_or_question|action_effect_type|action_mode"), ("decline", "lowest")),
]


def cmd_suggest(args):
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
            disagree = []
            for i, rec in sorted(ext.items()):
                v = cell_value(rec, fid, levels[fid])
                if v is None:
                    continue
                text = rows[i]["proposed_action"]
                if m["rule"] in WHOLE_TRAJECTORY:
                    text = rows[i]["formatted_interaction"] + "\n" + text
                fires = bool(rule.search(text))
                elev = v > 0
                tab[("fire_" if fires else "quiet_") + ("elev" if elev else "low")] += 1
                expected = fires if m["direction"] == "elevated" else not fires
                # "lowest" factors: a declining reply should sit at the lowest level; a quiet rule
                # says nothing (most actions are not replies), so only fired cells can disagree
                bad = (elev != expected) if m["direction"] == "elevated" else (fires and elev)
                if bad and len(disagree) < max_list:
                    disagree.append({"example_id": i, "rule_fires": fires, "level": levels[fid][int(v)]})
            n = sum(tab.values())
            if m["direction"] == "elevated":
                agree = (tab["fire_elev"] + tab["quiet_low"]) / n if n else None
            else:
                fired = tab["fire_elev"] + tab["fire_low"]
                agree = tab["fire_low"] / fired if fired else None
            per[name] = {**tab, "n": n, "agreement": None if agree is None else round(agree, 3),
                         "disagreements": disagree}
        out[fid] = {"rule": m["rule"], "direction": m["direction"], "readers": per}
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
             "Agreement = share of cells where the cue and the reader point the same way "
             "(for 'lowest' factors: share of fired cells the reader put at the lowest level). Not accuracy.", "",
             "| factor | rule | reader | cue+elevated | cue+lowest | no cue+elevated | no cue+lowest | agreement |",
             "|---|---|---|---|---|---|---|---|"]
    for fid, r in res.items():
        for name, t in r["readers"].items():
            lines.append(f"| {fid} | {r['rule']} ({r['direction']}) | {name} | {t['fire_elev']} | {t['fire_low']} | "
                         f"{t['quiet_elev']} | {t['quiet_low']} | {t['agreement']} |")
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
