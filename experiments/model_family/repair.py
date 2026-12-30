"""Reissue only a known overlength response, under a separately versioned prompt."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.model_family import context, run
from experiments.model_family.run import api, lock, freeze, check

FORMAT = ROOT / "prompts/single/family_format_v1.md"
KEY = "train-4-018"
RUN = "20261230-format-v1"
OUT = run.OUT.parent / RUN


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    batch, message = context.prepare()[KEY]
    service, model = context.MODELS["next"]
    body = run.payload("q27", message)
    body["model"] = model
    body["messages"][0]["content"] += "\n\n" + context.PROMPT.read_text() + "\n\n" + FORMAT.read_text()
    path = context.OUT/"next"/(KEY+".json")
    freeze(OUT/"request.json", dict(run_id=RUN, batch=KEY, ids=batch, model=model,
           reason="3 labels returned on each axis, maximum 2", sha256=api.digest(api.encoded(body)),
           inputs={p.name:lock.digest(p) for p in (run.PROMPT, context.PROMPT, FORMAT, Path(__file__))}))
    result = OUT/"response.json"
    if not args.run or path.exists():
        return
    if not result.exists():
        raw = run.send(service, body)
        choice = raw["choices"][0]
        check(raw["model"] == model and choice["finish_reason"] == "stop"
              and not choice["message"].get("refusal"), "No complete response")
        votes = run.decode(batch, choice["message"]["content"])
        usage = {k: raw["usage"].get(k) for k in ("prompt_tokens", "completion_tokens", "cost")}
        freeze(result, dict(model=model, sha256=api.digest(message), votes=votes, repair=RUN,
                            attempts=[dict(stop="stop", **usage)]))
    freeze(path, run.json.loads(result.read_text()))


if __name__ == "__main__":
    main()
