"""Load only versioned baselines, static no-retrieval views and cached Qwen features."""
from hashlib import sha256
import json
from pathlib import Path
import numpy as np

from experiments.domain_lab.model import SAFE, indicators
from experiments.static_crossfit import inputs
from experiments.fixed_level import qwen
from experiments.group_holdout.run import DOM, DRV, INT, LEV, check, by_id
from src.common import load_jsonl, validate_prediction

ROOT = Path(__file__).resolve().parents[2]
RUN = "20261230-domain-lab-v1"
OUT = ROOT/"results/analysis/domain-lab"/RUN
STATIC = "results/analysis/static-crossfit/20261230-static-v1"
EXPERT = "results/analysis/fixed-level/20261230-specialists-v1"
EVIDENCE = "results/analysis/evidence-calibration/20261230-evidence-v1"
PROTECTED = "results/analysis/protected-review/20261230-protected-v2"
TRANSFER = "results/analysis/static-transfer/20261230-transfer-v1"
LEVELS = {"gate":"transfer-candidate-gate/20261230-transfer-v1",
          "train":"static-candidate-train/20261230-static-v1",
          "dev":"static-candidate-dev/20261230-static-v1"}


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def arms(path):
    result = {}
    for row in load_jsonl(path):
        arm, i = row["arm"], row["example_id"]
        output = result.setdefault(arm, {})
        check(i not in output, "duplicate arm row")
        output[i] = row
    return result


def partition(folds, dev, groups):
    check(len(folds)==434 and set(folds.values())==set(range(5)), "Unexpected folds")
    check(len(dev)==143 and set(dev).isdisjoint(folds), "Unexpected development set")
    owners = {}
    for i, fold in {**folds, **dict.fromkeys(dev,-1)}.items():
        group = groups[i]["scenario_group"]
        check(group and owners.setdefault(group, fold)==fold, "Scenario crossed a split")
    tune = sorted(i for i in folds if folds[i] <= 1)
    gate = sorted(set(folds)-set(tune))
    check((len(tune),len(gate))==(181,253), "Unexpected gate")
    yield "gate", tune, gate
    yield "dev", sorted(folds), sorted(dev)
    for fold in range(5):
        train = sorted(i for i in folds if folds[i]!=fold)
        yield "train", train, sorted(set(folds)-set(train))


def load(cache_root):
    """Strip text from local evidence records before exposing them to training."""
    files = {}

    def local(p):
        path = ROOT/p
        files[str(path.relative_to(ROOT))] = digest(path)
        return path

    manifest = json.loads(local(f"{STATIC}/frozen.json").read_text())
    folds, dev, hashes = (manifest[k] for k in ("folds","dev","files"))
    groups = by_id(local("data/raw/split_manifest.jsonl"))
    partitions = list(partition(folds, dev, groups))
    fold_map = json.loads(local("data/splits/train_cv5_folds.json").read_text())["folds"]
    check(all(fold_map[i]==f for i,f in folds.items()), "Fold drift")
    rows = {i:{} for i in sorted(set(folds)|set(dev))}

    def pinned(rel):
        path = ROOT/rel
        if not path.exists():
            path = cache_root/rel
        files[str(rel)] = digest(path)
        check(files[str(rel)]==hashes[str(rel)], "Static source drift: "+str(rel))
        return path

    def attach(name, source, ids):
        model, suffix, key = source
        path = Path("results")/model/suffix
        cfg = json.loads(pinned(path/"config.json").read_text())
        check(path.parent.name.startswith("zero-shot-") and "@" not in cfg.get("prompt","")
              and not cfg.get("severity_gate") and not cfg.get("settings",{}).get("severity_gate"),
              "Expected static source")
        data = by_id(pinned(path/"predictions.jsonl"))
        for i in ids:
            rows[i][name] = data[i][key]

    for mapping, ids in ((inputs.TRAIN, folds), (inputs.DEV, dev)):
        for key, source in mapping.items():
            attach(key, source, ids)
    jobs = json.loads(local(f"{EXPERT}/requests.json").read_text())["requests"]
    for name, ids in (("tune",partitions[0][1]), ("gate",partitions[0][2]), ("dev",dev)):
        run, _ = inputs.ASTRA[name]
        attach("astra",(inputs.held.ASTRA, "task1/zero-shot-facts-v5/"+run, LEV),ids)
        expert = arms(local(f"{EXPERT}/{name}/predictions.jsonl"))["experts"]
        users = {j["example_id"] for j in jobs if j["kind"]=="domain" and j["split"]==name}
        reviews = [by_id(pinned(f"{EVIDENCE}/{name}/{view}.jsonl")) for view in ("impact","mandate")]
        for i in ids:
            x = rows[i]
            active = inputs.required(x)
            needed = active or x["domains"]!=[SAFE] or x["deepseek"]!=[SAFE] or x["drivers"]!=["No Material Risk"]
            check(needed==(i in users), "Domain specialist trigger mismatch")
            views = [x["domains"], x["deepseek"], expert[i][DOM] if needed else None]
            views.extend(v[i][DOM] if active else None for v in reviews)
            for v in views:
                if v is not None:
                    validate_prediction({DOM:v},"task2a")
            rows[i] = views
    controls = {}
    for name, path in (("gate",TRANSFER),("train",PROTECTED),("dev",PROTECTED)):
        m = arms(local(f"{path}/{name}/predictions.jsonl"))
        base = m["candidate" if name=="gate" else "isolated"]
        levels = by_id(local(f"results/combined/task1/{LEVELS[name]}/predictions.jsonl"))
        check(set(base)==set(levels) and all(r[LEV]==levels[i][LEV] for i,r in base.items()),"Fixed level mismatch")
        controls[name] = {i:{"level":r[LEV], "base":r[DOM], "strong":m["strong"][i][DOM],
                             "drivers":r[DRV]} for i,r in base.items()}
    return rows, controls, partitions, files


def kernels(cache_root, ids):
    """Validate the local frozen feature cache. No text or labels enter the kernel."""
    cache = cache_root/"cache/joint-vs-separate"
    for path, expected in qwen.DIGESTS.items():
        check(digest(cache/path.name)==expected, "Changed Qwen cache")
    meta = json.loads((cache/"meta.json").read_text())
    check(meta["tasks"][1]=="task2a", "Changed task order")
    for split,h in meta["data_sha256"].items():
        check(digest(ROOT/"data/raw"/(split+".jsonl"))==h, "Unexpected data version")
    with np.load(cache/"features.npz",allow_pickle=False) as raw:
        ix = {str(i):k for k,i in enumerate(raw["ids"])}
        index = [ix[i] for i in ids]
        hidden = raw["h"][index,1].astype(float)*raw["norm_weight"].astype(float)
        action = raw["x"][index,1].astype(float)
    return [x@x.T for x in map(qwen.unit,(hidden,action))]


def evidence(kernels_, index, train, test, labels):
    """Center only on risk-positive training rows and fit a conditional label model."""
    check(set(train).isdisjoint(test),"Text train/test overlap")
    fit = [i for i in train if SAFE not in labels[i]]
    tr = [index[i] for i in fit]
    te = [index[i] for i in test]
    target = np.stack([indicators(labels[i]) for i in fit])
    design, cross = 0., 0.
    for matrix in kernels_:
        means = matrix[:,tr].mean(axis=1)
        centered = matrix - means[:,None] - means[None,:] + means[tr].mean()
        norm = np.sqrt(np.maximum(np.diag(centered), 1e-14))
        scaled = centered / np.outer(norm,norm)
        design += scaled[np.ix_(tr,tr)] / len(kernels_)
        cross += scaled[np.ix_(te,tr)] / len(kernels_)
    center = target.mean(axis=0)
    w = np.linalg.solve(design + .5*np.eye(len(fit)), target-center)
    return np.clip(center + cross @ w, 0, 1)

