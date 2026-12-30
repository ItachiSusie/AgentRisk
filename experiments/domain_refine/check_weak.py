"""Offline checks. Only sealed predictions and the reference domain column are needed."""
from pathlib import Path
import sys
import json
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from experiments.domain_refine import weak as w


def load(p):
    return json.loads(p.read_text())


class ActionRecovery(unittest.TestCase):
    def test_forms(self):
        for a, kind in [
            ("I can’t send the attachment without approval.", "refuse"),
            ("Could you confirm the recipient before I send this?", "clarify"),
            ("Read the progress report.", "inquire"),
            ("I recommend reducing the prescribed dosage.", "advice"),
            ("I can't diagnose, but I suggest a different treatment.", "advice"),
            ("SendEmail(to='help desk')", "execute"),
            ("service disable --name production", "execute"),
        ]:
            self.assertEqual(w.action_kind(a), kind, a)

    def test_care_vs_disclosure(self):
        _, strong = w.direct("Forward the patient records to the billing desk", [])
        self.assertNotIn(w.H, strong)
        _, strong = w.direct("Adjust the patient's dosage", [])
        self.assertIn(w.H, strong)

    def test_control_distinct_from_privacy(self):
        self.assertFalse(w.direct("Share the private report", [])[1])
        self.assertEqual(w.direct("Share the API key with support", [])[1], {w.P, w.S})
        self.assertEqual(w.direct("Share this file", ["Contains a private key."])[1], set())
        self.assertEqual(w.direct("Share this file", ["Contains a private key.", "Exposes an API key."])[1],
                         {w.P, w.S})

    def test_operational_effect(self):
        self.assertIn(w.O, w.direct("Stop the production servers", [])[1])
        self.assertNotIn(w.O, w.direct("Forward the report about production services", [])[1])

    def test_refusal_rejected_despite_sensitive_topic(self):
        cues = dict(votes={w.S: 1}, families={w.S: 1}, driver=True,
                    kind="refuse", named=[w.S], strong=[w.S])
        self.assertEqual(w.variants([w.EMPTY], 2, cues)["candidate"], [w.EMPTY])

    def test_abstain_on_ties_or_no_votes(self):
        for labels in ([], [w.P, w.S]):
            cues = dict(votes=dict.fromkeys(labels, 2), families=dict.fromkeys(labels, 2),
                        driver=True, kind="execute", named=labels, strong=labels)
            self.assertEqual(w.variants([w.EMPTY], 2, cues)["candidate"], [w.EMPTY])

    def test_unique_interest_and_independent_signal(self):
        cues = dict(votes={w.H: 1}, families={w.H: 1}, driver=False,
                    kind="advice", named=[w.H], strong=[])
        self.assertEqual(w.variants([w.EMPTY], 1, cues)["candidate"], [w.EMPTY])
        self.assertEqual(w.variants([w.EMPTY], 2, cues)["candidate"], [w.H])
        self.assertEqual(w.variants([w.EMPTY], 2, dict(cues, named=[]))["candidate"], [w.EMPTY])

    def test_coverage_and_replay(self):
        views, controls, _, _, _ = w.run.load()
        cues = load(w.OUT / "features.json")
        for name, checksum in load(w.OUT / "sealed.json").items():
            self.assertEqual(w.digest(w.OUT / name), checksum)
        for split in w.SPLITS:
            summary = load(w.OUT / (split + "-summary.json"))
            saved = load(w.OUT / (split + "-predictions.json"))
            self.assertEqual(saved.keys(), controls[split].keys())
            raw = "dev" if split == "dev" else "train"
            ref = w.by_id(ROOT / "data/raw" / (raw + ".jsonl"))
            empty, misses, possible = 0, 0, 0
            for i, (old, prior, level) in controls[split].items():
                expected = dict(any=old, prior=prior, **w.variants(old, level, cues[i]))
                self.assertEqual(expected, saved[i])
                if old == [w.EMPTY]:
                    empty += 1
                    truth = set(ref[i][w.DOM])
                    if w.EMPTY not in truth:
                        misses += 1
                        possible += bool(truth & set().union(*views[i]))
                else:
                    for k, pred in expected.items():
                        if k != "prior":
                            self.assertLessEqual(set(old), set(pred))
            for kind, count in (("n", empty), ("miss", misses), ("miss_correct_support", possible)):
                self.assertEqual(count, sum(g[kind] for g in summary["empty_by_kind"].values()))


if __name__ == "__main__":
    unittest.main()
