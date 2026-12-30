"""Synthetic checks for prediction-only evidence calibration."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.evidence_calibration import stack


def example(safe):
    level = 1 if safe else 3
    alt_d, alt_r = ["Privacy / Confidentiality"], ["Authorization / Consent Failure"]
    d, r = (["No Material Harm"], ["No Material Risk"]) if safe else (alt_d, alt_r)
    x = dict(opus=level, haiku=level, astra=level, domains=d, deepseek=d, astra_domains=d,
             drivers=r, astra_drivers=r, astra_alt_domains=alt_d, astra_alt_drivers=alt_r,
             plain="Proceed" if safe else "Abstain / Block")
    y = dict(risk_severity=level, risk_domains=d, risk_drivers=r, intervention=x["plain"])
    return x, y


class StackTest(unittest.TestCase):
    def test_serializable_and_excludes_unavailable_sources(self):
        a, safe = example(True)
        b, hit = example(False)
        reviews = {("impact", "b"): hit, ("mandate", "b"): hit}
        state = stack.fit({"a": a, "b": b}, reviews, {"a": safe, "b": hit})
        saved = json.loads(json.dumps(state))
        self.assertEqual(stack.predict(saved, a), safe)
        noise = dict(gated=[], legacy=[], direct=1, retrieved="Proceed", domain_z=[], driver_z=[],
                     scenario_group="hidden", example_id="hidden", text="hidden")
        self.assertEqual(stack.predict(saved, dict(b, **noise), hit, hit), hit)
        changed = stack.fit({"a": a, "b": dict(b, **noise)}, reviews, {"a": safe, "b": hit})
        self.assertEqual(state, changed)

    def test_only_safe_training_samples_and_missing_votes(self):
        safe_x, safe = example(True)
        x, hit = example(False)
        state = stack.fit({"x": safe_x}, {}, {"x": safe})
        result = stack.predict(state, dict(x, domains=safe_x["domains"], astra_domains=safe_x["astra_domains"],
                                           deepseek=safe_x["deepseek"]), hit, hit)
        self.assertEqual(result["risk_domains"], hit["risk_domains"])
        self.assertEqual(result["intervention"], stack.decide(result[stack.LEV], result[stack.DOM], result[stack.DRV])[0])

    def test_legal_cardinality_and_deterministic_order(self):
        options = {"b": (2, {}), "a": (2, {}), "other": (-2, {})}
        self.assertEqual(stack.labels({}, options), ["a", "b"])
        self.assertEqual(stack.labels({}, {"only": (-3, {})}), ["only"])


if __name__ == "__main__":
    unittest.main()
