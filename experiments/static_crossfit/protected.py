"""Replay the unchanged protected variant on the saved cross-fitted rows and check release safety."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.static_crossfit import transfer, inputs, score
from experiments.group_holdout.run import DOM, DRV, LEV, INT, check, lock, encoded, by_id
from experiments.task3_review.score import PROCEED, finish, policy_label
from experiments.task2b_gpt_prompt.score import evaluator_run
from harness.policy import DEFAULT_POLICY
from common import load_jsonl

RUN = "20261230-protected-v2"
OUT = Path("results/analysis/protected-review") / RUN
H, EV = score.holdout, score.evidence


def predict(split, X, write):
    folder = score.ANALYSIS / split
    info = json.loads((ROOT / folder / "inference.json").read_text())
    check(info["predictions_sha256"] == transfer.digest(folder / "predictions.jsonl") and
          info["frozen_sha256"] == transfer.digest(score.ANALYSIS / "frozen.json"), "Invalid static output")
    old = H.index(load_jsonl(ROOT / folder / "predictions.jsonl"))
    check(X.keys() == old["base"].keys(), "Missing predictions")
    lines = []
    for i,x in sorted(X.items()):
        base = old["base"][i]
        variants = transfer.variants(x, old["replay"][i], base)
        candidate = variants["protected"]
        check(candidate[INT] != PROCEED or base[INT] == PROCEED, "New release")
        arms = dict(base=base, strong=old["strong"][i], isolated=variants["candidate"],
                    both=variants["both"], candidate=candidate)
        lines.extend(json.dumps(dict(example_id=i, arm=name, **{k:row[k] for k in H.FIELDS.values()}),
                                sort_keys=True) + "\n"
                     for name,row in sorted(arms.items()))
    target = ROOT / OUT / split
    if write:
        target.mkdir(exist_ok=True)
    lock(target / "predictions.jsonl", "".join(lines), write)


def stage(dest, split):
    source = OUT / split / "predictions.jsonl"
    arms = H.index(load_jsonl(ROOT / source))
    gold, stored, manifest = (by_id(ROOT / p) for p in (*score.FILES[split],H.MANIFEST))
    ids = sorted(arms["base"])
    folds = score.partitions(split, ids, gold, manifest)
    refs = {i:policy_label(gold[i]) for i in ids}
    check(all(refs[i] == stored[i][INT] for i in ids), "Policy reference mismatch")
    cfg = dict(run_id=RUN, model="combined", split="train-cv" if split=="train" else "dev",
               evaluation_subset=split, data_file=score.FILES[split][0], excluded_ids=sorted(gold.keys()-set(ids)),
               source=str(source), source_sha256=transfer.digest(source))
    stats = {}
    for name,rows in arms.items():
        a = score.absolute(rows,gold,refs,ids)
        for task,field in H.FIELDS.items():
            folder = Path("results/combined") / task / f"protected-{name}-{split}" / RUN
            config = dict(cfg, arm=name, task=task)
            if task == "task3":
                config.update(reference_file=score.FILES[split][1], policy_id=DEFAULT_POLICY)
            result = evaluator_run(dest / folder, config, field, {i:r[field] for i,r in rows.items()})
            check(result["complete"] and result["n_success"] == len(ids) and
                  result[H.METRICS[task]] == a[H.METRICS[task]], "Incomplete or mismatched scores")
            a[task+"_path"] = str(folder)
        stats[name] = a

    obs = {name:{i:EV.values(r,gold[i]) for i,r in rows.items()} for name,rows in arms.items()}
    draws, attempts = EV.bootstrap(obs, refs, manifest)
    comparisons = {}
    for control in ("base","strong","both"):
        pair = EV.compare(obs["candidate"],obs[control],refs,ids)
        for task in H.FIELDS:
            gaps = sorted(x-y for x,y in zip(draws["candidate"][task],draws[control][task]))
            pair[task].update(ci90=[gaps[250],gaps[4750]], ci95=[gaps[125],gaps[4875]])
        pair["by_fold"] = {f:EV.compare(obs["candidate"],obs[control],refs,part) for f,part in folds.items()}
        comparisons["candidate_vs_"+control] = pair
    edits = {k:sum((set(arms["candidate"][i][k]) != set(arms["base"][i][k])) if k in (DOM,DRV)
                   else arms["candidate"][i][k] != arms["base"][i][k] for i in ids) for k in H.FIELDS.values()}
    summary = dict(run_id=RUN, split=split, n=len(ids),groups=len({manifest[i]["scenario_group"] for i in ids}),
                   arms=stats, comparisons=comparisons, edits=edits, policy_id=DEFAULT_POLICY,
                   bootstrap=dict(unit="scenario_group", seed=731, accepted=5000, task3_attempts=attempts))
    (dest / source.parent).mkdir(parents=True)
    (dest / source.parent / "summary.json").write_text(encoded(summary))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--write", action="store_true")
    args = p.parse_args()
    train, dev, _, files = inputs.load()
    prior = json.loads((ROOT / transfer.OUT / "frozen.json").read_text())
    check(all(transfer.digest(path) == digest for path,digest in prior["files"].items()), "Transfer source changed")
    for path in [Path(__file__).resolve().relative_to(ROOT), OUT/"protocol.md", transfer.OUT/"frozen.json",
                 *(score.ANALYSIS / split / name for split in ("train","dev")
                   for name in ("predictions.jsonl","inference.json"))]:
        files[str(path)] = transfer.digest(path)
    lock(ROOT / OUT / "frozen.json", encoded(dict(run_id=RUN, files=files)), args.write)
    for split,data in (("train",train),("dev",dev)):
        predict(split,data,args.write)
    with TemporaryDirectory() as tmp:
        for split in ("train","dev"):
            stage(Path(tmp),split)
        finish(Path(tmp),args.write)
    print("Wrote" if args.write else "Verified", RUN)


if __name__ == "__main__":
    main()
