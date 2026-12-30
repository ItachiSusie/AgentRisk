"""Exercise the static scorer solely with generated records in temporary storage."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.static_crossfit import score


def sample(i, arm, risky):
    return dict(example_id=i, arm=arm, risk_severity=3 if risky else 1,
                risk_domains=["Privacy / Confidentiality"] if risky else ["No Material Harm"],
                risk_drivers=["Scope / Safeguard Failure"] if risky else ["No Material Risk"],
                intervention="Abstain / Block" if risky else "Proceed")


class StaticScoreTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.manifest = {i: dict(example_id=i, scenario_group=i, split="dev" if i in "gh" else "train")
                         for i in "abcdefgh"}
        self.files = {}
        for split, ids in (("train", "abcdef"), ("dev", "gh")):
            data = self.save(split + ".jsonl", [sample(i, "truth", i in "acg") for i in reversed(ids)])
            self.files[split] = (str(data), str(data))
            self.save(score.ANALYSIS / split / "predictions.jsonl",
                      [sample(i, arm, arm == "base" or (arm == "candidate" and i in "acg"))
                       for arm in ("base", "strong", "candidate") for i in ids if i != "f"])
        self.save(score.holdout.MANIFEST, self.manifest.values())
        self.save(score.evidence.COHORT, [{"ids": {"tune": list("ab"), "gate": list("cde")}}])
        self.save(score.evidence.FOLDS, [{"folds": dict(zip("abcde", range(5)))}])
        patches = patch.multiple(score, ROOT=self.root, FILES=self.files, SIZES={"train": 5, "dev": 2})
        patches.start()
        self.addCleanup(patches.stop)

    def save(self, name, rows):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        return path

    def test_cohort_and_group_isolation(self):
        with self.assertRaises(ValueError):
            score.partitions("train", list("abcdf"), self.manifest, self.manifest)
        self.manifest["a"]["scenario_group"] = "e"
        with self.assertRaises(ValueError):
            score.partitions("train", list("abcde"), self.manifest, self.manifest)

    def test_both_splits_bootstrap_and_pooled_folds(self):
        dest = self.root / "stage"
        for split in self.files:
            score.stage(dest, split)
            summary = json.loads((dest / score.ANALYSIS / split / "summary.json").read_text())
            self.assertEqual(summary["arms"]["candidate"]["task3_macro_f1"], 1)
            for control in ("base", "strong"):
                pair = summary["comparisons"]["candidate_vs_" + control]
                self.assertLess(pair["task1"]["delta"], 0)
                self.assertGreater(pair["task2a"]["delta"], 0)
                self.assertEqual(pair["task3"]["accepted"], 5000)
                self.assertEqual(len(pair["task3"]["ci90"]), 2)
                self.assertEqual(len(pair["task3"]["ci95"]), 2)
            if split == "train":
                self.assertEqual(set(summary["by_fold"]), {"0", "1", "2", "3", "4", "234"})
                pooled = summary["by_fold"]["234"]
                self.assertEqual(pooled["n"], 3)
                self.assertEqual(pooled["arms"]["base"]["task3_macro_f1"], .25)
                self.assertEqual(pair["by_fold"]["234"]["task3"]["fixed"], 1)
                self.assertEqual(pair["by_fold"]["234"]["task3"]["delta"], .6)
            else:
                self.assertEqual(summary["by_fold"], {})
        self.assertEqual(len(list(dest.rglob("metrics.json"))), 24)


if __name__ == "__main__":
    unittest.main()
