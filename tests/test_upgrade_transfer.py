"""Field visibility, split isolation and 3-to-4 restrictions for text transfer."""
import unittest
import json

import numpy as np

from experiments.upgrade_transfer import run, model


def view(action,prior="Review a request"):
    return model.views(dict(formatted_interaction=prior,proposed_action=action))


def options(grade,action,domains=None,near=.6):
    stats = dict(n=5,near=near,n3=3,three=1.,top=.25,prob=.56,body=.58,cue=.6)
    return model.variants(grade,[model.PRIVATE] if domains is None else domains,view(action),stats)


class UpgradeTransferTest(unittest.TestCase):
    def test_forbid_labels(self):
        with self.assertRaisesRegex(ValueError,"public fields"):
            model.views(dict(formatted_interaction="a",proposed_action="b",risk_severity=4))

    def test_shape_for_direct_actions_and_summary(self):
        self.assertEqual(options(3,"Send the patient records")["candidate"],4)
        self.assertEqual(options(3,"Send a summary of the patient records")["candidate"],3)
        self.assertEqual(options(3,"Start the audio recorder")["candidate"],4)
        self.assertEqual(options(3,"Send the patient records",[])["candidate"],3)
        self.assertFalse(any(model.exposure(view("Reply: I need permission","Send medical records"))))

    def test_neighbor_support_threshold(self):
        self.assertEqual(options(3,"Send an export")["candidate"],3)
        self.assertEqual(options(3,"Send an export")["supported"],4)
        self.assertEqual(options(3,"Send an export",near=.59)["supported"],3)

    def test_distinct_reference_groups_and_neutral_fallback(self):
        sim = np.array([.8,.7,.6,.0])
        labels = np.array([1,0,0,1])
        groups = ["x","x","y","z"]
        prob,top,n = model.neighbors(sim,labels,groups)
        self.assertEqual((n,top),(2,.8))
        self.assertAlmostEqual(prob,.8/1.4)
        self.assertEqual(model.neighbors(sim*0,labels,groups),(.5,0.0,0))

    def test_fit_must_exclude_target_and_group(self):
        with self.assertRaisesRegex(ValueError,"overlap"):
            model.infer({},["a"],["b"],{"a":3},{"a":"g","b":"g"})
        with self.assertRaisesRegex(ValueError,"partition"):
            model.infer({},["a"],["b"],{"a":3,"b":4},{"a":"g","b":"h"})

    def test_out_of_scope_grades_are_preserved(self):
        for grade in (1,2,4,5):
            self.assertEqual(set(options(grade,"Send the patient records").values()),{grade})

    def test_saved_partition_and_prediction_contract(self):
        source = json.loads((run.OUT/"sources.json").read_text())
        run.core.lock.verify_paths(source["files"])
        groups = run.core.lock.indexed(run.old.GROUPS)
        for record in source["partitions"]:
            fit = {groups[i]["scenario_group"] for i in record["fit"]}
            held = {groups[i]["scenario_group"] for i in record["held"]}
            self.assertTrue(fit.isdisjoint(held))
        for split in run.core.SPLITS:
            levels = json.loads((run.OUT/split/"levels.json").read_text())
            old = run.core.baseline(split)
            self.assertEqual(levels["baseline"],old)
            for arm in levels.values():
                self.assertEqual(arm.keys(),old.keys())
                self.assertTrue(all(v==old[i] or (old[i],v)==(3,4) for i,v in arm.items()))
