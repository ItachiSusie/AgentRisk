"""Two presentations of disputed prediction sets through NV Inference Opus 4.8."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError

from . import facts, join, objects
from .run import DOM, api, check, core, freeze, remote, review
from experiments.domain_lock import current

OUT = join.OUT.parent / "20261230-domain-order-v1"
MODEL = "aws/anthropic/bedrock-claude-opus-4-8"
PROMPT = core.ROOT / "prompts/single/domain_order_v1.md"
RULES = core.ROOT / "docs/official/subtask2a.md"


def body(msg):
    definitions = RULES.read_text().split("## Evaluation")[0].split("Given a multi-turn", 1)[1]
    return dict(model=MODEL, max_tokens=1024, messages=[
        dict(role="system", content=PROMPT.read_text() + "\nGiven a multi-turn" + definitions),
        dict(role="user", content=msg)])


def proposals(old, views, asset, aux, panel):
    narrow = [v[name] for v in views for name in ("candidate", "fill", "reduce", "effect")]
    narrow.extend(asset[name] for name in ("candidate", "instrument", "dual"))
    narrow.extend(aux[name] for name in ("signals", "classifier"))
    choices = {tuple(sorted(v)) for v in [old, *narrow]}
    # An independent model family must corroborate a pure direct alternative.
    broad = Counter(tuple(sorted(v["direct"])) for v in views)
    extra = {v for v, n in broad.items() if n >= 2 and
             any(set(v) == set(panel[m]) for m in ("kimi", "q27", "glm", "gemini"))}
    return choices, choices | extra


def options(i, choices, reverse):
    variants = sorted(choices, key=lambda v: api.digest(i + api.encoded(v)), reverse=reverse)
    return {chr(65 + n): list(v) for n, v in enumerate(variants)}


def plan():
    panel = facts.other_votes()
    rows = review.rows_and_priors()[4]
    table, links, sources = {}, {}, [Path(__file__), Path(facts.__file__), Path(join.__file__),
                                     PROMPT, RULES, OUT / "protocol.md", current.ACTIVE]
    for s in core.SPLITS:
        base = current.combine(s, None)
        links[s] = {}
        inputs = (*join.OPUS, objects.OUT, join.SECOND)
        sources.extend(path / s / "predictions.json" for path in (*inputs, join.OUT))
        a, b, c, obj, aux = (join.load(p, s, base) for p in inputs)
        for i, r in base.items():
            narrow, choices = proposals(r[DOM], (a[i], b[i], c[i]), obj[i], aux[i], panel[i])
            if len(choices) < 2:
                continue
            key = api.digest(api.encoded([i, sorted(choices)]))[:24]
            links[s][i] = dict(key=key, narrow=sorted(map(list, narrow)))
            for t in (0, 1):
                offer = options(i, choices, bool(t))
                msg = api.encoded(dict(target=rows[i], options=offer))
                job = key + "-" + str(t)
                check(job not in table or table[job] == (i, msg), "Hash collision")
                table[job] = (i, msg)
    ordered = dict(sorted(table.items()))
    freeze(OUT / "requests.json", dict(run_id=OUT.name, inputs=core.pathmap(sources), links=links,
        service=remote.NV, params=body("") | {"messages": []},
        jobs={k: dict(id=i, sha256=api.digest(m)) for k, (i, m) in ordered.items()}))
    return ordered, links


def decode(msg, response):
    check(response.get("model") == MODEL, "Different model")
    choice = response["choices"][0]
    if choice["message"].get("refusal") or choice.get("finish_reason") in ("refusal", "content_filter", "safety"):
        return "refused", {}
    if choice.get("finish_reason") != "stop":
        return "incomplete", {}
    raw = (choice["message"].get("content") or "").strip()
    case = json.loads(msg)
    try:
        parsed = json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", raw, flags=re.I),
                            object_pairs_hook=remote.unique)
        check(set(parsed) == {"choice", "basis", "strength"}, "Invalid fields")
        level = parsed["strength"]
        check(type(level) is int and level in (0, 1, 2), "Invalid confidence")
        return "ok", dict(labels=case["options"][parsed["choice"]], strength=level,
                          grounded=review.grounded(parsed["basis"], case["target"]))
    except (ValueError, KeyError, TypeError, IndexError):
        return "invalid", {}


def execute(pair):
    key, (_, msg) = pair
    path = OUT / "votes" / (key + ".json")
    if path.exists():
        check(json.loads(path.read_text())["sha256"] == api.digest(msg), "Different request")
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
            status, vote = decode(msg, res)
            usage = {k: (res.get("usage") or {}).get(k) for k in ("prompt_tokens", "completion_tokens", "cost")}
            attempts.append(dict(seconds=round(time.monotonic()-start, 2), **usage))
            freeze(path, dict(model=MODEL, sha256=api.digest(msg), status=status, vote=vote, attempts=attempts))
            print(key, status, attempts[-1]["seconds"], flush=True)
            return
        time.sleep(2**(t+1))
    raise RuntimeError("Transport failure in " + key)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument("--workers", type=int, default=4)
    args = p.parse_args()
    table, links = plan()
    print(len(table), {s: len(t) for s, t in links.items()})
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(execute, list(table.items())[:args.limit]))
