"""Retrieve same-task contrast cases from disjoint training groups for NV Opus."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import time
from urllib.error import HTTPError

from . import facts, run
from .run import DOM, api, check, core, freeze, remote
from experiments.model_family import context

OUT = run.OUT.parent / "20261230-domain-nvcal-v1"
MODEL = "aws/anthropic/bedrock-claude-opus-5-5"
PREFIX = run.ROOT / "prompts/single/domain_examples_v1.md"


def references(batch, pool, feat, wrong, groups):
    blocked = {groups[i]["scenario_group"] for i in batch}
    check(all(groups[j]["scenario_group"] not in blocked for j in pool), "Example leakage")
    selected = set()
    for i in batch:
        words, labels = feat[i]
        def rank(j):
            w, c = feat[j]
            return .6 * context.similarity(labels, c) + .4 * context.similarity(words, w)
        for mistake in (False, True):
            options = [j for j in pool if wrong[j] == mistake and groups[j]["scenario_group"] not in blocked]
            if options:
                choice = max(options, key=lambda j: (rank(j), api.digest(j)))
                selected.add(choice)
                blocked.add(groups[choice]["scenario_group"])
    return sorted(selected, key=api.digest)


def body(msg):
    return dict(model=MODEL, max_tokens=4096, messages=[
        dict(role="system", content=run.PROMPT.read_text() + "\n" + PREFIX.read_text()),
        dict(role="user", content=msg)])


def plan():
    table = run.plan()
    fixed, groups, folds, raw, rows, _ = run.review.rows_and_priors()
    opinions = [remote.votes(name, table) for name in ("kimi", "glm")]
    feat = {i: context.features(rows[i], [model[i] for model in opinions]) for i in rows}
    jobs, index = {}, {}
    for k, (batch, cases) in table.items():
        f = folds.get(batch[0], -1)
        check(all(folds.get(i, -1) == f for i in batch), "Mixed folds")
        pool = context.bank(f, folds, fixed["train"])
        wrong = {j: set(raw[j][DOM]) != set(opinions[0][j][DOM]) for j in pool}
        examples = references(batch, pool, feat, wrong, groups)
        refs = [dict(context.compact(raw[j]), domains=context.demo(raw[j])["domains"]) for j in examples]
        msg = api.encoded(dict(examples=refs, targets=json.loads(cases)))
        jobs[k] = batch, msg, cases
        index[k] = dict(ids=batch, examples=examples, sha256=api.digest(msg))
    freeze(OUT / "requests.json", dict(
        run_id=OUT.name, service=remote.NV, params=body("") | {"messages": []}, jobs=index,
        inputs=core.pathmap([Path(__file__), Path(facts.__file__), Path(context.__file__),
                            run.PROMPT, PREFIX, core.MANIFEST, OUT / "protocol.md",
                            run.OUT / "requests.json", remote.OUT / "requests.json"])))
    return jobs


def classify(batch, cases, res):
    check(res.get("model") == MODEL, "Wrong model")
    choice = res["choices"][0]
    if choice["message"].get("refusal") or choice.get("finish_reason") in ("refusal", "content_filter", "safety"):
        return "refused", {}
    if choice.get("finish_reason") != "stop":
        return "incomplete", {}
    try:
        return "ok", run.decode(batch, cases, choice["message"].get("content") or "")
    except (ValueError, TypeError, IndexError, KeyError):
        return "invalid", {}


def execute(pair):
    k, (batch, msg, cases) = pair
    path = OUT / "votes" / (k + ".json")
    if path.exists():
        obj = json.loads(path.read_text())
        check(obj["sha256"] == api.digest(msg) and obj["model"] == MODEL, "Changed job")
        return
    attempts = []
    for t in range(4):
        start = time.monotonic()
        try:
            res = remote.send(remote.NV, body(msg))
        except HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504):
                raise RuntimeError("HTTP " + str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (TimeoutError, OSError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            status, votes = classify(batch, cases, res)
            usage = {key: (res.get("usage") or {}).get(key)
                     for key in ("prompt_tokens", "completion_tokens", "cost")}
            attempts.append(dict(seconds=round(time.monotonic() - start, 2), status=status, **usage))
            freeze(path, dict(sha256=api.digest(msg), model=MODEL, status=status,
                              votes=votes, attempts=attempts))
            print(k, status, len(votes), attempts[-1]["seconds"], flush=True)
            return
        time.sleep(2**(t+1))
    raise RuntimeError("Transport failure in " + k)


def read():
    statuses, data, usage = {}, {}, []
    for k, (batch, msg, cases) in plan().items():
        obj = json.loads((OUT / "votes" / (k + ".json")).read_text())
        check(obj["sha256"] == api.digest(msg) and obj["model"] == MODEL, "Wrong request")
        check(obj["status"] in ("ok", "invalid", "refused", "incomplete"), "Unexpected status")
        check(not statuses.keys() & set(batch), "Duplicate target")
        check(obj["votes"].keys() == (set(batch) if obj["status"] == "ok" else set()), "Bad coverage")
        for value in obj["votes"].values():
            run.validate(value)
        statuses.update(dict.fromkeys(batch, obj["status"]))
        data.update(obj["votes"])
        usage.append(obj["attempts"][-1])
    freeze(OUT / "coverage.json", dict(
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
    core.evaluate(OUT, "domain-nvcal", trials)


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
            list(pool.map(execute, jobs))
    if args.score:
        score()
