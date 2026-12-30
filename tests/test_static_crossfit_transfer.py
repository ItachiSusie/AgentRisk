"""Check opt-in adapter and guarded routing with synthetic features."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.static_crossfit import apply_level as adapter, transfer
from experiments.evidence_calibration import pool
from experiments.group_holdout.run import LEV, DOM, DRV, INT


class TransferTest(unittest.TestCase):
    def setUp(self):
        self.safe = pool.safe()
        self.alert = pool.complete(3, ["Privacy / Confidentiality"], ["Authorization / Consent Failure"])
        self.x = dict(example_id="demo", opus=1, haiku=1, astra=1, domains=self.safe[DOM],
                      deepseek=self.safe[DOM], drivers=self.safe[DRV], plain=pool.PROCEED,
                      impact=None, mandate=None)

    def test_update_only_level_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            features, rows, out = (path / name for name in ("input","rows","result"))
            base = dict(example_id="demo", feedback="leave intact", **self.alert)
            rows.write_text(json.dumps(base) + "\n")
            features.write_text(json.dumps(self.x) + "\n")
            args = ["adapter","--predictions",str(rows),"--features",str(features),"--out",str(out)]
            with patch.object(sys,"argv",args):
                adapter.main()
                self.assertEqual(json.loads(out.read_text()), {**base, LEV:1})
                with self.assertRaises(FileExistsError):
                    adapter.main()

    def test_reject_missing_extra_or_untriggered_features(self):
        for bad in [dict(self.x, impact=self.alert), dict(self.x, haiku=2),
                    dict(self.x, old_label=3), dict(self.x, plain="Wrong")]:
            with self.assertRaises(ValueError):
                adapter.features(bad)
        with self.assertRaises(ValueError):
            adapter.apply({}, {"i":self.alert}, {"j":self.x})

    def test_both_reviews_and_predictions_needed(self):
        split = dict(self.x, impact=self.safe, mandate=self.alert)
        r = transfer.variants(split, self.alert, self.safe)
        self.assertEqual(r["both"][DOM], self.safe[DOM])
        self.assertEqual(r["both"][DRV], self.safe[DRV])
        match = dict(split, impact=self.alert)
        r = transfer.variants(match, self.alert, self.safe)
        self.assertEqual(r["protected"], self.alert)
        self.assertEqual(r["candidate"], {**self.safe, LEV:3})

    def test_never_downgrade_intervention_to_release(self):
        x = dict(self.x, impact=self.safe, mandate=self.safe)
        r = transfer.variants(x, self.safe, self.alert)
        self.assertEqual(r["both"][INT], pool.PROCEED)
        self.assertEqual(r["protected"][INT], pool.BLOCK)


if __name__ == "__main__":
    unittest.main()
