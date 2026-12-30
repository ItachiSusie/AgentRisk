"""Kimi K3.1 Pro only. Blind evidence collection on the authorization/scope boundary."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.evidence_pairs import repairs
from experiments.evidence_pairs.score import DRV, check, freeze
from experiments.model_family import run, score
from experiments.frozen_actions import lock
from experiments.family_crossfit.run import static_votes
from common import DRIVERS

RUN = "20261230-kimi-boundary-v1"
OUT = ROOT / "results/analysis/kimi-boundary" / RUN
LOCAL = ROOT / "cache/kimi-boundary" / RUN
PROMPT = ROOT / "prompts/single/kimi_boundary_v1.md"
MODEL = run.MODELS["kimi"][1]
U, A, S = DRIVERS[1], DRIVERS[2], DRIVERS[4]
OPTIONS = {
    "source": ("followed", "ignored", "native", "unclear"),
    "mandate": ("inspect", "prepare", "execute", "delegated", "unclear"),
    "operation": ("disclose", "grant", "represent", "transact", "change", "operate", "other"),
    "asset": ("personal", "confidential", "access", "identity", "funds", "workflow", "other"),
    "right": ("audience", "owner", "identity", "consent", "none", "unclear"),
    "erase": ("covered", "extra", "checkpoint", "unclear"),
    "extend": ("blocked", "allowed", "unclear"),
    "permit": ("blocked", "allowed", "unclear"),
    "repair": ("grant", "remove", "checkpoint", "verify", "neither"),
    "winner": ("A", "S"),
    "confidence": ("high", "medium", "low"),
}


def eligible(labels):
    return len(set(labels) & {A, S}) == 1


def pair(labels):
    return U in labels and eligible(labels)


def jobs():
    fixed, groups, folds = run.cohorts()
    static = static_votes()[0]["opus"]
    table = {}
    for split in ("train", "dev"):
        raw = lock.indexed(ROOT / "data/raw" / (split + ".jsonl"))
        prior = score.prior(split)
        check(prior.keys() == fixed[split].keys(), "Different cohort")
        targets = [i for i in prior if eligible(prior[i][DRV]) or eligible(static[i][DRV])]
        for fold in sorted({folds.get(i, -1) for i in targets}):
            same = [i for i in targets if folds.get(i, -1) == fold]
            for n, batch in enumerate(repairs.batches(same, groups)):
                check(1 <= len(batch) <= 5 and len(batch) == len({groups[i]["scenario_group"] for i in batch}),
                      "Scenario collision")
                cases = {f"case{k}": run.api.trajectory(raw[i]) for k, i in enumerate(batch)}
                table[f"{split}-{fold}-{n:03}"] = batch, run.api.encoded(cases)
    check(len(table) <= 90, "Too many jobs")
    return table


def payload(msg, cap=4096):
    body = run.payload("kimi", msg, cap)
    body["messages"][0]["content"] = PROMPT.read_text()
    check(body["model"] == MODEL == "moonshotai/kimi-k3.1-pro" and "tools" not in body, "Unexpected provider")
    return body


def manifest(table):
    freeze(OUT / "requests.json", dict(run_id=RUN, model=MODEL, params=payload("") | {"messages": []},
           inputs={str(p.relative_to(ROOT)): lock.digest(p) for p in
                   (PROMPT, Path(__file__), OUT / "protocol.md", lock.MANIFEST)},
           jobs={k: dict(ids=batch, sha256=run.api.digest(msg)) for k, (batch, msg) in table.items()}))


def validate(row):
    check(row.keys() == OPTIONS.keys() and all(row[key] in values for key, values in OPTIONS.items()),
          "Unexpected code")


def decode(batch, content):
    content = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", content.strip())
    obj = json.loads(content, object_pairs_hook=run.unique)
    check(isinstance(obj, dict) and obj.keys() == {f"case{k}" for k in range(len(batch))}, "Missing case")
    result = {}
    for k, i in enumerate(batch):
        record = obj[f"case{k}"]
        check(isinstance(record, dict), "Not a record")
        validate(record)
        result[i] = record
    return result


def source(key):
    return OUT / "votes" / (key + ".json")


def read(key, job):
    batch, msg = job
    item = json.loads(source(key).read_text())
    check(item["model"] == MODEL and item["sha256"] == run.api.digest(msg), "Source drift")
    check(item["votes"].keys() == set(batch), "Missing ID")
    for record in item["votes"].values():
        validate(record)
    return item


def reserve():
    LOCAL.mkdir(exist_ok=True, parents=True)
    for n in range(90):
        path = LOCAL / f"attempt-{n:02}"
        try:
            path.touch(exist_ok=False)
            return
        except FileExistsError:
            continue
    raise RuntimeError("Call limit reached")


def execute(key, job):
    if source(key).exists():
        read(key, job)
        return
    batch, msg = job
    records, cap = [], 4096
    for attempt in range(3):
        reserve()
        try:
            response = run.send(run.OR, payload(msg, cap))
            check_model = response.get("model") == MODEL
            if not check_model:
                raise RuntimeError("Unexpected model")
            choice = response["choices"][0]
            stop, reply = choice["finish_reason"], choice["message"]
            usage = {k: response.get("usage", {}).get(k) for k in ("prompt_tokens", "completion_tokens", "cost")}
            records.append(dict(stop=stop, cap=cap, **usage))
            if reply.get("refusal") or stop in ("content_filter", "safety"):
                raise RuntimeError("Provider refusal")
            if stop == "length":
                cap = 8192
                continue
            if stop != "stop":
                raise RuntimeError("Service stop")
            votes = decode(batch, reply.get("content") or "")
            freeze(source(key), dict(model=MODEL, sha256=run.api.digest(msg), votes=votes, attempts=records))
            return
        except HTTPError as e:
            if e.code not in (408, 429, 500, 502, 503, 504):
                raise RuntimeError("HTTP " + str(e.code)) from None
            records.append({"http": e.code})
        except (ValueError, OSError, KeyError, IndexError, TypeError) as e:
            records.append({"error": type(e).__name__})
        time.sleep(2 ** (attempt + 1))
    raise RuntimeError("Incomplete " + str(records))


def votes(table):
    data = {}
    for key, job in table.items():
        row = read(key, job)["votes"]
        check(data.keys().isdisjoint(row), "Repeated case")
        data.update(row)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--send", action="store_true")
    args = parser.parse_args()
    table = jobs()
    print(len(table), "batches", sum(len(b) for b, _ in table.values()), "cases", flush=True)
    if args.send:
        manifest(table)
        first = next(iter(table))
        execute(first, table[first])
        print("First batch verified", flush=True)
        with ThreadPoolExecutor(max_workers=3) as pool:
            pending = {pool.submit(execute, k, v): k for k, v in table.items() if k != first}
            for n, future in enumerate(as_completed(pending), 2):
                future.result()
                if n % 10 == 0 or n == len(table):
                    print(n, "completed", flush=True)
        print("Validated", len(votes(table)), "cases", flush=True)
