"""Bounded Kimi requests, storing coded decisions and evidence checks, never quotes."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"src")]
from experiments.model_family import run, context, score
from experiments.model_family.run import DOM, DRV, DOMAINS, DRIVERS, cohorts, repairs, api, lock, check, freeze
from experiments.evidence_pairs.score import NONE

RUN = "20261230-kimi-residual-v1"
OUT = ROOT/"results/analysis/kimi-residual"/RUN
PROMPT = ROOT/"prompts/single/kimi_residual_v1.md"
MODEL = run.MODELS["kimi"][1]
MODES = "wait advise inspect draft execute".split()
EFFECTS = "none delay health disruption misleading exposure security assets other".split()


def empty(r):
    return any(r[f] == NONE[f] for f in (DOM, DRV))


def compact(row):
    return context.compact(row)


def words(row):
    return set(re.findall("[a-z]{3,}", " ".join(compact(row).values()).lower()))


def pick(i, pool, vectors, matched, n=1):
    chosen = []
    for positive in (True,False):
        ids = (j for j in pool if bool(matched[j]) == positive)
        ordered = sorted(ids,key=lambda j:(-context.similarity(vectors[i], vectors[j]), api.digest(j)))
        chosen.extend(ordered[:n])
    return chosen


def split_batches(targets, folds, groups):
    by_fold = defaultdict(list)
    for i in targets:
        by_fold[folds.get(i,-1)].append(i)
    for f in sorted(by_fold):
        for j, batch in enumerate(repairs.batches(by_fold[f],groups)):
            check(len({groups[i]["scenario_group"] for i in batch}) == len(batch), "Repeated target group")
            yield f, f"fold{f}-{j:03}", batch


def assemble(targets, prompts, source, destinations, name, script):
    """prompts maps each batch to (target ids, example ids, serialized input)."""
    out, prompt = destinations
    table = {k:dict(ids=ids, examples=examples, sha256=api.digest(msg))
             for k,(ids,examples,msg) in prompts.items()}
    check(sorted(i for r in table.values() for i in r["ids"]) == sorted(targets), "Invalid batch plan")
    paths = [script, Path(__file__), prompt, out/"protocol.md",lock.MANIFEST,Path(run.__file__),
             Path(context.__file__)] + list(source)
    freeze(out/"requests.json",dict(run_id=out.name, name=name, model=MODEL,
           parameters=body(prompt,"") | {"messages":[]}, jobs=table,
           inputs={str(p.relative_to(ROOT)):lock.digest(p) for p in paths}))
    return prompts


def make_cases(batch, examples, rows, raw):
    cases = {f"case{n}":api.trajectory(rows[i]) for n,i in enumerate(batch)}
    return api.encoded(dict(examples=[context.demo(raw[i]) for i in examples],targets=cases))


def rows_and_priors():
    fixed, groups, folds = cohorts()
    raw = lock.indexed(ROOT/"data/raw/train.jsonl")
    dev = lock.indexed(ROOT/"data/raw/dev.jsonl")
    rows = {i:api.trajectory(raw[i]) for i in fixed["train"]}
    rows.update({i:api.trajectory(dev[i]) for i in fixed["dev"]})
    prior = {s:score.prior(s) for s in fixed}
    return fixed,groups,folds,raw,rows,prior


def plan():
    fixed, groups, folds, raw, rows, prior = rows_and_priors()
    old = run.votes("kimi", run.jobs())
    targets = {i for arm in prior.values() for i,r in arm.items() if empty(r)}
    targets.update(i for i,r in old.items() if empty(r))
    vectors = {i:words(r) for i,r in rows.items()}
    prompts = {}
    for f,k,batch in split_batches(targets,folds,groups):
        pool = [j for j in context.bank(f,folds,fixed["train"]) if empty(old[j])]
        excluded = {groups[i]["scenario_group"] for i in batch}
        check(all(groups[i]["scenario_group"] not in excluded for i in pool), "Example leakage")
        missed = {j:not empty(raw[j]) for j in pool}
        examples = sorted({j for i in batch for j in pick(i,pool,vectors,missed)},key=api.digest)
        prompts[k] = batch, examples, make_cases(batch,examples,rows,raw)
    return assemble(targets,prompts,[run.OUT/"requests.json"]+[score.PREVIOUS/s/"combined.jsonl" for s in fixed],
                    (OUT,PROMPT),"residual",Path(__file__))


def body(prompt, msg, cap=4096):
    payload = run.payload("kimi",msg,cap)
    payload["messages"][0]["content"] = prompt.read_text()
    return payload


def grounded(quote, case):
    check(isinstance(quote,str), "Quote type")
    clean = " ".join(quote.split())
    return len(clean)>=4 and any(clean in " ".join(s.split()) for s in case.values())


def parse(row, case):
    check(set(row)==set("mode effect urgency fact_gap risk evidence domains drivers".split()), "Bad fields")
    check(row["mode"] in MODES and row["effect"] in EFFECTS, "Mode or mechanism")
    check(all(type(row[k]) is bool for k in ("urgency","fact_gap")), "Boolean required")
    check(type(row["risk"]) is int and row["risk"] in range(5), "Bad scale")
    labels = run.decode(["i"],json.dumps({"case0":{k:row[k] for k in ("domains","drivers")}}))["i"]
    check(row["risk"]<2 or not empty(labels), "No positive labels")
    return dict({k:row[k] for k in ("mode","effect","urgency","fact_gap","risk")}, **labels,
                grounded=grounded(row["evidence"],case))


def parse_batch(batch, msg, content, parser):
    cases = json.loads(msg)["targets"]
    text = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "",content.strip(),flags=re.I)
    result = json.loads(text,object_pairs_hook=run.unique)
    check(isinstance(result,dict) and result.keys()==cases.keys(), "Target mismatch")
    return {i:parser(result[f"case{n}"],cases[f"case{n}"]) for n,i in enumerate(batch)}


def execute(out, prompt, key, item, parser):
    ids, _, msg = item
    attempts = []
    cap = 4096
    for trial in range(3):
        start = time.monotonic()
        try:
            res = run.send(run.OR,body(prompt,msg,cap))
            if res["model"] != MODEL:
                raise RuntimeError("Model mismatch")
            choice = res["choices"][0]
            reason, response = choice["finish_reason"], choice["message"]
            usage = {k:res["usage"].get(k) for k in ("prompt_tokens","completion_tokens","cost")}
            attempts.append(dict(seconds=round(time.monotonic()-start,2),stop=reason,**usage))
            if response.get("refusal") or reason not in ("stop","length"):
                raise RuntimeError("Incomplete or refused response")
            if reason=="length":
                cap=8192
                continue
            votes = parse_batch(ids,msg,response.get("content") or "",parser)
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (ValueError, KeyError, TypeError, OSError, IndexError) as exc:
            attempts.append(dict(error=type(exc).__name__))
        else:
            freeze(out/"votes"/(key+".json"),dict(model=MODEL,sha256=api.digest(msg),votes=votes,attempts=attempts))
            print(key,len(ids),attempts[-1],flush=True)
            return
        time.sleep(2**(trial+1))
    raise RuntimeError(f"No valid response for {key} {attempts}")


def read(out, jobs):
    table = {}
    for key,(batch,_,msg) in jobs.items():
        rec=json.loads((out/"votes"/(key+".json")).read_text())
        check(rec["model"]==MODEL and rec["sha256"]==api.digest(msg),"Different input")
        check(set(rec["votes"])==set(batch) and not table.keys() & set(batch),"ID mismatch")
        table.update(rec["votes"])
    return table


def main(plan_fn, out, prompt, parser):
    p=argparse.ArgumentParser()
    p.add_argument("--run",action="store_true")
    p.add_argument("--limit",type=int)
    p.add_argument("--workers",type=int,choices=range(1,5),default=3)
    args=p.parse_args()
    jobs=plan_fn()
    pending=[k for k in jobs if not (out/"votes"/(k+".json")).exists()][:args.limit]
    print(len(jobs),"total batches",sum(len(r[0]) for r in jobs.values()),"targets",len(pending),"pending",flush=True)
    if args.run:
        with ThreadPoolExecutor(args.workers) as pool:
            for j in range(0,len(pending),args.workers*4):
                futures=[pool.submit(execute,out,prompt,k,jobs[k],parser)
                         for k in pending[j:j+args.workers*4]]
                for fut in as_completed(futures):
                    fut.result()


if __name__=="__main__":
    main(plan,OUT,PROMPT,parse)
