"""Repeat the blind protocol on the same Qwen3 Next used for the context test."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import sys
import argparse
import time
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.model_family import context, run, repair, score
from experiments.model_family.run import api, check, freeze, lock
from experiments.frozen_actions import compare

RUN = "20261230-next-control-v1"
OUT = run.OUT.parent / RUN
SERVICE, MODEL = context.MODELS["next"]


def body(msg, remind=False):
    result = run.payload("q27", msg)
    result["model"] = MODEL
    if remind:
        result["messages"][0]["content"] += "\n\n" + repair.FORMAT.read_text()
    return result


def execute(key, item):
    batch, msg = item
    logs, remind = [], False
    for _ in range(3):
        try:
            response = run.send(SERVICE, body(msg, remind))
            choice = response["choices"][0]
            if response["model"] != MODEL or choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
                raise RuntimeError("Model or completion failure")
            logs.append(dict(reminder=remind, **{k:response["usage"].get(k)
                                                for k in ("prompt_tokens","completion_tokens","cost")}))
            data = run.decode(batch, choice["message"].get("content") or "")
        except HTTPError as e:
            if e.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(e.code)) from None
            time.sleep(3)
        except (OSError, KeyError, IndexError):
            time.sleep(2)
        except ValueError:
            if remind:
                raise RuntimeError("Malformed reply") from None
            remind = True
        else:
            freeze(OUT/"next"/(key+".json"), dict(sha256=api.digest(msg), model=MODEL, votes=data, attempts=logs))
            print(key, len(logs), flush=True)
            return
    raise RuntimeError("No response for "+key)


def evaluate(table):
    data = {}
    for key, (batch, msg) in table.items():
        result = json.loads((OUT/"next"/(key+".json")).read_text())
        check(result["model"] == MODEL and result["sha256"] == api.digest(msg), "Wrong input")
        check(set(batch)==result["votes"].keys() and not set(batch) & data.keys(), "Wrong IDs")
        data.update(result["votes"])
    calibrated = context.votes("next",context.prepare())
    trials = {}
    for s in lock.SPLITS:
        orig = score.prior(s)
        trials[s] = dict(any=compare.baseline(s),previous=orig,blind={i:data[i] for i in orig},
                         context={i:calibrated[i] for i in orig})
    score.evaluate(OUT,"next-control",trials,[OUT/"requests.json", context.OUT/"requests.json"])


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run",action="store_true")
    p.add_argument("--score",action="store_true")
    args = p.parse_args()
    table = run.jobs()
    run.manifest(table)
    freeze(OUT/"requests.json",dict(model=MODEL,run_id=RUN,
           files={str(p.relative_to(ROOT)):lock.digest(p) for p in (
               Path(__file__),OUT/"protocol.md",run.OUT/"requests.json",repair.FORMAT)},
           hashes={k:api.digest(api.encoded(body(s))) for k,(b,s) in table.items()}))
    if args.run:
        pending = [k for k in table if not (OUT/"next"/(k+".json")).exists()]
        with ThreadPoolExecutor(4) as pool:
            for n in range(0,len(pending),16):
                list(pool.map(lambda k:execute(k,table[k]), pending[n:n+16]))
    if args.score:
        evaluate(table)
