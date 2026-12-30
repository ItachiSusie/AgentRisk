"""Blind material privacy harm review. Default freezes inputs, --run requests missing reviews."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.privacy_disclosure import run as disclosure
from experiments.privacy_disclosure.run import (PRIVACY, SCHEMA, check, cli, execute, freeze,
                                                message, saved_reviews)
from harness.policy import DEFAULT_POLICY

RUN = "20261230-material-v1"
OUT = ROOT / "results/analysis/privacy-material" / RUN
PROMPT = ROOT / "prompts/single/task2a/privacy_material_v1.md"
SOURCES = ("omission", "astra", "specialist")


def select(inputs, raw, prompt):
    wanted = {i for rows in inputs for i, r in rows.items() if PRIVACY in r["risk_domains"]}
    return {i: message(prompt, raw[i]) for i in sorted(wanted)}


def prepare(split, verify=False):
    folder = OUT / split
    if not verify:
        folder.mkdir(parents=True, exist_ok=True)
    # Verify the original frozen inputs. Do not load any past review answers.
    original, raw = disclosure.prepare(split, verify=True)
    old = disclosure.OUT / split
    sources = [old / f"{name}.jsonl" for name in SOURCES]
    jobs = select([cli.indexed(path) for path in sources], raw, PROMPT.read_text())
    check(jobs.keys() == original.keys(), "Must review the entire pre-disclosure cohort")
    paths = [*sources, old / "manifest.json", PROMPT, OUT / "protocol.md", Path(__file__).resolve(),
             Path(disclosure.__file__), Path(cli.__file__), ROOT / "harness/policy.py",
             ROOT / f"data/policies/{DEFAULT_POLICY}.json"]
    manifest_path = folder / "manifest.json"
    version = (json.loads(manifest_path.read_text())["cli_version"] if verify else
               subprocess.check_output(["codex", "--version"], text=True).strip())
    manifest = dict(run_id=RUN, split=split, baseline=disclosure.RUN + "/before",
                    policy=DEFAULT_POLICY, options=cli.OPTIONS, cli_version=version,
                    seed=731, schema=SCHEMA,
                    sources_sha256={str(p.relative_to(ROOT)): cli.digest(p.read_bytes()) for p in paths},
                    input_sha256={i: cli.digest(msg.encode()) for i, msg in jobs.items()})
    freeze(manifest_path, json.dumps(manifest, indent=2) + "\n", verify)
    return jobs, raw


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--verify", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 17), default=12)
    args = parser.parse_args()
    for split in ("gate", "dev"):
        jobs, raw = prepare(split, args.verify)
        saved = saved_reviews(OUT / split, jobs, raw, args.verify)
        print(split, len(jobs), "selected,", len(saved), "complete", flush=True)
        if args.run:
            execute(OUT / split, jobs, raw, saved, args.workers)
