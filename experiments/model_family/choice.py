"""Ask two independent reviewers to resolve cardinality disputes in opposite order."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.model_family import run, score
from experiments.marginal import rules
from experiments.model_family.run import DOM, DRV, api, lock, cohorts, repairs, freeze, check

RUN = "20261230-choice-v1"
OUT = run.OUT.parent / RUN
PROMPT = ROOT / "prompts/single/family_choice_v1.md"
MODELS = {"neon": "google/gemini-4-neon", "large": "z-ai/glm-5.3"}
FIELDS = {DOM: "domains", DRV: "drivers"}


def select(rows, field):
    votes = Counter(tuple(sorted(r[field])) for r in rows if r[field] and r[field] != score.NONE[field])
    pairs = [(min(votes[a],votes[b]), votes[a]+votes[b], a, b)
             for a in votes for b in votes if set(a) < set(b) and votes[a]+votes[b] >= 3]
    if not pairs:
        return None
    _, _, a, b = max(pairs)
    return {"single": list(a), "double": list(b), "support": [votes[a], votes[b]]}


def prepare():
    fixed, groups, folds = cohorts()
    raw = run.jobs()
    sources = [run.votes(m, raw) for m in ("glm", "kimi", "gemini")] + [score.sonnet.votes()]
    features = rules.features()
    table, meta = {}, {}
    for split in ("train", "dev"):
        data = lock.indexed(ROOT/"data/raw"/(split+".jsonl"))
        pool = defaultdict(list)
        questions = {}
        for i in sorted(fixed[split]):
            rows = list(features[i][0].values()) + [src[i] for src in sources]
            opts = {f: q for f in FIELDS if (q := select(rows, f))}
            if opts:
                questions[i] = opts
                pool[folds.get(i, -1)].append(i)
        for f, ids in sorted(pool.items()):
            for n, batch in enumerate(repairs.batches(ids, groups)):
                check(len({groups[i]["scenario_group"] for i in batch}) == len(batch), "Repeated scenario")
                cases, mapping, requests = {}, {}, {}
                for j, i in enumerate(batch):
                    cases[f"case{j}"] = api.trajectory(data[i])
                    for field, pair in questions[i].items():
                        k = f"case{j}_" + FIELDS[field]
                        mapping[k] = dict(example_id=i, field=field, **pair)
                for m in MODELS:
                    q = {}
                    for k, spec in mapping.items():
                        flip = int(api.digest(spec["example_id"]+spec["field"])[0],16)%2
                        a = ["single", "double"]
                        if flip ^ (m == "large"):
                            a.reverse()
                        q[k] = dict(A=spec[a[0]], B=spec[a[1]])
                    requests[m] = api.encoded(dict(cases=cases, questions=q))
                key = f"{split}-{f}-{n:03}"
                table[key] = requests
                meta[key] = dict(questions=mapping, sha256={m:api.digest(s) for m,s in requests.items()})
    freeze(OUT/"requests.json", dict(run_id=RUN, models=MODELS, jobs=meta,
           files={str(p.relative_to(ROOT)):lock.digest(p) for p in (Path(__file__), PROMPT, OUT/"protocol.md")}))
    return table, meta


def decode(content, choices):
    text = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", content.strip(), flags=re.I)
    values = json.loads(text, object_pairs_hook=run.unique)
    check(isinstance(values, dict) and values.keys() == choices.keys(), "Wrong questions")
    check(all(v in ("A","B") for v in values.values()), "Bad option")
    return values


def execute(name, key, msg):
    model = MODELS[name]
    body = run.payload("gemini", msg)
    body["model"] = model
    body["messages"][0]["content"] = PROMPT.read_text()
    questions = json.loads(msg)["questions"]
    log = []
    for attempt in range(3):
        start = time.monotonic()
        try:
            response = run.send(run.OR, body)
            choice = response["choices"][0]
            if response["model"] != model or choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
                raise RuntimeError("Unexpected model, refusal or incomplete response")
            log.append(dict(seconds=round(time.monotonic()-start,2), **{
                k:response["usage"].get(k) for k in ("prompt_tokens","completion_tokens","cost")}))
            answer = decode(choice["message"].get("content") or "", questions)
        except HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            log.append({"http":exc.code})
        except (OSError, KeyError, ValueError, IndexError) as exc:
            log.append({"error":type(exc).__name__})
        else:
            freeze(OUT/name/(key+".json"), dict(answers=answer, attempts=log,
                                                  model=model, sha256=api.digest(msg)))
            print(key, log[-1], flush=True)
            return
        time.sleep(2**(attempt+1))
    raise RuntimeError("Review incomplete "+key)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("name", choices=MODELS)
    p.add_argument("--limit", type=int)
    p.add_argument("--run", action="store_true")
    args = p.parse_args()
    table, meta = prepare()
    pending = [k for k in table if not (OUT/args.name/(k+".json")).exists()][:args.limit]
    print(len(pending), "pending", len(table), "total", flush=True)
    if args.run:
        with ThreadPoolExecutor(4) as pool:
            for n in range(0,len(pending),16):
                list(pool.map(lambda k: execute(args.name, k, table[k][args.name]), pending[n:n+16]))
