"""Active Task 2a entry point. Exercise all writes in temporary directories only."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from experiments.domain_lock import core, current
from experiments.domain_lock.core import DOM, DRV, INT, LEV
from common import DOMAINS, DRIVERS


class CurrentTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.file = self.tmp / "predictions.jsonl"
        self.dest = self.tmp / "run"
        for guard in (patch.object(core, "freeze", side_effect=AssertionError("No lock writes")),
                      patch.object(core.review.run, "send", side_effect=AssertionError("No remote requests")),
                      patch.object(core, "evaluator_run", side_effect=AssertionError("No scoring"))):
            guard.start()
            self.addCleanup(guard.stop)

    def write(self, domains):
        self.file.write_text("".join(json.dumps({"example_id": i, DOM: labels}) + "\n"
                                     for i, labels in domains.items()), encoding="utf-8")

    def test_read_only_verification_by_default_and_explicitly(self):
        for argv in ([], ["--verify"]):
            with patch("sys.stdout", new_callable=io.StringIO) as output, patch.object(
                    current, "export", side_effect=AssertionError("Unexpected export")):
                current.main(argv)
            result = json.loads(output.getvalue())
            self.assertEqual(result["run_id"], core.RUN)
            self.assertEqual(result["sha256"], core.lock.digest(core.MANIFEST))
            self.assertEqual(result["splits"], {"gate": 253, "dev": 143, "train": 434})

    def test_active_pointer_edit_is_rejected(self):
        info = json.loads(current.ACTIVE.read_text())
        path = self.tmp / "ACTIVE.json"
        with patch.object(current, "ACTIVE", path):
            for k, v in (("sha256", "different"), ("policy", "other"), ("task2a", "candidate"),
                         ("source", "new"), ("fixed", [LEV, INT]), ("branch", "alternate")):
                path.write_text(json.dumps(info | {k: v}))
                with self.assertRaisesRegex(ValueError, "Active configuration changed"):
                    current.combine("dev", None)

    def test_manifest_drift_detected_before_dependent_files_are_read(self):
        path = self.tmp / core.MANIFEST.relative_to(core.ROOT)
        path.parent.mkdir(parents=True)
        path.write_bytes(core.MANIFEST.read_bytes() + b" ")
        with patch.object(current, "ROOT", self.tmp), patch.object(core, "MANIFEST", path), patch.object(
                core, "manifest", side_effect=AssertionError("Should reject the digest first")):
            with self.assertRaisesRegex(ValueError, "Lock digest mismatch"):
                current.export("gate", self.dest)
        self.assertFalse(self.dest.exists())

    def test_baseline_and_assembly_match_existing_per_split_outputs(self):
        for split in core.SPLITS:
            domains = current.baseline(split)
            self.assertEqual(domains, core.baseline(split))
            self.assertEqual(current.combine(split, None), core.combine(split, domains))
            changed = {i: [DOMAINS[-1]] if d != [DOMAINS[-1]] else [DOMAINS[0]] for i, d in domains.items()}
            result = current.combine(split, changed)
            expected = core.base_rows(split)
            self.assertEqual(result.keys(), expected.keys())
            for i, row in result.items():
                self.assertEqual(set(row), {LEV, DRV, INT, DOM})
                self.assertEqual(row[DOM], changed[i])
                self.assertNotEqual(row[DOM], domains[i])
                self.assertTrue(all(row[k] == expected[i][k] for k in core.FIXED))

    def test_mutable_labels_are_not_shared_with_inputs_or_other_ids(self):
        common = {DOM: [DOMAINS[-1]], DRV: [DRIVERS[-1]], LEV: 1, INT: "Proceed"}
        base = {"a": common, "b": common}
        domains = dict.fromkeys(base, [DOMAINS[0]])
        with patch.object(core, "base_rows", return_value=base):
            result = current.combine("dev", domains)
            result["a"][DOM].append(DOMAINS[1])
            result["a"][DRV].clear()
            self.assertEqual(base["a"][DRV], [DRIVERS[-1]])
            self.assertEqual(result["b"][DRV], [DRIVERS[-1]])
            self.assertEqual(result["b"][DOM], [DOMAINS[0]])
            self.assertEqual(domains["a"], [DOMAINS[0]])
            original = current.baseline("dev")
            original["a"].clear()
            self.assertEqual(common[DOM], [DOMAINS[-1]])
            self.assertEqual(original["b"], [DOMAINS[-1]])

    def test_official_2a_aliases_numeric_codes_and_bom(self):
        self.write({"x": [" PHYSICAL__Health ", 2], "y": ["11"], "z": ["ＩＮＦＯ-QUALITY"]})
        self.file.write_bytes(b"\xef\xbb\xbf" + self.file.read_bytes())
        self.assertEqual(current.read_domains(self.file), {"x": list(DOMAINS[:2]), "y": [DOMAINS[-1]],
                                                           "z": [DOMAINS[6]]})

    def test_pinned_official_normalizer(self):
        changed = self.tmp / "metrics.py"
        changed.write_text("raise AssertionError('never execute an unverified evaluator')")
        with patch.object(current, "OFFICIAL", changed):
            with self.assertRaisesRegex(ValueError, "Unexpected official evaluator"):
                current.read_domains(self.file)

    def test_normalized_duplicates_invalid_values_and_exclusive_label(self):
        for labels in ([], [0], [12], [True], [1.0], ["unknown"], [1, "HEALTH"], ["nmh", 2], [1, 2, 3]):
            self.write({"x": labels})
            with self.subTest(labels=labels), self.assertRaises(ValueError):
                current.export("dev", self.dest, self.file)
            self.assertFalse(self.dest.exists())

    def test_duplicate_keys_ids_blanks_and_fixed_field_injection(self):
        row = {"example_id": "x", DOM: [1]}
        invalid = ["", "[]", '{"example_id":"x","risk_domains":[1],"risk_domains":[2]}',
                   json.dumps(row) + "\n" + json.dumps(row), json.dumps(row | {"example_id": " "})]
        invalid.extend(json.dumps(row | {k: "injected"}) for k in (*core.FIXED, "comment"))
        for content in invalid:
            self.file.write_text(content)
            with self.assertRaises(ValueError):
                current.read_domains(self.file)

    def test_missing_foreign_or_wrong_split_ids_do_not_create_output(self):
        domains = current.baseline("dev")
        for wrong in ({"foreign": [1]}, dict(list(domains.items())[1:]), current.baseline("gate")):
            self.write(wrong)
            with self.assertRaisesRegex(ValueError, "Mismatched domain IDs"):
                current.export("dev", self.dest, self.file)
            self.assertFalse(self.dest.exists())

    def test_cli_imports_reordered_rows_and_preserves_all_three_fixed_fields(self):
        rows = core.base_rows("dev")
        self.write({i: ["security", 2] for i in reversed(list(rows))})
        with patch("sys.stdout", new_callable=io.StringIO) as output:
            current.main(["--split", "dev", "--task2a", str(self.file), "--out", str(self.dest)])
        saved = self.dest / "combined.jsonl"
        self.assertEqual(Path(output.getvalue().strip()), saved)
        actual = core.lock.indexed(saved)
        self.assertEqual(list(actual), sorted(rows))
        for i, row in actual.items():
            self.assertEqual(row["example_id"], i)
            self.assertEqual(row[DOM], [DOMAINS[2], DOMAINS[1]])
            self.assertTrue(all(row[k] == rows[i][k] for k in core.FIXED))

    def test_default_export_matches_pinned_bytes_and_never_overwrites(self):
        path = current.export("gate", self.dest)
        original = (core.SOURCE / "gate/combined.jsonl").read_bytes()
        self.assertEqual(path.read_bytes(), original)
        for blocked in (self.dest, self.tmp, path):
            with self.assertRaises(FileExistsError):
                current.export("gate", blocked)
        self.assertEqual(path.read_bytes(), original)

    def test_cli_refuses_ambiguous_paths(self):
        for argv in (["--verify", "--out", str(self.dest)], ["--out", str(self.dest)],
                     ["--split", "train"], ["--split", "dev", "--task2a", str(self.file)]):
            with patch("sys.stderr", new_callable=io.StringIO), self.assertRaises(SystemExit) as exc:
                current.main(argv)
            self.assertNotEqual(exc.exception.code, 0)
            self.assertFalse(self.dest.exists())
