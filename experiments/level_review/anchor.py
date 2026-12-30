"""Targeted ordinal comparisons with group-isolated, matched historical anchors."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError

from . import collect
from .collect import api, core, remote, review, ROOT, check, freeze
from experiments.domain_review import nvopus

OUT = collect.OUT.parent / "20261230-level-anchor-v1"
PROMPT = ROOT / "prompts/single/task1/level_anchor_v1.md"
MODELS = {"nv56": (remote.NV, nvopus.MODEL), "kimi": collect.MODELS["kimi"]}


def levels(x):
    return [x[k] for k in ("opus", "haiku", "astra")] + [x[k][core.LEV] for k in ("impact","mandate") if x[k]]


def summary(row):
    src = row["formatted_interaction"]
    first = src.split("\nStep ",1)[0][:260]
    return dict(request=first, recent=src[-380:] if len(src)>len(first) else "",
                action=row["proposed_action"][:540])


def features(x, row):
    words = set(re.findall("[a-z]{3,}", " ".join(summary(row).values()).lower()))
    codes = set(x["domains"] + x["deepseek"])
    return words, codes, set(x["drivers"])


def pick(i, pool, feats, groups, labels, disputed):
    match = review.context.similarity
    def similarity(j):
        x,y = feats[i], feats[j]
        return sum(w * match(a,b) for w,a,b in zip((.40,.48,.12),x,y))
    ranked = sorted(pool, key=lambda j: (-similarity(j),api.digest(j)))
    blocked = {groups[i]["scenario_group"]}
    result = []
    for level in (3,4):
        for disagreement in (True,False):
            valid = [j for j in ranked if labels[j]==level and groups[j]["scenario_group"] not in blocked]
            check(valid,"Not enough references")
            nearest = next((j for j in valid if disputed[j]==disagreement),valid[0])
            result.append(nearest)
            blocked.add(groups[nearest]["scenario_group"])
    return sorted(result,key=lambda j:api.digest(i+" "+j))


def plan():
    fixed,groups,folds,raw,rows,_ = review.rows_and_priors()
    x = core.static()
    targets = {i for i in x if set(levels(x[i])) & {3,4}}
    ftrs = {i: features(x[i], row) for i,row in rows.items()}
    disputed = {i: len(set(levels(r)))>1 for i,r in x.items()}
    table,refs = {},{}
    for f,k,batch in review.split_batches(targets,folds,groups):
        pool = review.context.bank(f, folds, fixed["train"])
        excluded = {groups[i]["scenario_group"] for i in batch}
        check(all(groups[j]["scenario_group"] not in excluded for j in pool), "Reference leak")
        gold = {j:raw[j][core.LEV] for j in pool}
        for offset in range(0,len(batch),3):
            ids = batch[offset:offset+3]
            cases = {}
            for n,i in enumerate(ids):
                chosen = pick(i, pool, ftrs, groups, gold, disputed)
                refs[i] = chosen
                anchors = [dict(summary(raw[j]), level=gold[j]) for j in chosen]
                cases[f"case{n}"] = dict(target=rows[i], references=anchors)
            table[f"{k}-{offset}"] = ids, api.encoded(cases)
    freeze(OUT / "requests.json", dict(run_id=OUT.name, models=MODELS,
           jobs={k:dict(ids=b,sha256=api.digest(m)) for k,(b,m) in table.items()}, references=refs,
           files=core.prior.pathmap([Path(__file__),Path(collect.__file__),Path(review.context.__file__),
                       PROMPT,core.MANIFEST,OUT/"protocol.md"])))
    return table


def validate(x):
    check(x.keys()=={"side","strength","inside","match","grounded","anchor"}, "Unexpected fields")
    for k, allowed in (("side",(3,4)),("match",range(4)),("strength",(1,2,3)),("anchor",(3,4))):
        check(type(x[k]) is int and x[k] in allowed, "Bad answer")
    check(type(x["inside"]) is bool and type(x["grounded"]) is bool, "Invalid flags")


def decode(batch,msg,text):
    cases = json.loads(msg)
    obj = json.loads(re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",text.strip(),flags=re.I),
                     object_pairs_hook=remote.unique)
    check(isinstance(obj,dict) and cases.keys() == obj.keys(), "Case mismatch")
    votes = {}
    for n,i in enumerate(batch):
        k = f"case{n}"
        x = obj[k]
        check(type(x) is dict and "anchor" not in x and "grounded" not in x, "Unexpected label")
        x["grounded"] = review.grounded(x.pop("basis"),cases[k]["target"])
        x["anchor"] = cases[k]["references"][x["match"]]["level"]
        validate(x)
        votes[i] = x
    return votes


def execute(name, key, job):
    ids, msg = job
    dest = OUT/name/"votes"/(key+".json")
    service, model = MODELS[name]
    if dest.exists():
        check(json.loads(dest.read_text())["sha256"]==api.digest(msg), "Different request")
        return
    req = collect.body("kimi" if name=="kimi" else "nv", msg, PROMPT)
    req["model"] = model
    attempts = []
    for t in range(4):
        start = time.monotonic()
        try:
            res = remote.send(service,req)
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (TimeoutError, OSError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            status,votes = collect.classify(model,ids,msg,res,decode)
            usage = {k:(res.get("usage") or {}).get(k) for k in ("prompt_tokens","completion_tokens","cost")}
            attempts.append(dict(seconds=round(time.monotonic()-start,2),**usage))
            freeze(dest, dict(model=model, sha256=api.digest(msg), status=status, votes=votes, attempts=attempts))
            print(name,key,status,len(votes),attempts[-1]["seconds"],flush=True)
            return
        time.sleep(2**(t+1))
    raise RuntimeError("Transport failure in "+key)


def read(name, jobs):
    votes, statuses = {}, {}
    counts = defaultdict(int)
    for k,(ids,msg) in jobs.items():
        obj = json.loads((OUT/name/"votes"/(k+".json")).read_text())
        check(obj["model"]==MODELS[name][1] and obj["sha256"]==api.digest(msg), "Source mismatch")
        check(obj["status"] in ("ok","refused","invalid","incomplete") and
              obj["votes"].keys() == (set(ids) if obj["status"]=="ok" else set()), "Invalid batch")
        check(not statuses.keys() & set(ids), "Repeated target")
        for v in obj["votes"].values():
            validate(v)
        statuses.update(dict.fromkeys(ids, obj["status"]))
        votes.update(obj["votes"])
        for key in ("prompt_tokens","completion_tokens"):
            counts[key] += obj["attempts"][-1][key] or 0
    freeze(OUT/name/"coverage.json",dict(n=len(statuses), valid=len(votes), batches=len(jobs),
                                        statuses=statuses, usage=counts))
    return votes


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--model", choices=MODELS, required=True)
    p.add_argument("--run", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument("--workers", type=int, default=3)
    args = p.parse_args()
    jobs = plan()
    print("batches",len(jobs))
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda item: execute(args.model, *item), list(jobs.items())[:args.limit]))
    if args.limit is None:
        print("valid",len(read(args.model,jobs)))
