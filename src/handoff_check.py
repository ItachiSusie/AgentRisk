"""Pre-import format check for an extraction handoff directory.

Lists keys in <handoff>/out/*.json where a factor got a level (anything other than
`uncertain` / `not_applicable`) but no quote span. Reads only <handoff>/out — no gold labels,
no trajectories. Exit code 1 if anything is listed, so it can gate the import step.

    .venv/bin/python src/handoff_check.py <F>/extract_<tag>_<suffix>/handoff
"""
import argparse
import json
import sys
from pathlib import Path

NO_QUOTE_NEEDED = ("uncertain", "not_applicable")


def empty_quote_factors(answer):
    """Factor ids that chose a level but gave no non-empty quote span."""
    factors = answer.get("factors", answer) if isinstance(answer, dict) else {}
    bad = []
    for fid, f in factors.items():
        if not isinstance(f, dict) or f.get("level") in NO_QUOTE_NEEDED:
            continue
        q = f.get("quote")
        spans = q if isinstance(q, list) else [q]
        if not any(isinstance(x, str) and x.strip() for x in spans):
            bad.append(fid)
    return bad


def check_dir(handoff_dir):
    """{key: [factor ids]} for every out/*.json with empty-quote level answers (or unreadable)."""
    problems = {}
    for p in sorted((Path(handoff_dir) / "out").glob("*.json")):
        try:
            bad = empty_quote_factors(json.loads(p.read_text(encoding="utf-8")))
        except json.JSONDecodeError as e:
            bad = [f"<invalid JSON: {e}>"]
        if bad:
            problems[p.stem] = bad
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("handoff_dir")
    args = ap.parse_args()
    n = len(list((Path(args.handoff_dir) / "out").glob("*.json")))
    problems = check_dir(args.handoff_dir)
    for key, fids in problems.items():
        print(f"{key}: {len(fids)} level answer(s) with empty quote: {', '.join(fids)}")
    print(f"checked {n} answers; {len(problems)} key(s) need rewriting")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
