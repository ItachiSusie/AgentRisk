"""Perturb batch composition and reverse demonstration order for every edited record."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
from experiments.kimi_residual import review, checks, analog, neighbors, isolate, combine, refine
from experiments.kimi_boundary import run as kb, score as boundary
from experiments.kimi_residual.review import DOM,DRV,api,check,freeze,lock,score
from experiments.model_family import run

RUN="20261230-kimi-repeat-v1"
OUT=review.OUT.parent/RUN
PROMPTS={"initial":review.PROMPT,"facts":checks.PROMPT,"analogy":neighbors.PROMPT,"rights":kb.PROMPT}


def changed(split):
    results=json.loads((isolate.OUT/split/"predictions.json").read_text())
    before,after=results["previous"],results["both"]
    edited={}
    for i,r in before.items():
        if any(set(r[k])!=set(after[i][k]) for k in (DOM,DRV)):
            edited[i]="health" if review.empty(r) else "boundary"
    return edited


def solo(msg,n,mode):
    data=json.loads(msg)
    key=f"case{n}"
    if mode=="rights":
        return api.encoded({"case0":data[key]})
    target=data["targets"][key]
    if mode=="analogy":
        target["references"]=[dict(ref,key=f"r{p}") for p,ref in enumerate(reversed(target["references"]))]
    if "examples" in data:
        data["examples"].reverse()
    data["targets"]={"case0":target}
    return api.encoded(data)


def plan():
    ids={s:changed(s) for s in lock.SPLITS}
    need={i:kind for x in ids.values() for i,kind in x.items()}
    check(all(need[i]==kind for x in ids.values() for i,kind in x.items()),"Different route")
    sources={"initial":review.plan(),"facts":checks.plan(),"analogy":analog.plan(),
             "rights":{k:(b,[],msg) for k,(b,msg) in kb.jobs().items()}}
    table={}
    manifest={}
    for mode,jobs in sources.items():
        for key,(batch,_,msg) in jobs.items():
            for n,i in enumerate(batch):
                kind="health" if mode in ("initial","facts") else "boundary"
                if need.get(i)!=kind:
                    continue
                text=solo(msg,n,mode)
                job_id=mode+"-"+api.digest(i)[:14]
                check(job_id not in table,"Duplicate job")
                table[job_id]=i,mode,text
                manifest[job_id]=dict(example_id=i,mode=mode,source=key,sha256=api.digest(text))
    check(len(table)==2*len(need),"Missing source cases")
    freeze(OUT/"requests.json", dict(run_id=RUN,changed=ids,jobs=manifest,model=review.MODEL,
           inputs={str(p.relative_to(ROOT)):lock.digest(p) for p in (
               *PROMPTS.values(),Path(__file__),OUT/"protocol.md",
               *(isolate.OUT/s/"predictions.json" for s in lock.SPLITS))}))
    return table


def parse(i,mode,msg,content):
    if mode=="rights":
        return kb.decode([i],content)[i]
    if mode=="analogy":
        return analog.decode([i],msg,content)[0][i]
    parser=review.parse if mode=="initial" else checks.parse
    return review.parse_batch([i],msg,content,parser)[i]


def execute(key,job):
    i,mode,msg=job
    path=OUT/"votes"/(key+".json")
    if path.exists():
        return
    logs=[]
    for trial in range(3):
        start=time.monotonic()
        try:
            res=run.send(run.OR,review.body(PROMPTS[mode],msg))
            reply=res["choices"][0]
            if res["model"]!=review.MODEL or reply["finish_reason"]!="stop" or reply["message"].get("refusal"):
                raise RuntimeError("Wrong model or incomplete response")
            usage={k:res["usage"].get(k) for k in ("prompt_tokens","completion_tokens","cost")}
            logs.append(dict(stop="stop",seconds=round(time.monotonic()-start,2),**usage))
            answer=parse(i,mode,msg,reply["message"].get("content") or "")
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):
                raise RuntimeError("HTTP "+str(exc.code)) from None
            logs.append(dict(http=exc.code))
        except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
            logs.append(dict(error=type(exc).__name__))
        else:
            freeze(path,dict(sha256=api.digest(msg),model=review.MODEL,votes={i:answer},attempts=logs))
            print(key,flush=True)
            return
        time.sleep(2**trial)
    raise RuntimeError("Invalid reply "+key)


def retained(old,kind,signals):
    if kind=="boundary":
        a,b=signals["rights"],signals["analogy"]
        bound=boundary.select("exclusive",old[DRV],a,None)
        by_example=refine.analogy(old,a,b)["candidate"][DRV]
        return {DOM:old[DOM],DRV:isolate.adjust(old[DRV],bound,by_example)}
    a,b=signals["initial"],signals["facts"]
    if a["risk"]>=2 and b["impact"] in ("minor","material"):
        return combine.health(old,a,b)
    return old


def evaluate(table):
    signals={}
    for key,(i,mode,msg) in table.items():
        rec=json.loads((OUT/"votes"/(key+".json")).read_text())
        check(rec["sha256"]==api.digest(msg) and rec["model"]==review.MODEL,"Invalid source")
        signals.setdefault(i,{})[mode]=rec["votes"][i]
    report={}
    for s in lock.SPLITS:
        prev=score.prior(s)
        both=json.loads((isolate.OUT/s/"predictions.json").read_text())["both"]
        report[s]={}
        for i,kind in changed(s).items():
            row=retained(prev[i],kind,signals[i])
            same=all(set(row[k])==set(both[i][k]) for k in (DOM,DRV))
            report[s][i]=dict(route=kind,retained=same)
    freeze(OUT/"retention.json",report)
    from experiments.kimi_residual.score import usage
    usage(sys.modules[__name__])


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--run",action="store_true")
    args=cli.parse_args()
    table=plan()
    print(len(table),"jobs",flush=True)
    if args.run:
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda k:execute(k,table[k]),table))
    evaluate(table)
