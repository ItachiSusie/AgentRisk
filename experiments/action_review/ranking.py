"""Estimate the selected system on the public development leaderboards. No submissions."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
from experiments.combined_release import ranking
from . import promote
from .promote import ROOT, core, prior, check, lock, freeze

OUT = ROOT/"results/analysis/leaderboard/20261230-actions-rank-v1"


def neighbors(board,proposed):
    counts = board["histogram"].copy()
    if board["team"]:
        counts[board["team"]["score"]] -= 1
    others = [Decimal(x) for x,n in counts.items() if n]
    target = Decimal(proposed["score"])
    lower = max((x for x in others if x<target),default=None)
    higher = min((x for x in others if x>target),default=None)
    ahead,behind = (lower,higher) if board["direction"]=="asc" else (higher,lower)
    return dict(next_better=str(ahead) if ahead is not None else None,
                next_worse=str(behind) if behind is not None else None)


def evaluate(snapshot):
    doc = promote.verify()
    check(doc["splits"]["dev"]["n"]==143,"Partial development set")
    metrics = doc["splits"]["dev"]["metrics"]
    baseline = core.verify()["splits"]["dev"]["metrics"]
    check(all(metrics[k]==baseline[k] for k in metrics if k!="task3"),"Other task scores changed")
    result = ranking.estimate(snapshot,metrics)
    previous = ranking.estimate(snapshot,baseline)
    for key,board in snapshot["boards"].items():
        check(board["phase"].startswith("Development"),"Not a development leaderboard")
        stats = result["per_task"][key]
        stats["neighbors"] = neighbors(board,stats["estimated"])
    return dict(source=doc["run_id"],metrics=metrics,previous_source=doc["previous"],
                previous=previous,**result)


def build(directory, capture=None):
    path = directory/"snapshot.json"
    if capture:
        freeze(path,ranking.snapshot(capture))
    snapshot = json.loads(path.read_text())
    result = evaluate(snapshot)
    dependencies = [promote.MANIFEST,core.MANIFEST,Path(__file__),Path(ranking.__file__)]
    freeze(directory/"ranks.json",dict(run_id=directory.name,snapshot=lock.digest(path),
           files=prior.pathmap(dependencies),**result))
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,default=OUT)
    parser.add_argument("--capture",type=Path,help="Directory of downloaded competition and leaderboard files")
    parser.add_argument("--fetch",type=Path,help="New temporary directory for public GET responses")
    args = parser.parse_args()
    if args.fetch:
        check(not args.capture and not args.out.exists(),"Use a new output directory for a fresh board")
        ranking.fetch(args.fetch)
        args.capture = args.fetch
    result = build(args.out,args.capture)
    print({k:v["estimated"] for k,v in result["per_task"].items()},result["unofficial"])
