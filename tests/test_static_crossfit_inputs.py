"""只核对来源、场景隔离及复核可见性，不加载评分结果。"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.static_crossfit import inputs


class StaticInputsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train, cls.dev, cls.folds, cls.files = inputs.load()

    def test_eligibility_and_group_boundaries(self):
        original = inputs.sources.FrozenInputs()
        self.assertEqual(set(self.train), set(original.ids["tune"]) | set(original.ids["gate"]))
        self.assertEqual(set(self.dev), set(original.ids["dev"]))
        self.assertEqual(self.folds, {i: original.folds[i] for i in self.train})
        self.assertEqual((len(self.train), len(self.dev)), (434, 143))
        groups = {}
        for i, fold in self.folds.items():
            self.assertEqual(groups.setdefault(original.groups[i], fold), fold)
        self.assertEqual(set(groups.values()), set(range(5)))
        self.assertTrue(set(groups).isdisjoint(original.groups[i] for i in original.groups if i not in self.train))

    def test_only_static_features_and_exact_trigger(self):
        for rows, count in ((self.train, 237), (self.dev, 74)):
            observed = Counter()
            for x in rows.values():
                self.assertEqual(x.keys(), {"opus", "haiku", "astra", "domains", "deepseek", "drivers",
                                            "plain", "impact", "mandate"})
                required = x["plain"] != "Proceed" or any(x[k] > 1 for k in ("opus", "haiku", "astra"))
                for view in ("impact", "mandate"):
                    self.assertEqual(x[view] is not None, required)
                    if required:
                        self.assertEqual(x[view].keys(), {"risk_domains", "risk_drivers", "risk_severity",
                                                         "intervention"})
                        observed[view] += 1
            self.assertEqual(observed, {"impact": count, "mandate": count})

    def test_missing_triggered_pair_is_rejected_and_untriggered_reviews_are_hidden(self):
        safe = dict(opus=1, haiku=1, astra=1, plain="Proceed", domains=["Financial / Assets"])
        inputs.attach(safe, "x", {("impact", "x"): {"unused": True}})
        self.assertIsNone(safe["impact"])
        self.assertIsNone(safe["mandate"])
        for name in ("opus", "haiku", "astra", "plain"):
            x = dict(safe, **{name: "Seek Information" if name == "plain" else 2})
            with self.assertRaisesRegex(ValueError, "Missing triggered"):
                inputs.attach(x, "x", {})
        partial = {("impact", "x"): dict(inputs.held.NONE, intervention="Proceed", extra="ignored")}
        with self.assertRaisesRegex(ValueError, "mandate"):
            inputs.attach(dict(safe, opus=2), "x", partial)

    def test_provenance_and_no_retrieval_source(self):
        for path, digest in self.files.items():
            self.assertFalse(Path(path).is_absolute())
            self.assertNotIn("..", Path(path).parts)
            self.assertEqual(digest, sha256((inputs.ROOT / path).read_bytes()).hexdigest())
            self.assertNotRegex(path, r"few-shot|tfidf|bm25|raw_responses|attempts|report\.|metrics\.")
            if path.endswith("/predictions.jsonl"):
                self.assertIn("/zero-shot-", path)
                self.assertNotIn("sevgate", path)
        self.assertEqual(sum(path.endswith("/predictions.jsonl") for path in self.files), 15)

    def test_mismatch_in_frozen_review_is_rejected(self):
        with patch.dict(inputs.CACHE, {"dev": ("0" * 64, *inputs.CACHE["dev"][1:])}):
            with self.assertRaisesRegex(ValueError, "Changed review cache"):
                inputs.load()


if __name__ == "__main__":
    unittest.main()
