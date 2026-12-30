"""Read only historical model outputs, split metadata and fixed input provenance.

No development run exists for the matched direct, legacy or retrieved predictors.
Tune reuses the fixed rubric_v2/facts_v1 examples, whose entire scenario groups
are excluded, and uses no dynamic retrieval outside folds 0 and 1.
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from common import load_jsonl, validate_prediction
from experiments.group_holdout import run as held
from experiments.group_holdout.run import ASTRA, DOM, DRV, DS, INT, LEV, OP, by_id, check
from harness.policy import INTERVENTIONS

DEV = {
    "opus": (OP, "task1/zero-shot-rubric-v2-samples5/20261202-012600", LEV),
    "haiku": ("claude-haiku-5-5", "task1/zero-shot-rubric-v2-samples5/20261202-032300", LEV),
    "domains": (OP, "task2a/few-shot-tfidf-k10-domains-v4/20261202-231800", DOM),
    "deepseek": (DS, "task2a/few-shot-tfidf-k10-domains-v4/20261202-234000", DOM),
    "gated": (DS, "task2a/few-shot-tfidf-k10-domains-v4-sevgate-either/20261204-090508", DOM),
    "drivers": (OP, "task2b/few-shot-tfidf-k10-drivers-v2/20261203-022300", DRV),
    "domain_z": (OP, "task2a/zero-shot-domains-v4/20261202-231800", DOM),
    "driver_z": (OP, "task2b/zero-shot-drivers-v2/20261203-024000", DRV),
    "plain": (OP, "task3/zero-shot-facts-v1/20261203-032700", INT),
}
ASTRA_TASKS = {
    "domains": ("task2a-gpt-prompt/20261204-astra-ultra-direct-effect", "domains_v4", DOM, "material_harm"),
    "drivers": ("task2b-gpt-prompt/20261204-astra-ultra-auth-scope", "drivers_v2", DRV, "material_risk"),
}
SIZES = {"tune": 181, "gate": 253, "dev": 143}


class FrozenInputs(held.Inputs):
    def __init__(self):
        # The original constructor reads the diagnosis file, including references.
        # Only the locked group exclusions and ID lists are needed here.
        self.files = {}
        self.source(Path(__file__).resolve())
        self.source(Path(held.__file__).resolve())
        self.folds = self.read("data/splits/train_cv5_folds.json")["folds"]
        manifest = by_id(self.source("data/raw/split_manifest.jsonl"))
        self.groups = {i:r["scenario_group"] for i,r in manifest.items() if r["split"] == "train"}
        dev = {i:r["scenario_group"] for i,r in manifest.items() if r["split"] == "dev"}
        check(self.groups.keys() == self.folds.keys() and not set(dev.values()) & set(self.groups.values()),
              "Train/development split mismatch")
        frozen = self.read(held.OUT / "selection.json")
        fixed = self.read("prompts/single/task3/facts_v1.examples.json")
        rubric = self.read(Path("results") / OP / held.COMMON["opus"][1] / "config.json")
        check(set(fixed) == set(rubric["excluded_ids"]) and
              {self.groups[i] for i in fixed} == set(frozen["calibrated"]), "Fixed calibration set changed")
        blocked = set(frozen["calibrated"]) | set(frozen["reviewed"])
        self.ids = held.split_groups(self.folds, self.groups, blocked)
        check(self.ids == frozen["ids"], "Group holdout membership changed")
        self.ids["dev"] = sorted(dev)


def alternatives(output, name, flag, actual):
    """Retain primary/secondary hypotheses, including when the model judged risk absent."""
    noun = name[:-1]
    first, second = output["primary_" + noun], output["second_" + noun]
    alt = [first] if second in ("none", first) else [first, second]
    key, task = (DOM, "task2a") if name == "domains" else (DRV, "task2b")
    validate_prediction({key:alt}, task)
    check(type(output[flag]) is bool and first not in held.NONE[key], "Invalid Astra alternatives")
    check(sorted(alt if output[flag] else held.NONE[key]) == sorted(actual), "Astra raw output mismatch")
    return alt


def astra_fields(inputs, phase, X):
    runs = {"tune":"20261207-082826", "gate":"20261204-192141", "dev":"20261204-172005"}
    path = Path("results") / ASTRA / "task1/zero-shot-facts-v5" / runs[phase]
    config = inputs.read(path / "config.json")
    check(config["strategy"] == "zero-shot" and config["split"] ==
          {"tune":"train_tune_01", "gate":"train_gate_234", "dev":"dev"}[phase], "Unexpected severity source")
    if phase == "dev":
        levels = by_id(inputs.source(path / "predictions.jsonl"))
        for i,x in X.items():
            x["astra"] = levels[i][LEV]
    for name, (origin, prompt, field, flag) in ASTRA_TASKS.items():
        folder = Path("results/analysis") / (Path("severity-override/20261207-astra-ultra/tune") / name
                                             if phase == "tune" else Path(origin) / phase)
        meta = inputs.read(folder / "manifest.json")
        if phase == "tune":
            check(meta["folds"] == [0,1] and meta["prompt"] == prompt + "@tfidf-k10", "Wrong tuning prompt")
        else:
            check(meta["split"] == phase and meta["prompts"]["baseline"] == prompt, "Wrong evaluation prompt")
        if phase == "dev":
            indices = by_id(inputs.source(folder / "input-index.jsonl"))
            preds = by_id(inputs.source(folder / "baseline.jsonl"))
            check(indices.keys() == preds.keys() == X.keys(), "Development IDs changed")
            for i,x in X.items():
                shots = indices[i]["shot_ids"]
                check(len(shots) == len(set(shots)) == 10 and set(shots) <= inputs.folds.keys(),
                      "Development example outside training set")
                x["astra_"+name] = preds[i][field]
        raw = {}
        for r in load_jsonl(inputs.source(folder / "raw_responses.jsonl")):
            if r["status"] != "ok" or r.get("arm") != (None if phase == "tune" else "baseline"):
                continue
            i = r["example_id"]
            check(i not in raw, "Duplicate successful Astra answer")
            raw[i] = r["output"]
        check(X.keys() <= raw.keys(), "Missing Astra answers")
        for i,x in X.items():
            x["astra_alt_"+name] = alternatives(raw[i], name, flag, x["astra_"+name])


def features(phase):
    """Return {example_id: prediction-only fields} and {repository-relative path: SHA-256}."""
    check(phase in SIZES, "Expected tune, gate or dev")
    inputs = FrozenInputs()
    if phase == "dev":
        X = {i:{} for i in inputs.ids[phase]}
        sources = DEV
    else:
        X = inputs.features(phase)
        sources = held.COMMON | (held.TUNE if phase == "tune" else held.GATE)
        sources.update(domain_z=held.TUNE["domains"], driver_z=held.TUNE["drivers"], plain=held.GATE["plain"])
    check(len(X) == SIZES[phase], "Unexpected group size")
    for name,(model,suffix,field) in sources.items():
        root = Path("results") / model / suffix
        config = inputs.read(root / "config.json")
        check(config["split"] == ("dev" if phase == "dev" else "train-cv"), "Source split mismatch")
        if phase == "tune":
            check("/zero-shot-" in suffix and "@" not in config["prompt"] and not config.get("severity_gate"),
                  "Dynamic retrieval or severity override in tuning features")
        inputs.source(config["prompt_file"])
        check(inputs.files[config["prompt_file"]] == config["prompt_sha256"], "Prompt hash mismatch")
        if name not in next(iter(X.values())):
            data = by_id(inputs.source(root / "predictions.jsonl"))
            check(X.keys() <= data.keys(), "Incomplete source " + name)
            for i,x in X.items():
                x[name] = data[i][field]
    astra_fields(inputs, phase, X)
    fields = {name:src[2] for name,src in sources.items()} | {
        "astra":LEV, "astra_domains":DOM, "astra_drivers":DRV, "astra_alt_domains":DOM, "astra_alt_drivers":DRV}
    for x in X.values():
        check(x.keys() == fields.keys(), "Unexpected features")
        for key,value in x.items():
            field = fields[key]
            if field == INT:
                check(value in INTERVENTIONS, "Unknown intervention")
            else:
                validate_prediction({field:value}, {LEV:"task1", DOM:"task2a", DRV:"task2b"}[field])
    return X, dict(sorted(inputs.files.items()))
