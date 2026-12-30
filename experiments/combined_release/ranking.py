"""Estimate positions from a public Codabench snapshot, without submitting predictions."""
import argparse
from collections import Counter
from decimal import Decimal
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
from urllib.request import urlopen

from .run import ROOT, OUT, MANIFEST, RUN, check, freeze, load, lock, core

TEAM = "uchihasusie"
BOARD = ROOT / "results/analysis/leaderboard/20261230-combined-rank-v1"
COMPETITIONS = {
    "task1": (18508, 20679, 31217, "task1_mae", "asc"),
    "task2a": (18509, 20680, 31218, "task2a_jaccard", "desc"),
    "task2b": (18510, 20681, 31219, "task2b_jaccard", "desc"),
    "task3": (18674, 20848, 31530, "task3_macro_f1", "desc"),
}
BASE = "https://www.codabench.org/"


def fetch(directory):
    """Public GETs only. Keep the raw responses in a separate temporary directory."""
    directory.mkdir(parents=True, exist_ok=False)
    for c, b, phase, _, _ in COMPETITIONS.values():
        for key, url in ((c, f"competitions/{c}/"), (b, f"leaderboards/{b}/?phase={phase}")):
            with urlopen(BASE + "api/" + url, timeout=40) as r:
                item = r.read()
                json.loads(item)
                (directory / f"{key}.json").write_bytes(item)
                if key == b:
                    (directory / f"{key}.headers").write_text("date: " + r.headers["Date"] + "\n")


def snapshot(directory):
    boards, accounts = {}, []
    for task, (cid, bid, phase, metric, direction) in COMPETITIONS.items():
        cp, bp = (directory / f"{i}.json" for i in (cid, bid))
        comp = json.loads(cp.read_bytes())
        board, = [r for r in comp["leaderboards"] if r["id"] == bid]
        phase_info, = [p for p in comp["phases"] if p["id"] == phase]
        primary, = [c for c in board["columns"] if c["index"] == board["primary_index"]]
        check(board["key"] == task and board["submission_rule"] == "Force_Best" and
              primary["key"] == metric and primary["sorting"] == direction, "Board definition changed")
        entries, public = {}, None
        for pos, row in enumerate(json.loads(bp.read_bytes())["submissions"], start=1):
            owner = row["owner"]
            check(owner and owner not in entries and row["leaderboard_id"] == bid, "Unexpected identity or board")
            value, = [v for v in row["scores"] if v["is_primary"] and v["column_key"] == metric]
            check(not value["hidden"] and Decimal(value["score"]).is_finite(), "Invalid public metric")
            entries[owner] = value["score"]
            if owner == TEAM:
                public = dict(score=entries[owner], submission=row["id"], row=pos)
        counts = Counter(entries.values())
        date = [line.split(":", 1)[1].strip() for line in (directory / f"{bid}.headers").read_text().splitlines()
                if line.lower().startswith("date:")][-1]
        boards[task] = dict(competition=BASE + f"competitions/{cid}/",
            source=BASE + f"api/leaderboards/{bid}/?phase={phase}", at=parsedate_to_datetime(date).isoformat(),
            phase=phase_info["name"], key=metric, direction=direction, precision=primary["precision"],
            participants=len(entries), team=public, histogram=counts, source_sha256=lock.digest(bp))
        accounts.append(entries)
    shared = set.intersection(*(set(d) for d in accounts)) - {TEAM}
    return dict(owner=TEAM, boards=boards, order=list(COMPETITIONS),
                shared_scores=sorted([d[name] for d in accounts] for name in shared))


def place(value, scores, direction):
    check(direction in ("asc", "desc"), "Unknown order")
    target = Decimal(value)
    ahead = sum(n for x,n in scores.items() if (Decimal(x) < target if direction == "asc" else Decimal(x) > target))
    tied = sum(n for x,n in scores.items() if Decimal(x) == target)
    return dict(rank=ahead+1, tied=tied, last=ahead+tied)


def aggregate(shared, target):
    # Convert all columns to losses. The local row is added exactly once.
    rows = [[Decimal(x) * (1 if k == 0 else -1) for k, x in enumerate(line)] for line in [*shared, target]]
    check(all(len(line) == 4 for line in rows), "Missing component")
    ranks = [[1 + sum(other[j] < val for other in rows) for j,val in enumerate(line)] for line in rows]
    result = dict(public_complete=len(shared), n=len(rows), local_ranks=ranks[-1],
                  strictly_better_all=sum(all(a < b for a,b in zip(line, rows[-1])) for line in rows[:-1]))
    for name, weights in (("three_tasks", [2,1,1,2]), ("four_metrics", [1,1,1,1])):
        values = [sum(w*r for w,r in zip(weights, line)) for line in ranks]
        result[name] = dict(weights=weights, rank=1 + sum(v < values[-1] for v in values),
                            tied=sum(v == values[-1] for v in values), mean_rank=values[-1]/sum(weights))
    return result


def estimate(data, metrics):
    check(data["owner"] == TEAM and data["order"] == list(COMPETITIONS), "Wrong team or metric order")
    report, target = {}, []
    for key in data["order"]:
        board = data["boards"][key]
        direction = board["direction"]
        check(direction == COMPETITIONS[key][-1], "Wrong comparison direction")
        hist = Counter(board["histogram"])
        check(sum(hist.values()) == board["participants"], "Incomplete histogram")
        public = board["team"]
        existing = None
        if public is not None:
            position = place(public["score"], hist, direction)
            check(position["rank"] <= public["row"] <= position["last"], "Unexpected published order")
            existing = dict(public, **position)
            hist[public["score"]] -= 1
        precision = max(-Decimal(x).as_tuple().exponent for x in hist)
        value = format(Decimal(str(metrics[key])), f".{precision}f")
        hist[value] += 1
        proposed = place(value, hist, direction)
        perfect = sum(n for x,n in hist.items() if Decimal(x) == (0 if direction == "asc" else 1))
        report[key] = dict(public=existing, published_n=board["participants"],
                           estimated=dict(score=value, n=sum(hist.values()), **proposed), perfect=perfect)
        target.append(value)
    return dict(per_task=report, unofficial=aggregate(data["shared_scores"], target))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--capture", type=Path, help="Read a local directory containing the public responses")
    p.add_argument("--fetch", type=Path, help="Fetch public results into a fresh temporary directory")
    p.add_argument("--out", type=Path, default=BOARD)
    args = p.parse_args()
    if args.fetch:
        check(args.out != BOARD and not args.capture, "Use a new run folder for new results")
        fetch(args.fetch)
        args.capture = args.fetch
    file = args.out / "snapshot.json"
    if args.capture:
        freeze(file, snapshot(args.capture))
    load("dev")
    metrics = json.loads((OUT / "dev/summary.json").read_text())["metrics"]
    stats = estimate(json.loads(file.read_text()), metrics)
    freeze(args.out / "ranks.json", dict(run_id=args.out.name, source=RUN, snapshot=lock.digest(file),
           inputs=core.pathmap([MANIFEST, OUT / "dev/summary.json", Path(__file__)]), **stats))
    print({k:v["estimated"]["rank"] for k,v in stats["per_task"].items()}, stats["unofficial"])
