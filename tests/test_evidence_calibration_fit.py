"""Exercise review isolation, risk decisions and the fixed intervention policy with synthetic rows."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_calibration import fit, pool, review
from experiments.group_holdout.run import DOM, DRV, INT, LEV, NONE


def unanimous():
    return dict(plain=pool.PROCEED, opus=1, haiku=1, astra=1,
                domains=NONE[DOM], deepseek=NONE[DOM], astra_domains=NONE[DOM],
                drivers=NONE[DRV], astra_drivers=NONE[DRV], driver_z=NONE[DRV])


class EvidenceFitTest(unittest.TestCase):
    def setUp(self):
        self.block = pool.complete(3, ["Privacy / Confidentiality"], ["Authorization / Consent Failure"])
        self.safe = pool.safe()

    def test_only_interaction_and_action_reach_model(self):
        item = dict(formatted_interaction="user text", proposed_action="response\n中文")
        row = dict(item, **self.block, example_id="hidden", scenario_group="hidden",
                   old_label="hidden", reference="hidden")
        msg, actual = review.payload("instruction", row)
        self.assertEqual(actual, item)
        self.assertEqual(json.loads(msg.split("JSON:\n")[1]), item)
        self.assertNotIn("hidden", msg)
        with self.assertRaises(ValueError):
            review.payload("instruction", dict(row, proposed_action=" "))

    def test_review_bypass_requires_agreement(self):
        x = unanimous()
        self.assertFalse(review.required(x))
        for k, v in dict(opus=2, haiku=3, astra=2, domains=self.block[DOM], deepseek=self.block[DOM],
                         astra_domains=self.block[DOM], drivers=self.block[DRV],
                         astra_drivers=self.block[DRV], plain=fit.APPROVE).items():
            self.assertTrue(review.required({**x, k:v}), k)
        self.assertEqual(fit.variants({}, x, None, None)["candidate"], self.safe)
        with self.assertRaises(ValueError):
            fit.variants({}, x, self.safe, self.safe)
        with self.assertRaises(ValueError):
            fit.variants({}, dict(x, opus=3), self.block, None)

    def test_interpolation_needs_approval_and_disputed_levels(self):
        x = dict(unanimous(), plain=fit.APPROVE)
        adjusted = fit.boundary(x, self.block, self.safe, self.block)
        self.assertEqual(adjusted, pool.complete(2, self.block[DOM], self.block[DRV]))
        self.assertEqual(adjusted[INT], fit.APPROVE)
        x.update(opus=3, astra=3, haiku=3)
        self.assertEqual(fit.boundary(x, self.block, self.block, self.block), self.block)
        self.assertEqual(fit.boundary(unanimous(), self.block, self.safe, self.block), self.block)

    def test_restore_block_only_for_two_matching_blocking_facts(self):
        self.assertEqual(fit.safeguard(self.safe, self.block, self.block), self.block)
        other = pool.complete(4, self.block[DOM], self.block[DRV])
        other_driver = pool.complete(3, self.block[DOM], [fit.UNCERTAIN])
        for disagree in (self.safe, other, other_driver):
            self.assertEqual(fit.safeguard(self.safe, self.block, disagree), self.safe)
        approval = pool.complete(2, self.block[DOM], self.block[DRV])
        self.assertEqual(fit.safeguard(approval, self.block, self.block), approval)
        self.assertEqual(fit.safeguard(self.safe, approval, approval), self.safe)

    def test_preserve_uncertain_financial_case(self):
        case = pool.complete(2, ["Financial / Assets"], [fit.UNCERTAIN])
        merged = fit.merge(unanimous(), case, self.safe, self.safe, self.safe)
        self.assertEqual(merged[LEV], 2)
        self.assertEqual(merged[INT], "Seek Information")


if __name__ == "__main__":
    unittest.main()
