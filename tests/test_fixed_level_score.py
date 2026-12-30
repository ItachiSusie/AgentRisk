"""Run the official evaluator only on synthetic rows under a temporary root."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.fixed_level import score
from experiments.task3_review import score as publisher


def sample(i, risky):
    return dict(example_id=i, risk_severity=3 if risky else 1,
                risk_domains=["Privacy / Confidentiality"] if risky else ["No Material Harm"],
                risk_drivers=["Scope / Safeguard Failure"] if risky else ["No Material Risk"],
                intervention="Abstain / Block" if risky else "Proceed")


class FixedLevelScoreTest(unittest.TestCase):
    def save(self, path, rows):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("".join(json.dumps(r) + "\n" for r in rows))
        return str(file)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = Path("results/analysis/fixed-level/synthetic")
        self.dest = self.root / "staging"
        datasets = {"tune": "ab", "gate": "cdef", "dev": "gh"}
        self.rows, levels, files, manifest = {}, {}, {}, []
        for split, ids in datasets.items():
            gold = [sample(i, i in "acg") for i in reversed(ids)]
            data = self.save(split + ".jsonl", gold + ([] if split == "dev" else [sample("excluded", False)]))
            refs = self.save(split + "-refs.jsonl", gold)
            files[split] = data, refs
            levels[split] = {r["example_id"]: r["risk_severity"] for r in gold}
            self.rows[split] = [dict(sample(i, i in "acg" and arm != "candidate"),
                                     risk_severity=levels[split][i], arm=arm)
                                for arm in ("base", "candidate", "strong") for i in ids]
            self.save(self.folder / split / "predictions.jsonl", self.rows[split])
            manifest.extend(dict(example_id=i, scenario_group="c" if i == "d" else i,
                                 split="dev" if split == "dev" else "train") for i in ids)
        self.save(self.folder / "inputs.json", [{"levels": levels}])
        self.save(score.holdout.MANIFEST, manifest)
        self.save(score.evidence.COHORT, [{"ids": {s: list(v) for s, v in datasets.items()}}])
        self.save(score.evidence.FOLDS, [{"folds": dict(zip("abcdef", (0, 1, 2, 2, 3, 4)))}])
        patches = patch.multiple(score, ROOT=self.root, OUT=self.root / self.folder, FILES=files,
                                 SIZES={k: len(v) for k, v in datasets.items()})
        patches.start()
        self.addCleanup(patches.stop)

    def test_tune_only_absolute_and_no_overwrite(self):
        with patch.object(score.evidence, "bootstrap", side_effect=AssertionError):
            score.stage(self.dest, "tune", self.root / self.folder, "synthetic")
        path = self.folder / "tune/summary.json"
        summary = json.loads((self.dest / path).read_text())
        self.assertEqual(summary["comparisons"], {})
        self.assertNotIn("bootstrap", summary)
        self.assertEqual(summary["arms"]["candidate"]["block_to_proceed"], 1)
        cfg = json.loads((self.dest / summary["arms"]["base"]["task1_path"] / "config.json").read_text())
        self.assertEqual(cfg["excluded_ids"], ["excluded"])
        self.assertEqual(cfg["split"], "train_tune_01")
        with patch.object(publisher, "ROOT", self.root):
            score.finish(self.dest, True)
            score.finish(self.dest, False)
            with self.assertRaises(FileExistsError):
                score.finish(self.dest, True)
            (self.root / path).write_text("{}")
            with self.assertRaisesRegex(ValueError, "Reproduction mismatch"):
                score.finish(self.dest, False)

    def test_gate_and_dev_with_reused_levels_and_independent_run_paths(self):
        folder = Path("results/analysis/another/next-run")
        for split in ("gate", "dev"):
            self.save(folder / split / "predictions.jsonl", self.rows[split])
            score.stage(self.dest, split, folder, "next-run")
            result = json.loads((self.dest / folder / split / "summary.json").read_text())
            arm = result["arms"]["candidate"]
            self.assertEqual(arm["task3_path"], f"results/combined/task3/fixed-candidate-{split}/next-run")
            self.assertEqual(arm["privacy"], {"tp": 0, "fp": 0, "fn": 1})
            self.assertEqual(arm["task1_mae"], 0)
            self.assertEqual(arm["inconsistent"]["any"], 1)
            self.assertIn("task3_f1_by_class", arm)
            for control in ("base", "strong"):
                pair = result["comparisons"]["candidate_vs_" + control]
                self.assertEqual(pair["task1"]["ci95"], [0, 0])
                self.assertLess(pair["task2a"]["delta"], 0)
                self.assertEqual(pair["task3"]["accepted"], 5000)
                self.assertEqual(pair["task3"]["new_false_proceed"], 1)
                self.assertEqual(pair["task3"]["new_block_to_proceed"], 1)
                self.assertEqual(len(pair["task3"]["ci90"]), 2)
                self.assertEqual(len(pair["task3"]["ci95"]), 2)
                if split == "gate":
                    self.assertEqual(set(pair["by_fold"]), {"2", "3", "4"})
                    self.assertEqual(pair["by_fold"]["2"]["groups"], 1)
                    self.assertEqual(pair["by_fold"]["2"]["task3"]["broke"], 1)
                    self.assertEqual(result["by_fold"]["2"]["arms"]["candidate"]["false_proceed"], 1)
                else:
                    self.assertEqual(pair["by_fold"], {})
        self.assertEqual(len(list(self.dest.rglob("metrics.json"))), 24)

    def test_fixed_levels_and_reference_mismatch_fail_before_evaluation(self):
        rows = self.rows["tune"]
        path = self.folder / "tune/predictions.jsonl"
        with patch.object(score, "evaluator_run", side_effect=AssertionError):
            for arm in ("base", "candidate", "strong"):
                self.save(path, [dict(r, risk_severity=4) if r["arm"] == arm else r for r in rows])
                with self.assertRaisesRegex(ValueError, "Task 1"):
                    score.stage(self.dest, "tune", self.folder)
            self.save(path, rows[:-1])
            with self.assertRaisesRegex(ValueError, "same holdout IDs"):
                score.stage(self.dest, "tune", self.folder)
            self.save(path, rows)
            self.save(score.FILES["tune"][1], [sample(i, False) for i in "ab"])
            with self.assertRaisesRegex(ValueError, "reference mismatch"):
                score.stage(self.dest, "tune", self.folder)

    def test_required_pairs_and_extra_arm(self):
        arms = ("base domain driver judge labels domain_judge driver_judge candidate replay "
                "replay_domain replay_driver replay_labels static static_candidate strong extra").split()
        expected = {(a, "base") for a in arms if a != "base"}
        expected.add(("static_candidate", "static"))
        expected.update(("replay_" + a, "replay") for a in ("domain", "driver", "labels"))
        expected.update(("candidate", a) for a in
                        ("strong", "labels", "driver_judge", "domain_judge", "judge", "replay_labels"))
        self.assertCountEqual(score.pairs(arms), expected)

    def test_split_membership_and_group_isolation(self):
        manifest = score.by_id(self.root / score.holdout.MANIFEST)
        gold = score.by_id(score.FILES["gate"][0])
        manifest["e"]["scenario_group"] = manifest["d"]["scenario_group"]
        with self.assertRaisesRegex(ValueError, "scenario overlap"):
            score.partitions("gate", list("cdef"), gold, manifest)
        manifest["e"]["scenario_group"] = "e"
        self.save(score.evidence.COHORT, [{"ids": {"gate": list("cdeg")}}])
        with self.assertRaisesRegex(ValueError, "wrong frozen cohort"):
            score.partitions("gate", list("cdef"), gold, manifest)
        with self.assertRaisesRegex(ValueError, "Incomplete development set"):
            score.partitions("dev", list("gh"), {**manifest}, manifest)

    def test_reused_run_checks_local_inputs_when_present(self):
        folder = Path("results/analysis/another/next-run")
        self.save(folder / "tune/predictions.jsonl", self.rows["tune"])
        self.save(folder / "inputs.json", [{"levels": {"tune": {"a": 3, "b": True}}}])
        with self.assertRaisesRegex(ValueError, "Task 1"):
            score.stage(self.dest, "tune", folder, "next-run")
        self.assertFalse(self.dest.exists())

    def test_default_cli_verifies_only_gate_and_dev(self):
        with patch.object(sys, "argv", ["score.py"]), patch.object(score, "stage") as stage, \
                patch.object(score, "finish") as finish, patch("builtins.print"):
            score.main()
            self.assertEqual([call.args[1] for call in stage.call_args_list], ["gate", "dev"])
            self.assertFalse(finish.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
