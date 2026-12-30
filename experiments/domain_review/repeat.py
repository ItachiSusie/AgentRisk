"""Re-evaluate only positive edits individually, independent of correctness."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from . import asset, facts, join, nvopus, objects, run
from .run import DOM, api, check, core, freeze, review
from experiments.domain_lock import current

OUT = nvopus.OUT.parent / "20261230-domain-repeat-v1"
PAIRS = ((nvopus.OUT, ("fill", "reduce", "effect")), (objects.OUT, ("instrument", "dual")))


def plan():
    rows = review.rows_and_priors()[4]
    targets = [set(), set()]
    paths = [Path(__file__), OUT / "protocol.md", current.ACTIVE, Path(join.__file__),
             Path(nvopus.__file__), Path(review.__file__), Path(asset.__file__),
             run.PROMPT, objects.PROMPT, Path(facts.__file__)]
    for s in core.SPLITS:
        old = current.combine(s, None)
        for selected, (src, names) in zip(targets, PAIRS):
            arms = join.load(src, s, old)
            paths.append(src / s / "predictions.json")
            selected.update(i for i, r in arms.items() if any(set(r[k]) != set(old[i][DOM]) for k in names))
    available = json.loads((nvopus.OUT / "coverage.json").read_text())["statuses"]
    check(all(available[i] == "ok" for i in targets[0]), "Unusable original judgment")
    opus = {f"case-{n:03}": ([i], api.encoded({"case0": rows[i]})) for n, i in enumerate(sorted(targets[0]))}
    kimi = {f"case-{n:03}": ([i], [], api.encoded({"targets": {"case0": rows[i]}}))
            for n, i in enumerate(sorted(targets[1]))}
    def index(items):
        return {k: dict(ids=v[0], sha256=api.digest(v[-1])) for k, v in items.items()}
    freeze(OUT / "requests.json", dict(run_id=OUT.name, inputs=core.pathmap(paths),
           models=[nvopus.MODEL, review.MODEL], opus=index(opus), kimi=index(kimi)))
    return opus, kimi


def retained(old, previous, now, name):
    value = previous[name]
    return value if set(value) == set(now[name]) else old


def prepare(opus, kimi):
    a = nvopus.read(opus, OUT / "opus")
    b = review.read(OUT / "kimi", kimi)
    panel = facts.other_votes()
    models = facts.family.load()
    trials, stability = {}, {}
    for s in core.SPLITS:
        prior = current.combine(s, None)
        o, k = (join.load(p, s, prior) for p, _ in PAIRS)
        baseline = {i: row[DOM] for i, row in prior.items()}
        arms = defaultdict(dict, baseline=baseline)
        counts = {key: Counter() for _, keys in PAIRS for key in keys}
        for i, old in baseline.items():
            first = facts.variants(old, a.get(i), panel[i])
            second = asset.edits(old, b.get(i), dict(panel[i], sonnet=models["sonnet"][i][DOM]))
            edits = {}
            for (_, keys), before, now in zip(PAIRS, [o[i], k[i]], [first, second]):
                for key in keys:
                    edits[key] = retained(old, before, now, key)
                    counts[key]["proposed"] += int(set(before[key]) != set(old))
                    counts[key]["confirmed"] += int(set(edits[key]) != set(old))
                    arms[key][i] = edits[key]
            nv = join.merge(old, edits["fill"], edits["reduce"])
            arms["opus"][i] = nv
            arms["candidate"][i] = join.merge(old, nv, edits["instrument"])
            arms["before"][i] = join.merge(old, o[i]["fill"], o[i]["reduce"], k[i]["instrument"])
            arms["extended"][i] = join.merge(old, *edits.values())
        trials[s] = dict(arms)
        stability[s] = counts
    paths = [OUT / "requests.json", OUT / "opus/coverage.json", *sorted(OUT.glob("*/votes/*.json"))]
    freeze(OUT / "decision.json", dict(inputs=core.pathmap(paths), stability=stability))
    return trials


def request_kimi(pair):
    k, item = pair
    if not (OUT / "kimi/votes" / (k + ".json")).exists():
        review.execute(OUT / "kimi", objects.PROMPT, k, item, objects.parse)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--run", action="store_true")
    p.add_argument("--score", action="store_true")
    args = p.parse_args()
    opus, kimi = plan()
    print(len(opus), len(kimi))
    if args.run:
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda item: nvopus.execute(*item, out=OUT / "opus"), opus.items()))
            list(pool.map(request_kimi, kimi.items()))
    if args.score:
        core.evaluate(OUT, "domain-repeat", prepare(opus, kimi))
