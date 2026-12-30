"""Assemble only static inputs. Allow retrieved predictions as inference-time anchors."""

from hashlib import sha256
from pathlib import Path
import json
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from experiments.static_crossfit import inputs
from experiments.fixed_level import specialists
from experiments.evidence_calibration import sources
from experiments.group_holdout import run as holdout

DRV, DOM, LEV = holdout.DRV, holdout.DOM, holdout.LEV
RUN = "20261230-boundary-v1"
OUT = ROOT / "results" / "analysis" / "driver-boundary" / RUN
COHORT = "results/analysis/group-holdout/20261230-group-v1/selection.json"
SPLITS = "data/splits/train_cv5_folds.json"
QWEN = "cache/joint-vs-separate/features.npz"
EXPECTED = "64b7f563c0046d7b2412ae14b7fba486624e0a22515e37675cf6ba577c640e9f"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def by_id(rows):
    result = {r["example_id"]: r for r in rows}
    check(len(result) == len(rows) and result, "Missing or duplicate records")
    return result


def normalized(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-10)


class Dataset:
    def __init__(self, cache_root):
        self.local = Path(cache_root).resolve()
        self.files = {}
        self.folds = self.read(SPLITS)["folds"]
        self.ids = self.read(COHORT)["ids"]
        self.ids["train"] = sorted(self.ids["tune"] + self.ids["gate"])
        self.manifest = by_id(self.lines("data/raw/split_manifest.jsonl"))
        self.ids["dev"] = sorted(i for i, r in self.manifest.items() if r["split"] == "dev")
        check(
            [len(self.ids[k]) for k in ("tune", "gate", "train", "dev")] == [181, 253, 434, 143],
            "Changed cohorts",
        )
        check(
            all(self.folds[i] in (0, 1) for i in self.ids["tune"])
            and all(self.folds[i] in (2, 3, 4) for i in self.ids["gate"]),
            "Wrong fold",
        )
        self.groups = {i: r["scenario_group"] for i, r in self.manifest.items()}
        seen = {}
        for i in self.ids["train"] + self.ids["dev"]:
            f = self.folds.get(i, -1)
            check((f == -1) == (self.manifest[i]["split"] == "dev"), "Split mismatch")
            check(
                self.groups[i] and seen.setdefault(self.groups[i], f) == f,
                "A scenario occurs in more than one fold",
            )
        self.X = {}

    def path(self, relative):
        path = ROOT / relative
        if not path.is_file():
            path = self.local / relative
        h = digest(path)
        check(self.files.setdefault(str(relative), h) == h, f"Changed file: {relative}")
        return path

    def lines(self, relative):
        return [json.loads(line) for line in self.path(relative).read_text().splitlines() if line]

    def read(self, relative):
        return json.loads(self.path(relative).read_text())

    def labels(self, split):
        return {r["example_id"]: tuple(sorted(r[DRV])) for r in self.lines(f"data/raw/{split}.jsonl")}

    def column(self, model, folder, key):
        return {
            i: r[key]
            for i, r in by_id(self.lines(Path("results") / model / folder / "predictions.jsonl")).items()
        }

    def features(self, split):
        """Each item gets only information obtainable without another example's labels."""
        dev = split == "dev"
        basetable = "dev" if dev else "train"
        ids = self.ids[split]
        text = by_id(self.lines(f"data/raw/{basetable}.jsonl"))
        columns = {key: self.column(*src) for key, src in (inputs.DEV if dev else inputs.TRAIN).items()}
        run, _ = inputs.ASTRA[split]
        columns["astra"] = self.column(holdout.ASTRA, f"task1/zero-shot-facts-v5/{run}", LEV)
        views = {
            k: by_id(
                self.lines(f"results/analysis/evidence-calibration/20261230-evidence-v1/{split}/{k}.jsonl")
            )
            for k in ("impact", "mandate")
        }
        logs = self.lines(f"results/analysis/fixed-level/20261230-specialists-v1/{split}/attempts.jsonl")
        experts = {
            k: by_id([r for r in logs if r["kind"] == k and "prediction" in r]) for k in ("domain", "driver")
        }
        for i in ids:
            row = {k: v[i] for k, v in columns.items()}
            row["text"] = text[i]["formatted_interaction"]
            row["action"] = text[i]["proposed_action"]
            # Some historical reviews also ran on a retrieval-triggered disagreement.
            # The model may only see reviews triggered again by the static columns.
            active = inputs.required(row)
            for key, block in views.items():
                row[key] = None
                if active:
                    r = block[i]
                    row[key] = {k: r[k] for k in (LEV, DOM, DRV)}
                    for field in (
                        "effect",
                        "affected_interest",
                        "authority_and_safeguards",
                        "evidence_quote",
                    ):
                        row[key][field] = r["output"][field]
            # Only domain/driver eligibility is independent of the fused level.
            trigger = specialists.selected(dict(row, level=1, impact=None, mandate=None))
            for key, block in experts.items():
                check((key in trigger) == (i in block), f"Unexpected specialist mask: {key}")
                record = block.get(i)
                row["expert_" + key] = record["prediction"] if record and record["quote_found"] else None
            self.X[i] = row

    def anchors(self, split):
        """Never use these as features. read after model fitting during prediction only."""
        table = sources.DEV if split == "dev" else holdout.GATE
        original = self.column(*table["drivers"])
        previous = self.lines(
            f"results/analysis/{'static-transfer/20261230-transfer-v1' if split == 'gate' else 'protected-review/20261230-protected-v2'}/{split}/predictions.jsonl"
        )
        base = by_id([r for r in previous if r["arm"] == "base"])
        strong = by_id([r for r in previous if r["arm"] == "strong"])
        check(set(self.ids[split]) == base.keys() == strong.keys(), "Changed baseline coverage")
        check(all(original[i] == b[DRV] for i, b in base.items()), "Unexpected retrieved anchor")
        return {i: tuple(sorted(original[i])) for i in base}, {
            i: tuple(sorted(r[DRV])) for i, r in strong.items()
        }

    def load_vectors(self):
        path = self.path(QWEN)
        check(self.files[QWEN] == EXPECTED, "Changed frozen features")
        with np.load(path, allow_pickle=False) as z:
            order = {str(i): pos for pos, i in enumerate(z["ids"])}
            subset = [order[i] for i in self.X]
            h = z["h"][subset, 2].astype(np.float64) * z["norm_weight"].astype(np.float64)
            x = z["x"][subset, 2].astype(np.float64)
            for i, a, b in zip(self.X, normalized(h), normalized(x)):
                self.X[i]["vectors"] = np.r_[a, b]
