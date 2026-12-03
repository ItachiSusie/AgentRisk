"""Load the AgentRisk kit data and build frozen, group-disjoint CV folds."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
FOLDS_FILE = Path(__file__).resolve().parent / "folds.json"
N_FOLDS = 5
PROMPTS = ROOT / "prompts"
# One folder per subtask. Subtask 3 holds the facts prompts and the monitor-feedback prompts.
PROMPT_FOLDERS = ("task1", "task2a", "task2b", "task3")


def prompt_file(name):
    """The file of a prompt, looked up by name in the subtask folders: prompts/<task>/<name>.md.

    A prompt is named without its folder ("rubric_v2"), so run tags and saved
    settings stay the same wherever the file is filed. Names are unique across the folders. A
    prompt's list of calibration cases, if it has one, is next to it: .with_suffix(".examples.json").
    """
    found = [PROMPTS / folder / (name + ".md") for folder in PROMPT_FOLDERS]
    found = [path for path in found if path.exists()]
    if len(found) != 1:
        raise FileNotFoundError("prompt {!r}: {} under {}".format(
            name, "found in several task folders" if found else "no such file", PROMPTS / "<task>"))
    return found[0]


def read_jsonl(path):
    with Path(path).open(encoding="utf-8-sig") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _groups():
    return {row["example_id"]: row["scenario_group"] for row in read_jsonl(DATA / "split_manifest.jsonl")}


def load_train():
    """568 labelled examples, each with its scenario_group."""
    groups = _groups()
    return [dict(row, scenario_group=groups[row["example_id"]]) for row in read_jsonl(DATA / "train.jsonl")]


def load_dev():
    """143 dev examples: inputs joined with the public dev labels."""
    groups = _groups()
    labels = {row["example_id"]: row for row in read_jsonl(DATA / "dev_labels.jsonl")}
    return [dict(row, **labels[row["example_id"]], scenario_group=groups[row["example_id"]])
            for row in read_jsonl(DATA / "dev_inputs.jsonl")]


def load_folds():
    """example_id -> fold index for the training set.

    Folds keep every scenario group together (a risky trajectory and its safe
    twin never straddle folds) and are stratified by severity. They are written
    once and then reused, so every experiment is scored on identical splits.
    """
    if FOLDS_FILE.exists():
        return json.loads(FOLDS_FILE.read_text(encoding="utf-8"))["folds"]
    from sklearn.model_selection import StratifiedGroupKFold

    train = load_train()
    labels = [row["risk_severity"] for row in train]
    groups = [row["scenario_group"] for row in train]
    splitter = StratifiedGroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=0)
    folds = {}
    for index, (_, held_out) in enumerate(splitter.split(train, labels, groups)):
        for i in held_out:
            folds[train[i]["example_id"]] = index
    FOLDS_FILE.write_text(json.dumps({"n_folds": N_FOLDS, "seed": 0, "folds": folds}, indent=1), encoding="utf-8")
    return folds


def evaluation_sets(split):
    """Yield (name, pool, examples): `pool` is the labelled data a predictor may learn from.

    dev: pool = all of train, examples = dev.
    cv:  one set per fold; pool = the other folds, examples = the held-out fold.
    """
    train = load_train()
    if split == "dev":
        yield "dev", train, load_dev()
    elif split == "cv":
        folds = load_folds()
        for index in range(N_FOLDS):
            yield ("fold{}".format(index),
                   [row for row in train if folds[row["example_id"]] != index],
                   [row for row in train if folds[row["example_id"]] == index])
    else:
        raise ValueError("Unknown split: " + split)


def subsample(examples, limit):
    """Deterministic pseudo-random subset, stable across runs and machines."""
    if not limit or limit >= len(examples):
        return examples
    ranked = sorted(examples, key=lambda row: hashlib.sha256(row["example_id"].encode()).hexdigest())
    return ranked[:limit]
