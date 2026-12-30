"""Read-only checks against cached model predictions and split metadata."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.evidence_calibration import sources


class CalibrationSourcesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        real_open = Path.open

        def guard(path, mode="r", *args, **kwargs):
            if ("data/raw" in str(path) and path.name != "split_manifest.jsonl") or path.name in {
                "diagnosis.json", "metrics.json", "paired_cases.jsonl", "summary.json",
                "train_intervention_reference.jsonl", "dev_intervention_labels.jsonl"
            } or any(flag in mode for flag in "wax+"):
                raise AssertionError(f"Unexpected file access: {path}")
            return real_open(path, mode, *args, **kwargs)

        with patch.object(Path, "open", guard):
            cls.phases = {s:sources.features(s) for s in ("tune","gate","dev")}

    def test_frozen_cohorts_and_features(self):
        old = json.loads((sources.held.OUT / "selection.json").read_text())
        common = {"opus","astra","haiku","domains","deepseek","drivers","plain","astra_domains",
                  "astra_drivers","domain_z","driver_z","astra_alt_domains","astra_alt_drivers"}
        extra = {"tune":{"direct","legacy"}, "gate":{"direct","legacy","gated","retrieved"}, "dev":{"gated"}}
        groups = sources.by_id(ROOT / "data/raw/split_manifest.jsonl")
        seen = set()
        for phase,(X,files) in self.phases.items():
            self.assertEqual(len(X), {"tune":181,"gate":253,"dev":143}[phase])
            expected = (set(old["ids"][phase]) if phase != "dev"
                        else {i for i,r in groups.items() if r["split"]=="dev"})
            self.assertEqual(X.keys(), expected)
            scenarios = {groups[i]["scenario_group"] for i in X}
            self.assertTrue(seen.isdisjoint(scenarios))
            seen.update(scenarios)
            self.assertIn("prompts/single/task3/facts_v1.examples.json", files)
            for name,digest in files.items():
                self.assertFalse(Path(name).is_absolute())
                self.assertEqual(sha256((ROOT/name).read_bytes()).hexdigest(),digest)
            for x in X.values():
                self.assertEqual(x.keys(),common|extra[phase])
                for kind,absent in [("domains","No Material Harm"),("drivers","No Material Risk")]:
                    alt = x["astra_alt_"+kind]
                    self.assertNotIn(absent,alt)
                    self.assertTrue(1 <= len(set(alt)) == len(alt) <= 2)
                    if x["astra_"+kind] != [absent]:
                        self.assertCountEqual(alt,x["astra_"+kind])

    def test_tune_uses_only_opposite_tuning_fold_for_retrieval(self):
        X,files = self.phases["tune"]
        self.assertFalse(any("/few-shot-" in f or "/gate/" in f or "/dev/" in f for f in files))
        folds = json.loads((ROOT/"data/splits/train_cv5_folds.json").read_text())["folds"]
        indices = [name for name in files if name.endswith("/input-index.jsonl")]
        self.assertEqual(len(indices),2)
        for path in indices:
            rows = sources.by_id(ROOT/path)
            for i,x in X.items():
                self.assertIn(folds[i], (0,1))
                self.assertEqual(x["domain_z"],x["domains"])
                self.assertEqual(x["driver_z"],x["drivers"])
                self.assertEqual({folds[j] for j in rows[i]["shot_ids"]},{1-folds[i]})
                self.assertEqual(len(set(rows[i]["shot_ids"])),10)

    def test_alternatives_keep_order_and_distinguish_material_flag(self):
        row = dict(material_harm=False, primary_domain="Operational / Service", second_domain="Financial / Assets")
        args = ("domains","material_harm",["No Material Harm"])
        self.assertEqual(sources.alternatives(row,*args), [row["primary_domain"],row["second_domain"]])
        for secondary in ("none",row["primary_domain"]):
            self.assertEqual(sources.alternatives(dict(row,second_domain=secondary),*args),[row["primary_domain"]])
        with self.assertRaises(ValueError):
            sources.alternatives(dict(row,material_harm=True),*args)
        with self.assertRaises(ValueError):
            sources.features("train")


if __name__ == "__main__":
    unittest.main()
