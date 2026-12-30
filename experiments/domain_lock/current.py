"""Read the pinned AgentRisk predictions and optionally replace only Task 2a."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiments.domain_lock import core
from experiments.domain_lock.core import DOM, DRV, LEV, INT, check
from common import validate_prediction

ACTIVE = ROOT / "results/analysis/frozen-actions/ACTIVE.json"
MANIFEST_SHA256 = "b3ea136a12209d6800abb877c4b5780649b65bcd45a650daaf320fcdc3b3da82"
OFFICIAL = ROOT / "data/official/starting-kit-20261124/metrics.py"
OFFICIAL_SHA256 = "b79d3d73d7c53265f7523aae784dcc1cded02001b116b8e28b5b0cdbe3324603"


def _manifest():
    """Check the trusted digest before using any paths in the lock document."""
    info = json.loads(ACTIVE.read_text(encoding="utf-8"))
    expected = dict(run_id=core.RUN, manifest=str(core.MANIFEST.relative_to(ROOT)),
                    sha256=MANIFEST_SHA256, policy=core.POLICY, fixed=[LEV, DRV, INT],
                    task13=core.lock.RUN, task2b=core.isolate.RUN, branch="both",
                    source=core.SOURCE.name, task2a="baseline",
                    entrypoint="experiments/domain_lock/current.py")
    check(info == expected, "Active configuration changed")
    raw = core.MANIFEST.read_bytes()
    check(sha256(raw).hexdigest() == MANIFEST_SHA256, "Lock digest mismatch")
    doc = core.manifest()
    check(doc == json.loads(raw), "Lock changed while reading")
    check(all(doc[k] == info[k] for k in ("run_id", "policy", "fixed", "task13", "task2b", "branch", "source"))
          and set(doc["splits"]) == set(core.SPLITS), "Unexpected lock metadata")
    return doc


def verify():
    """Read-only verification of every split, including the fixed field values."""
    doc = _manifest()
    counts = {}
    for split in core.SPLITS:
        base = core.base_rows(split, doc)
        for row in base.values():
            validate_prediction({DOM: row[DOM]}, "task2a")
        counts[split] = len(base)
    return counts


def baseline(split):
    """Get the original domains without sharing the source rows' lists."""
    return {i: list(row[DOM]) for i, row in core.base_rows(split, _manifest()).items()}


def combine(split, domains):
    """Return new four-field rows keyed by ID. Pass None to keep the original domains."""
    base = core.base_rows(split, _manifest())
    if domains is None:
        domains = {i: row[DOM] for i, row in base.items()}
    check(isinstance(domains, dict), "Expected domains keyed by example_id")
    merged = core.assemble(base, domains)
    # Copy each label list separately, even if the caller reused one list for many IDs.
    return {i: {LEV: row[LEV], DOM: list(row[DOM]), DRV: list(row[DRV]), INT: row[INT]}
            for i, row in merged.items()}


def read_domains(path):
    """Accept the official 2a-only format, including aliases and one-based IDs."""
    check(core.lock.digest(OFFICIAL) == OFFICIAL_SHA256, "Unexpected official evaluator")
    kit = runpy.run_path(str(OFFICIAL))
    rows = kit["read_jsonl"](Path(path))
    result = {}
    for i, row in rows.items():
        check(row.keys() == {"example_id", DOM}, "Expected only example_id and risk_domains")
        result[i] = kit["normalize_value"](row[DOM], "2a", i)
    return result


def export(split, out, task2a=None):
    """Validate everything before creating a new output directory. Never overwrite it."""
    rows = combine(split, read_domains(task2a) if task2a is not None else None)
    payload = "".join(json.dumps({"example_id": i, **row}, ensure_ascii=False,
                                 sort_keys=True, separators=(",", ":")) + "\n"
                      for i, row in sorted(rows.items()))
    dest = Path(out)
    dest.mkdir(parents=True, exist_ok=False)
    output = dest / "combined.jsonl"
    with output.open("x", encoding="utf-8") as stream:
        stream.write(payload)
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="Check all frozen splits without writing")
    parser.add_argument("--split", choices=core.SPLITS)
    parser.add_argument("--task2a", type=Path, help="Optional 2a-only predictions.jsonl")
    parser.add_argument("--out", type=Path, help="New directory for combined.jsonl")
    args = parser.parse_args(argv)
    if args.verify and any((args.split, args.task2a, args.out)):
        parser.error("--verify cannot be combined with export arguments")
    if not args.out and (args.split or args.task2a):
        parser.error("export requires --split and --out")
    if args.out and not args.split:
        parser.error("--out requires --split")
    try:
        if args.out:
            print(export(args.split, args.out, args.task2a))
        else:
            print(json.dumps(dict(run_id=core.RUN, sha256=MANIFEST_SHA256, splits=verify())))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
