"""Run an independent, identically grouped 2a assessment through NV Inference."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
from urllib.error import HTTPError

from . import facts, run
from .run import api, check, core, freeze, remote

RUN = "20261230-domain-nvopus-v1"
OUT = run.OUT.parent / RUN
MODEL = "aws/anthropic/bedrock-claude-opus-5-6"


def body(msg):
    return dict(model=MODEL, max_tokens=4096, messages=run.body(msg)["messages"])


def plan():
    table = run.plan()
    freeze(OUT / "requests.json", dict(
        run_id=RUN, service=remote.NV, params=body("") | {"messages": []},
        files=core.pathmap([Path(__file__), Path(facts.__file__), OUT / "protocol.md",
                            run.OUT / "requests.json", run.PROMPT, core.MANIFEST]),
        jobs={k: dict(ids=b, sha256=api.digest(msg)) for k, (b, msg) in table.items()}))
    return table


def classify(batch, msg, res):
    if res.get("model") != MODEL:
        raise ValueError("Unexpected response model")
    choice = res["choices"][0]
    if choice["message"].get("refusal") or choice.get("finish_reason") in ("refusal", "content_filter", "safety"):
        return "refused", {}
    if choice.get("finish_reason") != "stop":
        return "incomplete", {}
    try:
        return "ok", run.decode(batch, msg, choice["message"].get("content") or "")
    except (ValueError, TypeError, IndexError, KeyError):
        return "invalid", {}


def execute(k, batch_msg, out=OUT):
    batch, msg = batch_msg
    path = out / "votes" / (k + ".json")
    if path.exists():
        record = json.loads(path.read_text())
        check(record["sha256"] == api.digest(msg) and record["model"] == MODEL, "Changed job")
        return
    attempts = []
    for t in range(4):
        start = time.monotonic()
        try:
            response = remote.send(remote.NV, body(msg))
        except HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504):
                raise RuntimeError("HTTP " + str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (TimeoutError, OSError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            status, votes = classify(batch, msg, response)
            usage = {key: (response.get("usage") or {}).get(key)
                     for key in ("prompt_tokens", "completion_tokens", "cost")}
            attempts.append(dict(seconds=round(time.monotonic() - start, 2), status=status, **usage))
            freeze(path, dict(sha256=api.digest(msg), model=MODEL, status=status,
                              votes=votes, attempts=attempts))
            print(k, status, len(votes), attempts[-1]["seconds"], flush=True)
            return
        time.sleep(2**(t+1))
    raise RuntimeError("Transport failure in " + k)


def read(table=None, out=OUT):
    statuses, data, usage = {}, {}, []
    if table is None:
        table = plan()
    for k, (batch, msg) in table.items():
        obj = json.loads((out / "votes" / (k + ".json")).read_text())
        check(obj["sha256"] == api.digest(msg) and obj["model"] == MODEL, "Wrong request")
        check(obj["status"] in ("ok", "invalid", "refused", "incomplete"), "Unexpected status")
        check(not statuses.keys() & set(batch), "Duplicate target")
        check(obj["votes"].keys() == (set(batch) if obj["status"] == "ok" else set()), "Bad coverage")
        for vote in obj["votes"].values():
            run.validate(vote)
        statuses.update(dict.fromkeys(batch, obj["status"]))
        data.update(obj["votes"])
        usage.append(obj["attempts"][-1])
    freeze(out / "coverage.json", dict(
        statuses=statuses, scored=len(data), responses=len(usage),
        batches=dict(Counter(v["status"] for v in usage)),
        prompt_tokens=sum(v["prompt_tokens"] or 0 for v in usage),
        completion_tokens=sum(v["completion_tokens"] or 0 for v in usage)))
    return data


def score():
    data, panel = read(), facts.other_votes()
    trials = {s: facts.predict(s, data, panel) for s in core.SPLITS}
    freeze(OUT / "decision.json", dict(lock=core.RUN, inputs=core.pathmap([
        OUT / "requests.json", OUT / "coverage.json", facts.family.OUT / "sources.json",
        *sorted((OUT / "votes").glob("*.json"))])))
    core.evaluate(OUT, "domain-nvopus", trials)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--score", action="store_true")
    args = parser.parse_args()
    jobs = list(plan().items())[:args.limit]
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda pair: execute(*pair), jobs))
    if args.score:
        score()
