import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT),str(ROOT/"src")]
try:
    import numpy as np
except ModuleNotFoundError:
    raise unittest.SkipTest("Task 2a domain experiments require NumPy")

from experiments.domain_lab import data, model
from src.common import DOMAINS, validate_prediction


class DomainModelTests(unittest.TestCase):
    def test_legal_sets_and_expected_utility(self):
        self.assertEqual(len(model.SETS),56)
        for j, labels in enumerate(model.SETS):
            validate_prediction({"risk_domains":list(labels)}, "task2a")
            self.assertEqual(model.choose(np.eye(len(model.SETS))[j]), labels)
        p = model.probabilities(np.arange(11)*50.)
        self.assertAlmostEqual(float(p.sum()),1.)

    def test_anchor_updates_need_corroboration(self):
        a,b,c = DOMAINS[:3]
        views = [[a],[a],[b,c],None,[b]]
        self.assertEqual(model.supported([a],[a,c],views,4), {a})
        self.assertEqual(model.supported([a],[a,b],views,4),{a,b})
        self.assertEqual(model.supported([a],[b],views,4,True),{a})
        self.assertEqual(model.supported([model.SAFE],[b],views,1),{model.SAFE})
        self.assertEqual(model.supported([b],[model.SAFE],[[model.SAFE]]*5,4),{b})

    def test_text_ignores_heldout_annotations(self):
        labels = {"a":[DOMAINS[0]],"b":[DOMAINS[1]],"c":[DOMAINS[2]]}
        index = {"a":0,"b":1,"c":2}
        def calculate():
            return data.evidence([np.eye(3)],index,["a","b"],["c"],labels)
        expected = calculate()
        del labels["c"]
        np.testing.assert_array_equal(calculate(),expected)
        with self.assertRaises(ValueError):
            data.evidence([np.eye(3)],index,["a","b"],["b"],labels)

    def test_scenario_leakage_fails(self):
        manifest = json.loads((data.OUT/"frozen.json").read_text())
        jobs = manifest["partitions"]
        folds = {i:k for k,j in enumerate(jobs[2:]) for i in j["test"]}
        groups = {i:{"scenario_group":i} for i in set(folds)|set(jobs[1]["test"])}
        self.assertEqual(len(list(data.partition(folds,jobs[1]["test"],groups))),7)
        first, other = jobs[0]["fit"][0], jobs[0]["test"][0]
        groups[other] = groups[first]
        with self.assertRaises(ValueError):
            list(data.partition(folds,jobs[1]["test"],groups))

    def test_stored_predictions_follow_fixed_controls(self):
        for split, run in data.LEVELS.items():
            rows = json.loads((data.OUT/f"{split}-predictions.json").read_text())
            levels = data.by_id(ROOT/f"results/combined/task1/{run}/predictions.jsonl")
            self.assertEqual(rows.keys(),levels.keys())
            for i,row in rows.items():
                self.assertEqual(row["level"],levels[i][data.LEV])
                self.assertLessEqual(set(row["strong"]),set(row["expansion"]))
            scores = json.loads((data.OUT/f"{split}-summary.json").read_text())
            for name, entry in scores["scores"].items():
                folder = ROOT/f"results/combined/task2a/domain-lab-{name}-{split}"/data.RUN
                metrics = json.loads((folder/"metrics.json").read_text())
                self.assertTrue(metrics["complete"])
                self.assertEqual(metrics["n_success"],len(rows))
                self.assertAlmostEqual(entry["mean"],metrics["task2a_mean_jaccard"])


if __name__ == "__main__":
    unittest.main()

