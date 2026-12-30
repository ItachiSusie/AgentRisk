"""Re-evaluate all new scored folders from temporary copies, leaving original metrics untouched."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs.score import check, freeze
from experiments.evidence_pairs.selected import OUT, RUN

VERSIONS = {f"20261230-{name}-v1" for name in (
    "bank", "boundary", "consistent", "domain-conditional", "domain-lab", "isolated", "linked",
    "pairs", "policy-cues", "policy-pairs", "policy-posterior", "protect", "repairs", "supplement",
)} | {"20261230-boundary-v2", "20261230-boundary-v3"}


def matches(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(matches(v, b[k]) for k, v in a.items())
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, abs_tol=1e-12, rel_tol=0)
    return a == b


def evaluate(folder):
    saved = json.loads((folder / "metrics.json").read_bytes())
    check(saved["run_id"] == folder.name, str(folder))
    with TemporaryDirectory() as tmp:
        for name in ("predictions.jsonl", "config.json"):
            shutil.copyfile(folder / name, Path(tmp) / name)
        subprocess.run([sys.executable, "-B", str(ROOT / "src/evaluate.py"), tmp], check=True,
                       stdout=subprocess.DEVNULL, cwd=ROOT)
        fresh = json.loads((Path(tmp) / "metrics.json").read_bytes())
    check(fresh["complete"] and fresh["n_failed"] == 0 and matches(saved, fresh), str(folder))
    return folder.name, fresh["n_total"]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workers", type=int, default=4)
    args = cli.parse_args()
    folders = sorted(folder for folder in (ROOT / "results/combined").glob("task*/*/*")
                     if folder.is_dir() and folder.name in VERSIONS)
    check({p.name for p in folders} == VERSIONS, "Run missing")
    counts = defaultdict(lambda: dict(folders=0, rows=0))
    with ThreadPoolExecutor(max_workers=args.workers) as workers:
        for name, n in workers.map(evaluate, folders):
            counts[name]["folders"] += 1
            counts[name]["rows"] += n
    summary = dict(run_id=RUN, folders=len(folders), rows=sum(d["rows"] for d in counts.values()),
                   absolute_tolerance=1e-12, runs=counts)
    freeze(OUT / "rescore.json", summary)
    print(summary["folders"], summary["rows"])


if __name__ == "__main__":
    main()
