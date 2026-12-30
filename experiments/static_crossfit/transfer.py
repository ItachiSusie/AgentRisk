"""Apply one fixed static calibration trained on folds 0 and 1 only. Verify by default."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.static_crossfit import inputs, model, run, score
from experiments.evidence_calibration import pool, stack
from experiments.group_holdout.run import LEV, DOM, DRV, INT, by_id, check, encoded, lock
from experiments.task3_review.score import policy_label, finish
from experiments.task2b_gpt_prompt.score import evaluator_run
from harness.policy import DEFAULT_POLICY
from common import load_jsonl

RUN = "20261230-transfer-v1"
OUT = Path("results/analysis/static-transfer") / RUN
EV = score.evidence
H = score.holdout


def variants(x, predicted, base):
    """Keep each intervention unchanged in the primary comparison. Diagnose other paths separately."""
    def amended(key):
        if x["impact"] and all(set(x[view][key]) == set(predicted[key]) for view in ("impact", "mandate")):
            return predicted[key]
        return base[key]

    level = predicted[LEV]
    results = {"base":base, "candidate":{**base, LEV:level}}
    for name, edits in (("replay", ()), ("domain", (DOM,)), ("driver", (DRV,)), ("both", (DOM, DRV))):
        labels = [amended(key) if key in edits else base[key] for key in (DOM,DRV)]
        results[name] = pool.complete(level, *labels)
    both = results["both"]
    allow = both[INT] == predicted[INT] and both[INT] != pool.PROCEED
    results["protected"] = {**both, INT:both[INT] if allow else base[INT]}
    return results


def digest(path):
    return sha256((ROOT / path).read_bytes()).hexdigest()


def prepare(write=False):
    train, dev, folds, files = inputs.load()
    prior = json.loads((ROOT / score.ANALYSIS / "frozen.json").read_text())
    check(all(digest(p) == d for p,d in prior["files"].items()), "Static run changed")
    tune = {i:x for i,x in train.items() if folds[i] in (0,1)}
    gate = {i:x for i,x in train.items() if folds[i] in (2,3,4)}
    manifest = by_id(ROOT / H.MANIFEST)
    groups = [{manifest[i]["scenario_group"] for i in table} for table in (tune, gate, dev)]
    check(len(set.union(*groups)) == sum(map(len,groups)), "Scenario overlap")
    check([len(tune),len(gate),len(dev)] == [181,253,143], "Invalid split")
    path = Path("data/raw/train_tune_01.jsonl")
    gold = by_id(ROOT / path)
    check(gold.keys().isdisjoint(gate) and gold.keys().isdisjoint(dev), "External fit labels")
    state = model.fit(tune, {i:{k:gold[i][k] for k in pool.FIELDS} for i in tune})
    data = {"gate":gate, "dev":dev}
    for p in (OUT / "protocol.md", path, score.ANALYSIS / "frozen.json", Path(__file__).resolve().relative_to(ROOT),
              *(EV.ANALYSIS / split / "predictions.jsonl" for split in data)):
        files[str(p)] = digest(p)
    frozen = dict(run_id=RUN, fit_ids=sorted(tune), groups=[len(g) for g in groups], files=files, state=state)
    lock(ROOT / OUT / "frozen.json", encoded(frozen), write)
    return json.loads(encoded(state)), data


def predict(state, data, write):
    for split,X in data.items():
        old = H.index(load_jsonl(ROOT / EV.ANALYSIS / split / "predictions.jsonl"))
        check(X.keys() == old["base"].keys(), "Transfer control mismatch")
        lines = []
        for i,x in sorted(X.items()):
            base = old["base"][i]
            check(x["opus"] == base[LEV] and x["plain"] == base[INT], "Base changed")
            rows = variants(x, model.predict(state, x), base)
            rows["strong"] = old["strong"][i]
            for name,row in sorted(rows.items()):
                lines.append(json.dumps({**row, "arm":name,"example_id":i}, sort_keys=True) + "\n")
        folder = ROOT / OUT / split
        if write:
            folder.mkdir(exist_ok=True)
        lock(folder / "predictions.jsonl", "".join(lines), write)
        print(split, len(X), "cases", len(lines), "predictions", flush=True)


def stage(dest, split):
    path = OUT / split / "predictions.jsonl"
    arms = H.index(load_jsonl(ROOT / path))
    base, result = arms["base"], arms["candidate"]
    ids = sorted(base)
    gold, stored, manifest = (by_id(ROOT / p) for p in (*EV.FILES[split], H.MANIFEST))
    refs = {i:policy_label(gold[i]) for i in ids}
    check(all(refs[i] == stored[i][INT] for i in ids), "Policy labels differ")
    check(all(all(base[i][k] == result[i][k] for k in (DOM,DRV,INT)) for i in ids), "Unrelated change")
    config = dict(run_id=RUN, model="combined", split="train-cv" if split=="gate" else "dev",
                  evaluation_subset=split, data_file=EV.FILES[split][0], excluded_ids=sorted(gold.keys()-base.keys()),
                  source=str(path), source_sha256=digest(path), frozen_sha256=digest(OUT / "frozen.json"))
    scores = {}
    for name,rows in arms.items():
        stats = score.absolute(rows,gold,refs,ids)
        for task,field in H.FIELDS.items():
            folder = Path("results/combined") / task / f"transfer-{name}-{split}" / RUN
            cfg = dict(config, arm=name, task=task)
            if task == "task3":
                cfg.update(reference_file=EV.FILES[split][1], policy_id=DEFAULT_POLICY)
            metrics = evaluator_run(dest / folder, cfg, field, {i:r[field] for i,r in rows.items()})
            check(metrics["complete"] and metrics["n_success"] == len(ids) and
                  abs(stats[H.METRICS[task]] - metrics[H.METRICS[task]]) < 1e-12, "Scoring mismatch")
            stats[task+"_path"] = str(folder)
        scores[name] = stats
    obs = {a:{i:EV.values(r,gold[i]) for i,r in rows.items()} for a,rows in arms.items()}
    draws, attempts = EV.bootstrap(obs, refs, manifest)
    comparisons = {}
    for control in ("base", "strong", "replay"):
        for a,new in obs.items():
            if a == control:
                continue
            pair = EV.compare(new, obs[control], refs, ids)
            for task in H.FIELDS:
                gaps = sorted(x-y for x,y in zip(draws[a][task], draws[control][task]))
                pair[task].update(ci90=[gaps[250],gaps[4750]], ci95=[gaps[125],gaps[4875]])
            comparisons[a+"_vs_"+control] = pair
    folds = {}
    if split == "gate":
        assignment = json.loads((ROOT / EV.FOLDS).read_text())["folds"]
        for fold in (2,3,4):
            part = [i for i in ids if assignment[i] == fold]
            folds[str(fold)] = dict(n=len(part), **{k:score.absolute(arms[k],gold,refs,part)
                                                   for k in ("candidate","base","strong")})
    summary = dict(run_id=RUN, split=split, n=len(ids), groups=len({manifest[i]["scenario_group"] for i in ids}),
                   policy_id=DEFAULT_POLICY, arms=scores, comparisons=comparisons, by_fold=folds,
                   bootstrap=dict(seed=731, accepted=5000, task3_attempts=attempts, unit="scenario_group"))
    (dest / path.parent).mkdir(parents=True)
    (dest / path.parent / "summary.json").write_text(encoded(summary))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    steps = p.add_mutually_exclusive_group()
    steps.add_argument("--freeze", action="store_true")
    steps.add_argument("--predict", action="store_true")
    steps.add_argument("--score", action="store_true")
    args = p.parse_args()
    state, data = prepare(args.freeze)
    if not args.freeze:
        predict(state, data, args.predict)
        if not args.predict:
            with TemporaryDirectory() as tmp:
                for split in data:
                    stage(Path(tmp), split)
                finish(Path(tmp), args.score)
            print("Wrote" if args.score else "Verified", RUN)
