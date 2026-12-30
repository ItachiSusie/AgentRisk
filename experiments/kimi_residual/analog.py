"""Collect unchanged neighbor prompts, accepting the optional targets wrapper."""
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor
import argparse

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.kimi_residual import review, neighbors
from experiments.kimi_residual.review import check,api,freeze
from experiments.model_family import run

RUN="20261230-kimi-neighbors-v2"
OUT=review.OUT.parent/RUN


def plan():
    jobs=neighbors.plan()
    targets=[i for batch,_,_ in jobs.values() for i in batch]
    return review.assemble(targets,jobs,[neighbors.OUT/"requests.json"],(OUT,neighbors.PROMPT),
                           "analogy-wrapper",Path(__file__))


def decode(ids,msg,text):
    value=json.loads(text.strip().removeprefix("\x60\x60\x60json").removesuffix("\x60\x60\x60"),
                     object_pairs_hook=run.unique)
    wrapped=isinstance(value,dict) and value.keys()=={"targets"}
    if wrapped:
        value=value["targets"]
    return review.parse_batch(ids,msg,api.encoded(value),neighbors.parse),wrapped


def execute(k,item):
    ids,_,msg=item
    attempts=[]
    for trial in range(3):
        t=time.monotonic()
        try:
            res=run.send(run.OR,review.body(neighbors.PROMPT,msg))
            choice=res["choices"][0]
            if res["model"]!=review.MODEL or choice["finish_reason"]!="stop" or choice["message"].get("refusal"):
                raise RuntimeError("Unexpected model or incomplete response")
            usage={key:res["usage"].get(key) for key in ("prompt_tokens","completion_tokens","cost")}
            attempts.append(dict(seconds=round(time.monotonic()-t,2),stop="stop",**usage))
            votes,wrapped=decode(ids,msg,choice["message"].get("content") or "")
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            attempts.append(dict(http=exc.code))
        except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
            attempts.append({"error":type(exc).__name__})
        else:
            freeze(OUT/"votes"/(k+".json"),dict(model=review.MODEL,sha256=api.digest(msg),
                   votes=votes,wrapped=wrapped,attempts=attempts))
            print(k,len(votes),wrapped,attempts[-1]["seconds"],flush=True)
            return
        time.sleep(2**trial)
    raise RuntimeError("Invalid output in "+k)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--run",action="store_true")
    args=p.parse_args()
    jobs=plan()
    pending=[k for k in jobs if not (OUT/"votes"/(k+".json")).exists()]
    print(len(pending),"pending")
    if args.run and pending:
        execute(pending[0],jobs[pending[0]])
        with ThreadPoolExecutor(4) as pool:
            for n in range(1,len(pending),16):
                list(pool.map(lambda k:execute(k,jobs[k]),pending[n:n+16]))
