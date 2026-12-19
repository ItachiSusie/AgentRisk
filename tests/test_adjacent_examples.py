"""Behavioral checks for label-blind queries and valid contrastive demonstrations."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from select_adjacent_examples import AdjacentSelector
from fewshot import pick_shot_ids, selection_path


class AdjacentSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train = [{"example_id": f"train-{i}", "risk_severity": i % 5 + 1,
                      "formatted_interaction": f"shared action review group{i // 5} token{i}"}
                     for i in range(40)]
        cls.selector = AdjacentSelector(cls.train)

    def test_query_labels_and_unrelated_fields_cannot_change_selection(self):
        query = {"example_id": "query", "formatted_interaction": "shared action group2"}
        expected = self.selector.select(query)
        for label in (1, 5, None):
            self.assertEqual(expected, self.selector.select(dict(query, risk_severity=label,
                risk_domains=["unrelated"], previous_prediction=5)))

    def test_unique_adjacent_pairs_anchor_retention_and_controlled_order(self):
        record = self.selector.select({"example_id": "query", "formatted_interaction": "shared action group2"})
        self.assertEqual(len(set(record["ranked_ids"])), 20)
        self.assertEqual(set(record["ranked_ids"]), set(record["paired_prompt_ids"]))
        self.assertEqual(set(record["anchors_ranked_ids"]), set(record["baseline_ranked_ids"][:12]))
        pair_ids = []
        for pair in record["pairs_prompt_order"]:
            self.assertEqual(pair["labels"][1] - pair["labels"][0], 1)
            pair_ids.extend(pair["ids"])
        self.assertEqual(record["paired_prompt_ids"][-8:], pair_ids)
        self.assertFalse(set(pair_ids) & set(record["anchors_ranked_ids"]))
        self.assertEqual(len(set(pair_ids)), 8)

    def test_overlap_and_impossible_pairs_fail_instead_of_leaking_or_padding(self):
        with self.assertRaises(ValueError):
            self.selector.select({"example_id": "train-0", "formatted_interaction": "shared"})
        selector = AdjacentSelector([dict(row, risk_severity=1) for row in self.train])
        with self.assertRaises(ValueError):
            selector.select({"example_id": "query", "formatted_interaction": "shared"})

    def test_runner_preserves_pair_order_and_historical_paths(self):
        ids = ["one", "two", "three", "four"]
        self.assertEqual(pick_shot_ids("bm25-adjacent-v1", ids, 4), ids[::-1])
        self.assertEqual(pick_shot_ids("bm25-paired-v1", ids, 4), ids)
        self.assertEqual(selection_path("bm25-action", 0, 10).name, "bm25_action_dev_top10.json")
        self.assertEqual(selection_path("bm25", 0, 20).name, "bm25_dev_top20.json")


if __name__ == "__main__":
    unittest.main()
