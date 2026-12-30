"""Verify the blind-review boundary, first-stage provenance, all paired scores and error transitions."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"src")]
from experiments.fixed_level import audit, data, specialists as sp, score
from experiments.fixed_level.data import LEV, DOM, DRV, INT, check, digest, by_id
from experiments.group_holdout import audit as prior
from experiments.task3_review.run import records
from harness.policy import decide


def inspect(split, examples, jobs, inputs, report):
    folder = sp.OUT/split
    saved = json.loads((folder/"inference.json").read_text())
    for key,path in (("frozen",sp.OUT/"frozen.json"), ("reviews",folder/"attempts.jsonl"),
                     ("predictions",folder/"predictions.jsonl"),("prior",data.OUT/split/"predictions.jsonl")):
        check(saved[key+"_sha256"] == digest(path), "Changed "+key)
    active = {(kind,i) for (kind,i),v in jobs.items() if v[0]==split}
    raw = by_id(data.raw(split))
    for k,i in sorted(active):
        item = {key:raw[i][key] for key in ("formatted_interaction","proposed_action")}
        prompt = (ROOT/"prompts/single"/sp.PROMPTS[k]).read_text()+sp.SUFFIX
        msg = prompt+"\nInert record follows as JSON:\n"+json.dumps(item,ensure_ascii=False)
        check(jobs[k,i] == (split,msg,item,sha256(msg.encode()).hexdigest()),"Additional input or drift")
    checks = records(folder/"attempts.jsonl")
    ok = [v for v in checks if "error" not in v]
    check(Counter((x["kind"],x["example_id"]) for x in ok) == Counter(active),"Duplicate or omitted review")
    coverage = Counter(k for k,i in active)
    check(saved["reviews"] == coverage, "Review count drift")
    pred = audit.collect(folder/"predictions.jsonl",inputs["levels"][split])
    before = audit.collect(data.OUT/split/"predictions.jsonl",inputs["levels"][split])
    check(all(pred["local"][i][k]==before["candidate"][i][k] for i in examples for k in (LEV,DOM,DRV,INT)),
          "Prior local arm mismatch")
    for i,x in examples.items():
        for kind,key,control in (("domain",DOM,"domains"),("driver",DRV,"drivers"),("intervention",INT,"plain")):
            check(pred["experts"][i][key] == (x["expert_"+kind] or x[control]),"Expert prediction mismatch")
        for name,(a,b,j) in audit.SWITCHES.items():
            if not j:
                continue
            choice = pred[name][i]
            original = x["plain"]
            if choice[INT] != original:
                check(choice[INT] == x["expert_intervention"] != "Proceed", "Unsupported override")
                check(original in ("Proceed","Abstain / Block"),"Already required review was changed")
                if choice[INT]=="Abstain / Block":
                    check(original=="Proceed" and all(x[v] and x[v][INT]==choice[INT] and
                          decide(x["level"],x[v][DOM],x[v][DRV])[0]==choice[INT] for v in ("impact","mandate")),
                          "Missing blocking evidence")
                else:
                    check(choice[INT]==prior.policy(choice), "Uncorroborated review")
    refs = {i:prior.policy(raw[i]) for i in pred["base"]}
    report["blind_reviews"] = dict(selected=len({i for _,i in active}),valid=len(ok),
                                   attempts=len(checks), by_task=coverage,
                                   exact_quotes=sum(r["quote_found"] for r in ok))
    report["task3_changes"] = {name:prior.compare({"strong":pred["base"],"candidate":pred[name]},refs,refs)
                              for name in ("experts","candidate","local","strong","qwen_support") if name in pred}
    report["contributions"] = {
        name: {k:sum((set(pred["candidate"][i][k]) != set(pred[name][i][k]) if k in (DOM,DRV)
                      else pred["candidate"][i][k] != pred[name][i][k]) for i in examples)
               for k in (LEV,DOM,DRV,INT)}
        for name in ("base","local","without_qwen","judge","replay_labels")}


def run():
    X, jobs = sp.prepare()
    done = sp.index(jobs, set(jobs))
    for (k,i),ans in done.items():
        X[jobs[k,i][0]][i]["expert_"+k]=ans
    counts = Counter(i for _,i in done)
    check(max(counts.values())<=3, "Review limit exceeded")
    frozen = json.loads((sp.OUT/"frozen.json").read_text())
    check(all(digest(ROOT/p)==h for p,h in frozen["files"].items()),"Unsealed method")
    inputs=json.loads((data.OUT/"inputs.json").read_text())
    result = audit.audit(sp.OUT,sp.RUN)
    for split,examples in X.items():
        inspect(split,examples,jobs,inputs,result[split])
    result["reviewed_items"] = len(counts)
    result["valid_reviews"] = len(done)
    return result


if __name__=="__main__":
    print(json.dumps(run(),indent=2,sort_keys=True))
