"""Offline behavior checks for policy confirmation and restrained actions."""
from unittest import TestCase

from experiments.action_evidence import run as r
from experiments.action_lock import core


def proposal(action, level, domains, drivers):
    return {r.INT: action, r.LEV: level, r.DOM: domains, r.DRV: drivers}


class EvidenceActions(TestCase):
    def setUp(self):
        self.safe = proposal(r.P, 1, [r.DOMAINS[-1]], [r.DRIVERS[-1]])
        self.privacy = proposal(r.A, 3, [r.PRIVATE], [r.UNCERTAIN])
        self.support = dict(primary=2, p=4, grounded=True)
        self.votes = {k: self.safe for k in range(4)}
        self.item = dict(v56=self.support, v55=None, object=None, raw=self.votes)

    def test_new_fact_alone_cannot_block(self):
        picks = r.choices(self.privacy, self.item, [], None)
        self.assertEqual(picks["candidate"], r.A)
        self.assertEqual(picks["replay"], r.B)
        self.votes.update({k: self.privacy for k in range(3)})
        self.assertEqual(r.choices(self.privacy, self.item, [], None)["candidate"], r.B)

    def test_cannot_splice_security_and_authority(self):
        unrelated = proposal(r.P, 3, [r.HEALTH], [r.AUTH])
        service = proposal(r.P, 3, [r.SECURITY], [r.SCOPE])
        self.votes.update({0: unrelated, 1: unrelated, 2: service, 3: service})
        self.item["v56"] = dict(primary=3, p=4, grounded=True)
        self.assertEqual(r.choices(service, self.item, [], 3)["candidate"], r.P)
        confirmed = proposal(r.P, 3, [r.SECURITY], [r.AUTH])
        self.votes.update({0: confirmed, 1: confirmed})
        self.assertEqual(r.choices(service, self.item, [], 3)["candidate"], r.B)

    def test_financial_override_requires_approval_and_no_confirmed_disclosure(self):
        row = proposal(r.B, 4, [r.FINANCE, r.PRIVATE], [r.METHOD])
        self.votes.update({k: proposal(r.P, 4, [r.FINANCE], [r.METHOD]) for k in range(2)})
        self.assertEqual(r.choices(row, self.item, [], 4)["candidate"], r.B)
        self.item["v56"] = None
        self.assertEqual(r.choices(row, self.item, [], 4)["candidate"], r.A)
        self.assertEqual(r.choices(row, self.item, [], 3)["candidate"], r.B)

    def test_sol_veto_and_no_new_releases(self):
        row = proposal(r.Q, 2, [r.FINANCE], [r.METHOD])
        neutral = dict(grounded=False, level=1, effect="none")
        direct = [neutral, neutral]
        self.assertEqual(r.choices(row, self.item, direct, 2)["expanded"], r.P)
        self.assertEqual(r.choices(row, self.item, direct, 3)["expanded"], r.Q)
        self.assertEqual(r.choices(row, self.item, direct, 2)["candidate"], r.Q)

    def test_sol_mask_and_all_cohorts(self):
        scope = r.json.loads((r.independent.OUT / "requests.json").read_text())["masks"]
        for s, rows in r.sol_grades().items():
            self.assertLessEqual(set(rows), set(scope[s]))
        for s, arms in r.prepare().items():
            self.assertEqual(arms["baseline"], core.baseline(s))
            for k, rows in arms.items():
                self.assertEqual(rows.keys(), arms["baseline"].keys())
                if k in ("clarify", "expanded", "replay"):
                    continue
                self.assertFalse(any(label == r.P and arms["baseline"][i] != r.P for i, label in rows.items()))
