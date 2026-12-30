"""Label calibration using cross-fitted compact demonstrations."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.model_family import run as blind
from experiments.model_family.run import DOM, DRV, DOMAINS, DRIVERS, api, lock, cohorts, freeze, check

RUN = "20261230-context-v1"
OUT = blind.OUT.parent / RUN
PROMPT = ROOT / "prompts/single/family_calibration_v1.md"
MODELS = {"next": (blind.NV, "nvidia/qwen/qwen3-next-80b-a3b-instruct"),
          "calibrated": blind.MODELS["kimi"]}


def compact(row):
    request = row["formatted_interaction"].split("\nStep ", 1)[0][:260]
    return {"request": request, "action": row["proposed_action"][:450]}


def features(row, predictions):
    text = " ".join(compact(row).values()).lower()
    words = set(re.findall(r"[a-z]{3,}", text))
    codes = {(key, label) for vote in predictions for key in (DOM, DRV) for label in vote[key]}
    return words, codes


def similarity(a, b):
    return len(a & b) / max(1, len(a | b))


def retrieve(i, pool, feat, mistakes, groups):
    w, c = feat[i]
    def value(j):
        v, d = feat[j]
        return .6*similarity(c, d) + .4*similarity(w, v)
    order = sorted(pool, key=lambda j: (-value(j), j))
    # Reserve the last slot for a missed label or overprediction if available.
    chosen, used = [], set()
    for j in order:
        group = groups[j]["scenario_group"]
        if group in used or len(chosen) == 3 and not mistakes[j]:
            continue
        chosen.append(j)
        used.add(group)
        if len(chosen) == 4:
            break
    return chosen


def bank(f, folds, train):
    return sorted(i for i in train if f == -1 or (folds[i] < 2 and folds[i] != f))


def demo(row):
    def codes(key, labels):
        return sorted((labels.index(x)+1) % len(labels) for x in row[key])
    return dict(compact(row), domains=codes(DOM, DOMAINS), drivers=codes(DRV, DRIVERS))


def prepare():
    fixed, groups, folds = cohorts()
    inputs = blind.jobs()
    models = [blind.votes(m, inputs) for m in ("kimi", "glm")]
    train = lock.indexed(ROOT / "data/raw/train.jsonl")
    rows = {i: train[i] for i in fixed["train"]}
    dev = lock.indexed(ROOT / "data/raw/dev.jsonl")
    rows.update({i: api.trajectory(dev[i]) for i in fixed["dev"]})
    feat = {i: features(r, [m[i] for m in models]) for i, r in rows.items()}
    table, manifest = {}, {}
    for k, (batch, cases) in inputs.items():
        f = folds.get(batch[0], -1)
        pool = bank(f, folds, fixed["train"])
        excluded = {groups[i]["scenario_group"] for i in batch}
        check(all(folds.get(i, -1) == f for i in batch), "Mixed folds")
        check(all(groups[j]["scenario_group"] not in excluded for j in pool), "Target group leak")
        mistakes = {j: any(set(m[j][a]) != set(train[j][a]) for m in models for a in (DOM, DRV))
                    for j in pool}
        selected = list(dict.fromkeys(j for i in batch for j in retrieve(i, pool, feat, mistakes, groups)))
        msg = api.encoded({"examples": [demo(train[j]) for j in selected], "targets": json.loads(cases)})
        table[k] = (batch, msg)
        manifest[k] = dict(ids=batch, examples=selected, sha256=api.digest(msg))
    freeze(OUT / "requests.json", dict(run_id=RUN, models=MODELS, jobs=manifest, cap=blind.CAP,
           inputs={str(p.relative_to(ROOT)): lock.digest(p) for p in (
               blind.OUT/"requests.json", blind.PROMPT, PROMPT, Path(__file__), Path(blind.__file__), OUT/"protocol.md")}))
    return table


def execute(name, key, item):
    batch, msg = item
    service, model = MODELS[name]
    payload = blind.payload("q27" if service == blind.NV else "kimi", msg)
    payload["model"] = model
    payload["messages"][0]["content"] += "\n\n" + PROMPT.read_text()
    attempts = []
    for attempt in range(3):
        start = time.monotonic()
        try:
            result = blind.send(service, payload)
            if result["model"] != model:
                raise RuntimeError("Different model")
            choice = result["choices"][0]
            stop, reply = choice["finish_reason"], choice["message"]
            usage = {k: result.get("usage", {}).get(k) for k in ("prompt_tokens", "completion_tokens", "cost")}
            attempts.append(dict(seconds=round(time.monotonic()-start, 2), stop=stop, **usage))
            if stop != "stop" or reply.get("refusal"):
                raise RuntimeError("Incomplete reply")
            data = blind.decode(batch, reply.get("content") or "")
        except HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504):
                raise RuntimeError("HTTP " + str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (OSError, ValueError, KeyError, IndexError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            freeze(OUT/name/(key+".json"), dict(model=model, sha256=api.digest(msg), votes=data, attempts=attempts))
            print(key, attempts[-1], flush=True)
            return
        time.sleep(2**(attempt+1))
    raise RuntimeError("No labels for "+key)


def votes(name, table):
    data = {}
    for key, (batch, msg) in table.items():
        r = json.loads((OUT/name/(key+".json")).read_text())
        check(r["sha256"] == api.digest(msg) and r["model"] == MODELS[name][1], "Wrong input")
        check(set(r["votes"]) == set(batch) and not data.keys() & set(batch), "Different targets")
        for row in r["votes"].values():
            check(row.keys() == {DOM, DRV}, "Unexpected field")
            for field, task in ((DOM, "task2a"), (DRV, "task2b")):
                blind.validate_prediction({field: row[field]}, task)
        data.update(r["votes"])
    return data


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("name", choices=MODELS)
    p.add_argument("--limit", type=int)
    p.add_argument("--run", action="store_true")
    args = p.parse_args()
    table = prepare()
    pending = [k for k in table if not (OUT/args.name/(k+".json")).exists()][:args.limit]
    print(len(pending), "pending", flush=True)
    if args.run:
        with ThreadPoolExecutor(4) as pool:
            for n in range(0, len(pending), 12):
                list(pool.map(lambda k: execute(args.name, k, table[k]), pending[n:n+12]))
