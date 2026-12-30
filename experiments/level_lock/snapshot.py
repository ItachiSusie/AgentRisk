"""Read the previously validated static predictions in a checkout containing the input files."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.combined_release import run
from experiments.domain_lock.core import freeze, check, lock

OUT = run.OUT.parent / "20261230-labels-action-lock-v1"
STATIC = ROOT / "results/analysis/static-crossfit/20261230-static-v1/frozen.json"
FILE = OUT / "static.json"


def extract(checkout):
    # Only static model predictions and relative input file digests cross checkouts.
    snippet = """
import json
from experiments.static_crossfit.inputs import load
a,b,folds,files=load()
print(json.dumps(dict(features={**a,**b},folds=folds,files=files)))
"""
    obj = json.loads(subprocess.check_output([sys.executable, "-B", "-c", snippet], cwd=checkout))
    pin = json.loads(STATIC.read_text())
    check(obj["folds"] == pin["folds"] and obj["features"].keys() == set(pin["folds"]) | set(pin["dev"]),
          "Input partition mismatch")
    check(all(pin["files"].get(p) == digest for p, digest in obj["files"].items()), "Input digest mismatch")
    check(all(set(x) == set(("opus","haiku","domains","deepseek","drivers","plain","astra","impact","mandate"))
              for x in obj["features"].values()), "Unexpected model input")
    freeze(FILE, dict(static=lock.digest(STATIC), **obj))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    extract(parser.parse_args().checkout)
