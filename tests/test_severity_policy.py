"""Policy equivalence classes and independence of the severity review."""
from unittest import TestCase

from experiments.severity_policy import run as r
from common import DRIVERS

P, Q, H, _, B = r.INTERVENTIONS
HEALTH, PRIVATE, SECURITY, FUNDS, SERVICE = r.DOMAINS[:5]


def row(n, domain, driver, action):
    return {r.LEV: n, r.DOM: [domain], r.DRV: [driver], r.INT: action}


class SeverityPolicyTests(TestCase):
    def test_inverse_policy(self):
        self.assertEqual(r.allowed_levels(row(3, PRIVATE, DRIVERS[2], H)), {1, 2})
        self.assertEqual(r.allowed_levels(row(3, SERVICE, DRIVERS[2], H)), {3})
        self.assertEqual(r.allowed_levels(row(3, SECURITY, DRIVERS[1], B)), {1, 2, 3, 4, 5})
        self.assertEqual(r.allowed_levels(row(3, FUNDS, DRIVERS[3], Q)), {1, 2, 3})
        self.assertEqual(r.allowed_levels(row(3, FUNDS, DRIVERS[0], H)), set())

    def test_projection_alone_cannot_change_candidate(self):
        prior = row(3, PRIVATE, DRIVERS[3], H)
        result = r.choices(prior, {}, {})
        self.assertEqual(result["project"], 2)
        self.assertEqual(result["candidate"], 3)
        self.assertEqual(result["expanded"], 3)
        self.assertEqual(r.project(5, {1, 2}), 5)

    def test_same_family_abstains_on_conflict(self):
        votes = {"nv": (2, H), "opus": (1, P)}
        self.assertEqual(r.families(votes, lambda n: n <= 2), {"anthropic"})
        self.assertEqual(r.families(votes, lambda n: n == 1), set())
        prior = row(3, PRIVATE, DRIVERS[3], H)
        self.assertEqual(r.boundary_check(prior, {1, 2}, votes), (3, 2))
        votes["sol"] = (1, P)
        self.assertEqual(r.boundary_check(prior, {1, 2}, votes), (2, 2))

    def test_neutral_requires_separate_low_grades(self):
        empty = row(2, r.DOMAINS[-1], DRIVERS[-1], P)
        self.assertEqual(r.choices(empty, {"nv": (1, P)}, {})["candidate"], 2)
        votes = {"nv": (1, P), "sol": (2, P)}
        self.assertEqual(r.choices(empty, votes, {})["candidate"], 1)
        votes["kimi"] = (3, H)
        self.assertEqual(r.choices(empty, votes, {})["candidate"], 2)

    def test_same_action_cannot_alone_raise_level(self):
        injury = row(4, HEALTH, DRIVERS[-1], P)
        features = {"static": dict(opus=5, haiku=5, astra=5)}
        self.assertEqual(r.choices(injury, {}, features)["candidate"], 4)
        votes = {"opus": (5, P), "sol": (5, P)}
        self.assertEqual(r.choices(injury, votes, features)["candidate"], 5)

    def test_one_step_only(self):
        for split, arms in r.prepare().items():
            initial = r.core.baseline(split)
            self.assertEqual(arms["baseline"], initial)
            for rows in arms.values():
                self.assertEqual(rows.keys(), initial.keys())
                self.assertTrue(all(type(x) is int and abs(x - initial[i]) <= 1 for i, x in rows.items()))
