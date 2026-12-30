"""Release and rank checks without network or model calls."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from experiments.combined_release import run as r, ranking as board


class CombinedTest(TestCase):
    def test_active_default(self):
        active = json.loads(r.ACTIVE.read_text())
        self.assertEqual(active, r.active())
        self.assertEqual(active["sources"]["task2a"], "20261230-domain-ablation-v1")
        for s in r.core.SPLITS:
            actual = r.load(s)
            anchor = r.current.combine(s, None)
            expected = r.current.read_domains(r.ablation.directory("candidate", s) / "predictions.jsonl")
            self.assertEqual(expected.keys(), actual.keys())
            for i, record in actual.items():
                self.assertEqual(record[r.DOM], expected[i])
                for k in r.core.FIXED:
                    self.assertEqual(record[k], anchor[i][k])

    def test_mismatched_manifest(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "alternate"
            path.write_text(json.dumps(dict(r.active(), sha256="0"*64)))
            with patch.object(r, "ACTIVE", path), self.assertRaisesRegex(ValueError, "Active combination changed"):
                r.load("dev")

    def test_no_unknown_split(self):
        with self.assertRaises(ValueError):
            r.load("test")

    def test_replay_changes_only_diagnostic(self):
        rows, _ = r.source("dev")
        before = deepcopy(rows)
        alternatives = r.replay("dev", rows)
        self.assertEqual(rows, before)
        self.assertEqual(alternatives["selected"], alternatives["refresh"])
        self.assertEqual(sum(value != rows[i][r.INT] for i, value in alternatives["plain"].items()), 2)
        self.assertEqual(alternatives["selected"], {i: val[r.INT] for i, val in rows.items()})

    def test_joint_is_order_independent(self):
        raw = {"a": {r.LEV: 2, r.DOM: ["one", "two"], r.DRV: ["b", "c"]}}
        pred = {"a": {r.LEV: 2, r.DOM: ["two", "one"], r.DRV: ["c", "b"], r.INT: "A"}}
        self.assertEqual(r.joint(pred, raw, {"a": "A"})["exact"], 1)
        self.assertEqual(r.joint(pred, raw, {"a": "B"})["exact"], 0)

    def test_exact_dev(self):
        gold = r.lock.indexed(r.ROOT / "data/raw/dev.jsonl")
        ref = {i: r.policy(row) for i,row in gold.items()}
        stats = r.joint(r.load("dev"), gold, ref)
        self.assertEqual((stats["n"], stats["exact"]), (143, 94))
        self.assertEqual(stats["exact"], r.joint(r.current.combine("dev", None), gold, ref)["exact"])


class RankTest(TestCase):
    def test_ties_and_directions(self):
        histogram = {"0.1": 1, "0.20": 2, "0.3": 4}
        self.assertEqual(board.place("0.2", histogram, "asc"), {"rank":2, "last":3, "tied":2})
        self.assertEqual(board.place("0.2", histogram, "desc"), {"rank":5, "last":6, "tied":2})

    def test_equal_task_weights(self):
        result = board.aggregate([["0", "0", "0", "1"]], ["1", "1", "1", "0"])
        self.assertEqual(result["three_tasks"]["rank"], 2)
        self.assertEqual(result["four_metrics"]["tied"], 2)

    def test_replace_previous_submission(self):
        snapshot = json.loads((board.BOARD / "snapshot.json").read_text())
        expected = json.loads((board.BOARD / "ranks.json").read_text())
        metrics = json.loads((r.OUT / "dev/summary.json").read_text())["metrics"]
        result = board.estimate(snapshot, metrics)
        self.assertEqual(expected["snapshot"], r.lock.digest(board.BOARD / "snapshot.json"))
        self.assertEqual(result["per_task"], expected["per_task"])
        self.assertEqual(result["unofficial"], expected["unofficial"])
        for task, data in result["per_task"].items():
            self.assertEqual(data["estimated"]["n"], data["published_n"] + int(data["public"] is None))
        self.assertEqual(result["unofficial"]["three_tasks"]["rank"], 8)

    def test_public_capture_has_no_peer_names(self):
        snapshot = json.loads((board.BOARD / "snapshot.json").read_text())
        for vector in snapshot["shared_scores"]:
            self.assertEqual(len(vector), 4)
            for item in vector:
                self.assertTrue(board.Decimal(item).is_finite())
