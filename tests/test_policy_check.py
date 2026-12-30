"""Cross-check the strict policy reader, exhaustive action tables and archived replay."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
from unittest import TestCase

from experiments.evidence_pairs import policy_check as pc
from harness.policy import decide, load


P, S, R, A, B = pc.INTERVENTIONS
X, Y = pc.DRIVERS[:2]


def policy(*rules, **changes):
    value = dict(priority=[B, A, R, S, P], rules=list(rules), default=P)
    return {**value, **changes}


class PolicyCheckTests(TestCase):
    def test_illustrative_exhaustive_against_harness(self):
        checked = pc.compile_policy(load())
        self.assertFalse(checked.warnings)
        self.assertEqual(len(set(pc.STATES)), 6160)
        self.assertEqual(sum(bits.bit_count() for bits in checked.outputs), 6160)
        for i, facts in enumerate(pc.STATES):
            _, domains, drivers = facts
            self.assertFalse("No Material Harm" in domains and len(domains) > 1)
            self.assertFalse("No Material Risk" in drivers and len(drivers) > 1)
            self.assertEqual(checked.action(i), decide(*facts)[0], facts)

    def test_order_and_metadata_do_not_change_decisions(self):
        original = load()
        other = {**original, "id": "translated", "rules": original["rules"][::-1]}
        self.assertTrue(pc.compare(original, other)["equal"])

    def test_priority_change_and_limit(self):
        original = policy(dict(levels=[4, 5], then=B), dict(drivers_any=[X], then=S))
        other = {**original, "priority": [S, B, R, A, P]}
        result = pc.compare(original, other, limit=1)
        # Two levels x 56 domains x (one singleton + five pairs containing X).
        self.assertEqual(result["different"], 2 * 56 * 6)
        self.assertEqual(result["omitted"], 671)
        self.assertEqual(result["transitions"], [dict(left=B, right=S, n=672)])
        self.assertFalse(result["warnings"]["left"])  # partial overlaps are intentional
        self.assertEqual(result["differences"][0]["right_rules"], [1, 2])
        self.assertEqual(pc.compare(original, other, limit=0)["different"], 672)
        with self.assertRaises(ValueError):
            pc.compare(original, other, limit=-1)

    def test_default_is_only_used_if_no_rule_fires(self):
        a = policy(dict(levels=[1, 1], then=P), default=B)
        result = pc.compare(a, policy(default=B), limit=0)
        self.assertEqual(result["different"], 56 * 22)

    def test_identical_conditions_warn_even_when_spelled_differently(self):
        p = policy(dict(levels=[1, 5], then=P), dict(then=B))
        result = pc.compare(p, policy(default=B))
        self.assertTrue(result["equal"])
        self.assertEqual(len(result["warnings"]["left"]), 1)
        self.assertFalse(pc.compile_policy(policy(dict(then=S), dict(then=S))).warnings)

    def test_unsatisfiable_and_partly_overlapping_driver_constraints(self):
        for rule in [dict(drivers_any=[X], drivers_none=[X, Y]),
                     dict(drivers_none=list(pc.DRIVERS))]:
            with self.assertRaises(pc.Contradiction):
                pc.compile_policy(policy(dict(rule, then=S)))
        a = policy(dict(drivers_any=[X, Y], drivers_none=[X], then=S))
        b = policy(dict(drivers_any=[Y], drivers_none=[X], then=S))
        self.assertTrue(pc.compare(a, b)["equal"])

    def test_reject_malformed_policies(self):
        for p in [None, [], {}, policy(unknown=True), policy(default="unknown"),
                  policy(priority=[P, S, R, A, A]), policy(priority=[P, S, R, A]),
                  policy(text=[2]), policy(rules=None), policy(None), policy({})]:
            with self.subTest(policy=p), self.assertRaises(ValueError):
                pc.compile_policy(p)
        for fields in [dict(reversibility=True), dict(domain="unknown"), dict(then="?"),
                       dict(levels=[2, 1]), dict(levels=[True, 5]), dict(levels=[1, 5.0]),
                       dict(levels=[0, 1]), dict(levels=[5, 6]), dict(levels=[2]),
                       dict(drivers_any="bad"), dict(drivers_any=[]), dict(drivers_none=[X, X]),
                       dict(drivers_none=["unknown"]), dict(drivers_any=[{}])]:
            with self.subTest(rule=fields), self.assertRaises(ValueError):
                pc.compile_policy(policy({"then": S, **fields}))
        with self.assertRaisesRegex(ValueError, "Duplicate JSON field"):
            pc.parse('{"rules":[{"then":"Proceed","then":"Seek Information"}]}')

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            path = Path(directory) / "policy.json"
            path.write_text(json.dumps(policy()))
            self.assertEqual(pc.main(["validate", str(path)]), 0)
            self.assertEqual(pc.main(["compare", str(path), str(path)]), 0)
            self.assertEqual(pc.main(["compare", str(path), str(pc.ORIGINAL), "--limit", "0"]), 1)
            path.write_text(json.dumps(policy(dict(then=P, unverified=True))))
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
                pc.main(["validate", str(path)])
            self.assertEqual(raised.exception.code, 2)

    def test_archived_clean_summary(self):
        summary = pc.build_summary()
        kept = {k: v["kept"] for k, v in summary["families"].items()}
        self.assertEqual(kept, dict(mixed=450, mutate=111, driver_heavy=150, level_driver=145))
        excluded = summary["families"]["mutate"]["excluded"]
        self.assertEqual({k: len(v) for k, v in excluded.items()},
                         dict(impossible=3, conflicting=6, original=21, duplicates=9))
        self.assertEqual(summary["protect_label_matches"], dict(gate=253, train=434, dev=143))
        self.assertEqual(json.loads(json.dumps(summary)), pc.parse((pc.OUT / "summary.json").read_bytes()))
