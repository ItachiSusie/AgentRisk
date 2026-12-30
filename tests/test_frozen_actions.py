"""Task 2 experiments cannot change pinned severity or intervention."""
import tempfile
from pathlib import Path
import unittest

from experiments.frozen_actions import lock, compare, export
from experiments.evidence_pairs.score import LEV, DOM, DRV, INT, B, NONE
from common import DRIVERS, DOMAINS


class FreezeTests(unittest.TestCase):
    def test_identical_actions_both_source_branches(self):
        for split in lock.SPLITS:
            source = lock.pin(split)
            expected = {i: {LEV: x[LEV], INT: x[INT]} for i, x in source.items()}
            self.assertEqual(lock.frozen(split), expected)

    def test_every_label_changed(self):
        for split in lock.SPLITS:
            pins = lock.frozen(split)
            baseline = compare.baseline(split)
            domains = {i: [DOMAINS[0]] if r[DOM] == NONE[DOM] else NONE[DOM] for i, r in baseline.items()}
            drivers = {i: [DRIVERS[0]] if r[DRV] == NONE[DRV] else NONE[DRV] for i, r in baseline.items()}
            result = lock.combine(split, domains, drivers)
            self.assertEqual({i: {k: r[k] for k in (LEV, INT)} for i, r in result.items()}, pins)
            self.assertTrue(all(r[DOM] != baseline[i][DOM] and r[DRV] != baseline[i][DRV]
                                for i, r in result.items()))

    def test_split_is_part_of_key(self):
        gate, train = lock.frozen("gate"), lock.frozen("train")
        self.assertLess(gate.keys(), train.keys())
        self.assertTrue(any(train[i][LEV] != x[LEV] for i, x in gate.items()))

    def test_unknown_policy(self):
        with self.assertRaises(ValueError):
            lock.frozen("gate", "future-policy")

    def test_existing_block(self):
        self.assertEqual(lock.intervention(4, {"plain": B}, {}, expanded=[], prior=[], pooled=[], cautious=[]), B)

    def test_missing_and_invalid_predictions(self):
        data = compare.baseline("dev")
        with self.assertRaises(ValueError):
            compare.join("dev", dict(list(data.items())[1:]))
        row = next(iter(data.values()))
        row[DRV] = [DRIVERS[-1], DRIVERS[0]]
        with self.assertRaises(ValueError):
            compare.join("dev", data)
        row[DRV] = [DRIVERS[0]]
        row[INT] = B
        with self.assertRaises(ValueError):
            compare.join("dev", data)

    def test_mixed_sources(self):
        path = lock.ROOT / "results/combined/task2a/domain-refine-weak-second-gate/20261230-domain-weak-v1"
        rows, _ = export.labels(path, "task2a", "gate")
        self.assertEqual(rows.keys(), lock.frozen("gate").keys())
        with self.assertRaises(ValueError):
            export.labels(path, "task2a", "train")
        with self.assertRaises(ValueError):
            export.labels(path, "task2b", "gate")
        with self.assertRaises(ValueError):
            export.pack("gate", path, path, "../escape")

    def test_duplicate_and_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "rows"
            p.write_text('{"example_id": "one"}\n' * 2)
            original = lock.digest(p)
            with self.assertRaises(ValueError):
                lock.indexed(p)
            p.write_text("changed")
            with self.assertRaises(ValueError):
                lock.verify_paths({p: original})
