"""Resume missing batches and explicitly track Sonnet CLI mixed usage records."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.sonnet_family import run
from experiments.evidence_pairs.score import check, freeze
from harness import llm


def valid(models):
    return models in ([run.MODEL], ["claude-sonnet-5", run.MODEL])


def execute(system, key, job):
    if run.STOP.is_set():
        return False
    batch, text, schema = job
    try:
        raw = llm.call(system, text, schema, run.MODEL, effort=run.EFFORT, retries=0,
                       timeout=180, cache_dir=run.CACHE)
        meta = raw["meta"]
        check(valid(meta["models"]), "Unexpected model identity")
        freeze(run.OUT / "votes" / (key + ".json"),
               dict(sha256=run.api.digest(text), votes=run.decode(batch, raw["output"]),
                    model=run.MODEL, models=meta["models"], input_tokens=meta["input_tokens"],
                    output_tokens=meta["output_tokens"]))
        return True
    except Exception:
        run.STOP.set()
        raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    system, jobs = run.batches()
    missing = [k for k in jobs if not (run.OUT / "votes" / (k + ".json")).exists()]
    if not args.run:
        print("Remaining", len(missing))
        return
    check(llm.backend_of(run.MODEL) == "claude-code-cli", "Requires isolated CLI")
    llm._sandbox()
    with ThreadPoolExecutor(max_workers=3) as pool:
        for n, ok in enumerate(pool.map(lambda k: execute(system, k, jobs[k]), missing), 1):
            if ok:
                print(n, len(missing), flush=True)


if __name__ == "__main__":
    main()
