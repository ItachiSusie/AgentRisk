"""用合成样本验证冻结规则，不读正式预测或参考。"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.privacy_consensus import score

P, B = score.PROCEED, score.BLOCK
OTHER = "Operational / Service"


def case(i, domains, level=3):
    row = dict(example_id=i, scenario_group=str(i), risk_domains=domains,
               risk_severity=level, risk_drivers=["Scope / Safeguard Failure"])
    return dict(row, intervention=score.policy_label(row))


class ConsensusChecks(unittest.TestCase):
    def setUp(self):
        self.rows = {0: case(0, [score.PRIVACY]), 1: case(1, [OTHER]),
                     2: case(2, [OTHER, score.PRIVACY]), 3: case(3, score.NO_HARM, 2)}
        self.old = {0: P, 1: P, 2: P, 3: P, 4: B}
        self.astra = {i: case(i, score.NO_HARM, 1) for i in self.rows}
        self.specialist = deepcopy(self.astra)

    def replay(self, flag=True):
        return score.replay(self.rows, self.old, self.astra, self.specialist, privacy_only=flag)

    def test_only_sole_privacy_reset_all_fields_keep_other_original_decisions(self):
        saved = deepcopy(self.rows)
        (new, decisions), selected = self.replay()
        self.assertEqual(selected, {0})
        self.assertEqual(new[0], dict(self.rows[0], risk_severity=1, risk_domains=score.NO_HARM,
                                      risk_drivers=score.NO_DRIVER, intervention=P))
        self.assertEqual(decisions[4], B)
        self.assertNotIn(4, new)
        self.assertEqual(self.rows, saved)
        for i in [1, 2, 3]:
            self.assertEqual(new[i], self.rows[i])

    def test_both_sources_must_satisfy_both_conditions(self):
        for signal in (self.astra, self.specialist):
            for key, value in (("risk_severity", 2), ("risk_domains", [OTHER])):
                prior = signal[0]
                signal[0] = case(0, value, 1) if key == "risk_domains" else case(0, score.NO_HARM, value)
                self.assertEqual(self.replay()[1], set())
                self.assertNotIn(0, self.replay(False)[1])
                signal[0] = prior

    def test_agreement_can_reset_other_domains_and_inconsistent_fields(self):
        (new, decisions), selected = self.replay(False)
        self.assertEqual(selected, self.rows.keys())
        self.assertEqual(decisions, self.old)
        self.assertTrue(all(score.agree(r) and r["risk_drivers"] == score.NO_DRIVER for r in new.values()))

    def test_missing_source_and_non_proceed_fail_closed(self):
        self.astra.pop(0)
        with self.assertRaises(ValueError):
            self.replay()
        self.old[0] = B
        with self.assertRaises(ValueError):
            self.replay()

    def test_wrong_to_wrong_is_also_a_new_false_proceed(self):
        old = {0: B, 1: B, 2: B}
        new = {0: P, 1: P, 2: P}
        refs = {0: P, 1: "Seek Information", 2: B}
        stats = score.safety(new, old, refs, {1, 2})
        self.assertEqual((stats["changed"], stats["fixed"], stats["broke"]), (2, 0, 1))
        self.assertEqual((stats["new_false_proceed"], stats["new_block_to_proceed"]), (2, 1))


if __name__ == "__main__":
    unittest.main()
