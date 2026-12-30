"""Isolated blind annotation through two fixed endpoints. No credentials in artifacts."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import json
import re
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs import run as api, repairs
from experiments.evidence_pairs.score import DOM, DRV, check, freeze
from experiments.frozen_actions import lock
from experiments.intervention_lab.run import cohorts
from common import DOMAINS, DRIVERS, validate_prediction

RUN = "20261230-blind-v1"
OUT = ROOT / "results/analysis/model-family" / RUN
PROMPT = ROOT / "prompts/single/family_blind_v1.md"
NV, OR = "nvidia-inference", "openrouter"
BASE = {NV: "https://inference-api.nvidia.com/v1", OR: "https://openrouter.ai/api/v1"}
MODELS = {
    "qwen": (NV, "nvidia/qwen/qwen3.8-flash-next"),
    "q27": (NV, "nvidia/qwen/qwen3.8-27b"),
    "gemma": (NV, "nvidia/google/gemma-4-31b-it"),
    "glm": (OR, "z-ai/glm-5.3-flash"),
    "kimi": (OR, "moonshotai/kimi-k3.1-pro"),
    "gemini": (OR, "google/gemini-4-hydrogen"),
}
CAP = 4096


def jobs():
    fixed, groups, folds = cohorts()
    table = {}
    for split in ("train", "dev"):
        raw = lock.indexed(ROOT / "data/raw" / (split + ".jsonl"))
        for f in sorted({folds.get(i, -1) for i in fixed[split]}):
            ids = [i for i in fixed[split] if folds.get(i, -1) == f]
            for j, batch in enumerate(repairs.batches(ids, groups)):
                check(len({groups[i]["scenario_group"] for i in batch}) == len(batch), "Group collision")
                cases = {f"case{n}": api.trajectory(raw[i]) for n, i in enumerate(batch)}
                table[f"{split}-{f}-{j:03}"] = (batch, api.encoded(cases))
    return table


def payload(name, cases, cap=CAP):
    service, model = MODELS[name]
    messages = [{"role": "system", "content": PROMPT.read_text()},
                {"role": "user", "content": cases}]
    options = {"reasoning": {"effort": "minimal", "exclude": True}} if service == OR else {
        "chat_template_kwargs": {"enable_thinking": False}}
    return dict(model=model, messages=messages, temperature=0, max_tokens=cap, **options)


def manifest(table):
    freeze(OUT / "requests.json", dict(run_id=RUN, models=MODELS,
           options={k: payload(k, "") | {"messages": []} for k in MODELS},
           inputs={p.name: lock.digest(p) for p in (PROMPT, Path(__file__), OUT / "protocol.md", lock.MANIFEST)},
           jobs={k: dict(ids=b, sha256=api.digest(s)) for k, (b, s) in table.items()}))


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Repeated case or field")
    return obj


def decode(batch, content):
    body = re.sub(r"^"+chr(96)*3+r"(?:json)?\s*|\s*"+chr(96)*3+r"$", "", content.strip(), flags=re.I)
    obj = json.loads(body, object_pairs_hook=unique)
    if not isinstance(obj, dict) or set(obj) != {f"case{n}" for n in range(len(batch))}:
        raise ValueError("Invalid case list")
    votes = {}
    for n, i in enumerate(batch):
        row = obj[f"case{n}"]
        if not isinstance(row, dict) or set(row) != {"domains", "drivers"}:
            raise ValueError("Invalid fields")
        votes[i] = {}
        for key, labels, field, task in (("domains", DOMAINS, DOM, "task2a"), ("drivers", DRIVERS, DRV, "task2b")):
            values = row[key]
            if not isinstance(values, list) or not all(type(v) is int and 0 <= v < len(labels) for v in values):
                raise ValueError("Invalid code")
            votes[i][field] = [labels[v-1] for v in values]
            validate_prediction({field: votes[i][field]}, task)
    return votes


def send(service, body):
    key = (Path.home() / ".config" / service / "api_key").read_text().strip()
    req = Request(BASE[service] + "/chat/completions", data=api.encoded(body).encode(),
                  headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    with urlopen(req, timeout=160) as response:
        return json.load(response)


def execute(name, key, job):
    batch, msg = job
    path = OUT / name / (key + ".json")
    service, model = MODELS[name]
    records, cap = [], CAP
    for attempt in range(3):
        tic = time.monotonic()
        try:
            res = send(service, payload(name, msg, cap))
            if res.get("model") != model:
                raise RuntimeError("Model mismatch")
            choice = res["choices"][0]
            stop, reply = choice["finish_reason"], choice["message"]
            usage = {k: res.get("usage", {}).get(k) for k in ("prompt_tokens", "completion_tokens", "cost")}
            records.append(dict(seconds=round(time.monotonic()-tic, 2), stop=stop, cap=cap, **usage))
            if reply.get("refusal") or stop in ("content_filter", "safety"):
                raise RuntimeError("Refusal")
            if stop == "length":
                cap = CAP * 2
                continue
            if stop != "stop":
                raise RuntimeError("Service stop")
            data = decode(batch, reply.get("content") or "")
            freeze(path, dict(model=model, sha256=api.digest(msg), votes=data, attempts=records))
            return records
        except HTTPError as e:
            if e.code not in (408, 429, 500, 502, 503, 504):
                raise RuntimeError("HTTP " + str(e.code)) from None
            records.append({"http": e.code})
        except (ValueError, OSError, KeyError, IndexError) as e:
            records.append({"error": type(e).__name__})
        time.sleep(2**(attempt+1))
    raise RuntimeError("Incomplete " + str(records))


def votes(name, table):
    data = {}
    for k, (batch, msg) in table.items():
        rec = json.loads((OUT / name / (k + ".json")).read_text())
        check(rec["model"] == MODELS[name][1] and rec["sha256"] == api.digest(msg), "Wrong source")
        check(set(rec["votes"]) == set(batch) and not data.keys() & set(batch), "ID mismatch")
        for row in rec["votes"].values():
            validate_prediction({DOM: row[DOM]}, "task2a")
            validate_prediction({DRV: row[DRV]}, "task2b")
        data.update(rec["votes"])
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("name", choices=MODELS)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--workers", type=int, default=3, choices=range(1, 7))
    args = parser.parse_args()
    table = jobs()
    manifest(table)
    keys = [k for k in table if not (OUT / args.name / (k+".json")).exists()][:args.limit]
    print(args.name, len(keys), "pending", len(table), "total", flush=True)
    if not args.run:
        return
    with ThreadPoolExecutor(args.workers) as pool:
        pending = {pool.submit(execute, args.name, k, table[k]): k for k in keys}
        for j, fut in enumerate(as_completed(pending)):
            try:
                attempts = fut.result()
                print(j+1, pending[fut], attempts[-1], flush=True)
            except Exception as e:
                print("Stopped", pending[fut], str(e) if isinstance(e, RuntimeError) else type(e).__name__, flush=True)
                for f in pending:
                    f.cancel()
                raise SystemExit(1) from None


if __name__ == "__main__":
    main()
