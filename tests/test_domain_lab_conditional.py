import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"src")]
try:
    import numpy as np
except ModuleNotFoundError:
    raise unittest.SkipTest("Conditional domain experiment requires NumPy")

from experiments.domain_lab.conditional import pair
from experiments.domain_lab import data
from src.common import jaccard, DOMAINS


class ConditionalDomainTests(unittest.TestCase):
    def test_bayes_rule_matches_all_admissible_decisions(self):
        rng = np.random.default_rng(731)
        for label in DOMAINS[:-1]:
            options = [[label] if not d else [label,d] for d in pair.options(label)]
            utility = np.array([[jaccard(a,b) for a in options] for b in options])
            for _ in range(10):
                p = rng.dirichlet([.2]*len(options))
                chosen = pair.optimal(label,p)
                self.assertEqual(chosen,options[int(np.argmax(p@utility))])

    def test_invariance_of_prediction_to_order_of_training_pair(self):
        a,b=DOMAINS[:2]
        x={"a":[[a,b],[a],[a,b],None,None],"b":[[b],[a,b],[a],None,None]}
        u=pair.fit(x,{"a":[a,b],"b":[b]})
        v=pair.fit(x,{"a":[b,a],"b":[b]})
        np.testing.assert_allclose(u,v,atol=1e-6)
        with self.assertRaises(ValueError):
            pair.fit(x,{"a":[pair.SAFE]})

    def test_no_direct_deepseek_branch(self):
        a,b,c=DOMAINS[:3]
        def classification(ds):
            x=[[a],ds,[a,b],None,None]
            coeff=pair.fit({"a":pair.omit_deepseek(x)},{"a":[a]})
            return pair.predict(coeff,coeff,x,[[a],ds,[a,b]],2)["no-ds"]
        self.assertEqual(classification([c]),classification([a,b]))

    def test_saved_controls_and_expand_never_replace_a_positive(self):
        folder=data.OUT.parent/"20261230-domain-conditional-v1"
        for split in data.LEVELS:
            rows=json.loads((folder/f"{split}-predictions.json").read_text())
            reference=json.loads((data.OUT/f"{split}-predictions.json").read_text())
            self.assertEqual(rows.keys(),reference.keys())
            for i,r in rows.items():
                for k in ["level","base","strong","drivers"]:
                    self.assertEqual(r[k],reference[i][k])
                self.assertLessEqual(set(r["base"]),set(r["expand"]))


if __name__=="__main__":
    unittest.main()

