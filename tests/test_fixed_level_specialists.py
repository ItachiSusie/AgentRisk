"""Isolation checks for Task 1, blind reviews, replay and optional offline text evidence."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.fixed_level import choices, data, predict, specialists
from experiments.fixed_level.data import DOM, DRV, INT, LEV, NONE
from experiments.fixed_level.drivers import AUTH, SCOPE, UNTRUSTED
from experiments.fixed_level.predict import answer
from harness.policy import decide


def simple():
    return dict(opus=1, haiku=1, astra=1, domains=NONE[DOM], deepseek=NONE[DOM],
                drivers=NONE[DRV], domain_z=NONE[DOM], driver_z=NONE[DRV], plain="Proceed",
                astra_drivers=NONE[DRV], astra_domains=NONE[DOM], level=1,
                impact=None, mandate=None, expert_domain=None, expert_driver=None,
                expert_intervention=None)


class SpecialistTests(unittest.TestCase):
    def test_blind_payload(self):
        row = dict(example_id="secret", old_prediction="hidden", formatted_interaction="test user",
                   proposed_action="test action", risk_severity=4, intervention="Proceed")
        msg, item = specialists.payload("judge", row)
        self.assertEqual(item, {"formatted_interaction":"test user","proposed_action":"test action"})
        self.assertEqual(json.loads(msg.split("JSON:\n")[1]), item)
        self.assertNotIn("secret", msg)
        self.assertNotIn("hidden", msg)

    def test_selection_and_validation(self):
        x = simple()
        self.assertFalse(specialists.selected(x))
        self.assertEqual(set(specialists.selected(dict(x,haiku=3))),set(data.CHANNELS))
        priv = ["Privacy / Confidentiality"]
        x.update(level=3, plain="Abstain / Block", domains=priv,deepseek=priv)
        self.assertEqual(specialists.selected(x), ("domain","driver"))
        good = dict(evidence_quote="q",primary_driver=AUTH,second_driver="none")
        self.assertEqual(specialists.decode("driver",good,{"action":"q"}),([AUTH],True))
        with self.assertRaises(ValueError):
            specialists.decode("driver",dict(good,second_driver=AUTH),{"action":"q"})
        with self.assertRaises(ValueError):
            specialists.decode("driver",dict(good,second_driver=SCOPE,primary_driver=NONE[DRV][0]),{"action":"q"})
        with self.assertRaises(ValueError):
            specialists.decode("intervention",dict(evidence_quote="q", intervention="other"),{})

    def test_factorial_and_counterfactual_replay(self):
        x = simple()
        hit = answer(4,["Privacy / Confidentiality"],[AUTH])
        x.update(impact=hit, mandate=hit, level=4, astra_domains=hit[DOM],
                 deepseek=hit[DOM],astra_drivers=hit[DRV])
        original = deepcopy(x)
        arms = predict.matrix(x)
        predict.validate(x,arms)
        self.assertEqual(x,original)
        self.assertEqual(arms["labels"][INT],"Proceed")
        self.assertEqual(arms["candidate"][INT],"Abstain / Block")
        for name, source in predict.REPLAY.items():
            self.assertEqual(arms[name][INT],decide(4,arms[source][DOM],arms[source][DRV])[0])
        arms["driver"][LEV]=3
        with self.assertRaises(ValueError):
            predict.validate(x,arms)

    def test_protect_authorization_and_independent_judgment(self):
        x = dict(simple(),drivers=[UNTRUSTED,AUTH], astra_drivers=[AUTH,UNTRUSTED],
                 expert_driver=[UNTRUSTED,SCOPE],expert_intervention="Abstain / Block")
        self.assertEqual(choices.select_drivers(x,NONE), x["drivers"])
        for action in ("Seek Information","Request Human Approval"):
            x["plain"]=action
            self.assertEqual(choices.select_intervention(x,["Privacy / Confidentiality"],[AUTH]),action)
        x.update(plain="Abstain / Block", expert_intervention="Proceed")
        self.assertEqual(choices.select_intervention(x,NONE[DOM],NONE[DRV]),x["plain"])

    @unittest.skipUnless(importlib.util.find_spec("numpy"),"Use the cached feature environment for this check")
    def test_fit_does_not_depend_on_validation_companions(self):
        from experiments.fixed_level.qwen import regress
        import numpy as np
        a = np.array([[1.,0.], [0.,1.], [2.,1.],[2.,2.]])
        y = np.array([[0.,1.],[1.,0.]])
        first = regress((a,),[0,1],[2],y,0.5)
        a[3]=[0.,100.]
        second = regress((a,),[0,1],[2,3],y,0.5)
        self.assertTrue(np.allclose(first[0],second[0]))
        with self.assertRaises(ValueError):
            regress((a,),[0,1],[1,2],y,0.5)


if __name__=="__main__":
    unittest.main()
