"""Post hoc 2a proposal and leave-one-component-out comparisons."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from . import join, objects, repeat, verify
from .run import DOM, check, core, freeze
from experiments.domain_lock import current

OUT = join.OUT.parent / "20261230-domain-ablation-v1"
PREFIX = "domain-ablation"


def variants(old, nv, router, examples, asset, single):
    merge = join.merge
    supported = lambda item: merge(old, item["fill"], item["reduce"])
    a, b, c = map(supported, [nv, router, examples])
    # Missing responses retain the anchor. Agreement means matching proposed edits.
    verified = merge(old, a, b, c, need=2)
    primary = verified if set(verified) == set(a) else old
    extra = merge(old, examples["addition"], examples["conservative"], need=2)
    payment = asset["instrument"]
    effects = merge(old, nv["effect"], router["effect"], examples["effect"], need=2)
    repeat_ok = merge(old, a, c, single["opus"], need=2)
    return dict(
        candidate=merge(old, primary, extra, payment),
        no_new_kimi=merge(old, primary, extra),
        no_nv56=merge(old, merge(old, b, c, need=2), extra, payment),
        no_router56=merge(old, merge(old, a, c, need=2), extra, payment),
        no_nv55=merge(old, merge(old, a, b, need=2), payment),
        no_calibrated_add=merge(old, primary, payment),
        no_assets_or_router=merge(old, repeat_ok, extra),
        nv_repeat=merge(old, repeat_ok, extra, payment),
        no_new_opus=payment,
        effects=merge(old, primary, extra, payment, effects),
    )


def prepare():
    trials, sources = {}, [current.ACTIVE, Path(__file__), OUT / "protocol.md", Path(join.__file__)]
    inputs = (*join.OPUS, objects.OUT, repeat.OUT)
    for s in core.SPLITS:
        anchor = current.combine(s, None)
        arms = defaultdict(dict, baseline={i: row[DOM] for i,row in anchor.items()})
        sources.extend(path / s / "predictions.json" for path in inputs)
        views = [join.load(path, s, anchor) for path in inputs]
        for i, r in anchor.items():
            for name, value in variants(r[DOM], *(v[i] for v in views)).items():
                arms[name][i] = value
        trials[s] = dict(arms)
    freeze(OUT / "decision.json", dict(inputs=core.pathmap(sources)))
    return trials


def directory(name, split):
    return core.ROOT / "results/combined/task2a" / f"{PREFIX}-{name}-{split}" / OUT.name


def export():
    core.lock.verify_paths(json.loads((OUT / "decision.json").read_text())["inputs"])
    dirs, verified = [], {}
    for s in core.SPLITS:
        anchor = current.combine(s, None)
        scores = json.loads((OUT / s / "summary.json").read_text())["scores"]
        predictions = json.loads((OUT / s / "predictions.json").read_text())
        check(scores.keys() == predictions.keys() and predictions["baseline"] == anchor, "Wrong comparator")
        for branch, rows in predictions.items():
            path = directory(branch, s)
            accepted = core.lock.indexed(path / "predictions.jsonl")
            fields = {i: row[DOM] for i, row in accepted.items()}
            check(current.combine(s, fields) == rows, "Fixed output drift")
            check(scores[branch] == json.loads((path / "metrics.json").read_text())["task2a_mean_jaccard"],
                  "Score mismatch")
            dirs.append(path)
        dest = verify.OUT / s
        label_file = directory("candidate", s) / "predictions.jsonl"
        labels = current.read_domains(label_file)
        fresh = current.combine(s, labels)
        check(fresh == predictions["candidate"], "Import mismatch")
        payload = "".join(core.score.model.encoded(dict(example_id=i, **fresh[i])) + "\n" for i in sorted(fresh))
        dest.mkdir(parents=True, exist_ok=True)
        combined = dest / "combined.jsonl"
        core.score.model.cli.frozen(combined, payload)
        def source(folder):
            return dict(source=str(folder.relative_to(core.ROOT)), sha256=core.lock.digest(folder / "predictions.jsonl"))
        freeze(dest / "sources.json", dict(run_id=verify.OUT.name, n=len(fresh), split=s,
            policy=core.POLICY, frozen=core.RUN, task2a=source(label_file.parent), task2b=source(core.folder(s))))
        verified[s] = dict(n=len(fresh), sha256=core.lock.digest(combined), metrics=core.manifest()["splits"][s]["metrics"],
                           task2a=scores["candidate"])
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(verify.rescore.evaluate, dirs))
    prior = verify.OUT / "rescored.json"
    count = json.loads(prior.read_text())["official"]
    freeze(verify.OUT / "verification.json", dict(source=OUT.name, branch="candidate", export=verified,
           total_official=count + len(results), current_run=len(results),
           inputs=core.pathmap([prior, OUT / "decision.json", current.ACTIVE, core.MANIFEST,
                                *(OUT / s / "summary.json" for s in core.SPLITS)])))


if __name__ == "__main__":
    core.evaluate(OUT, PREFIX, prepare())
    export()
