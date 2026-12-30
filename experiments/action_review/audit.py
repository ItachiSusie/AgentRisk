"""Check provenance and summarize recorded online responses without any network calls."""
from collections import Counter, defaultdict
import json
from pathlib import Path
from . import collect, boundary, anchors, duel, repeat, release, run, confirm, crosscheck, stable, consensus, guard
from .run import core, freeze, check


def audit():
    proof = json.loads((release.OUT/"verification.json").read_text())
    core.lock.verify_paths(proof["files"])
    sources = [Path(__file__),release.OUT/"verification.json"]
    for directory in release.RUNS:
        p = directory/"sources.json"
        if p.exists():
            data = json.loads(p.read_text())
            core.lock.verify_paths(data.get("files",data.get("inputs",{})))
    totals = defaultdict(Counter)
    statuses = Counter()
    for mod in (collect,boundary,anchors,duel,repeat):
        root = mod.OUT
        requests = root/"requests.json"
        meta = json.loads(requests.read_text())
        core.lock.verify_paths(meta.get("sources",meta.get("files",{})))
        sources.append(requests)
        for p in sorted(root.rglob("votes/*.json")):
            record = json.loads(p.read_text())
            name = p.parent.parent.name
            if mod==repeat and p.parent.parent.parent.name=="anchors":
                name = "ref_"+name
            table = meta["jobs"][name] if mod in (duel,repeat) else meta["jobs"]
            job = table[p.stem]
            model = meta["models"][name]
            check(record["model"]==(model[1] if isinstance(model,list) else model),"Wrong provider model")
            check(job["sha256"]==record["sha256"],"Wrong request")
            batch = job["batch"] if "batch" in job else [job["id"]]
            check(record["votes"].keys()==(set(batch) if record["status"]=="ok" else set()),"Invalid response")
            stats = totals[root.name+"/"+name]
            stats.update(requests=1,attempts=len(record["attempts"]),targets=len(batch),valid=len(record["votes"]))
            statuses[record["status"]] += 1
            stats[record["status"]] += 1
            for key in ("prompt_tokens","completion_tokens"):
                stats[key] += record["attempts"][-1].get(key) or 0
            sources.append(p)
    total = sum(totals.values(),Counter())
    check(total["requests"]==sum(statuses.values()),"Wrong coverage")
    freeze(release.OUT/"usage.json",dict(totals=total,by_source=totals,files=core.prior.pathmap(sources)))
    print(dict(total))


if __name__=="__main__":
    audit()
