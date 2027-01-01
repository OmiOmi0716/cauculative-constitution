import json
import unittest
from pathlib import Path

from memory_provenance import (
    MemoryGraph, MemoryRecord, SourceRegistry, classify_error,
    encoding_consistency_report, evaluate_cases, root_cause_attribution,
)

SEEDS = Path(__file__).resolve().parents[1] / "benchmarks/memory_errors/seed_cases.json"


def predict(case):
    data = json.loads(SEEDS.read_text())
    r = case["record"]
    reg = SourceRegistry()
    src = reg.register(r["speaker"], r["source_kind"], 0.0, r["x"])
    rec = MemoryRecord(r["memory_id"], r["x"],
                       "src-missing" if r["missing_source"] else src.source_id,
                       0.0, c=r["c"], v=r["v"], kind=r["kind"],
                       entity=r["entity"], version=r["version"], meta=r["meta"])
    return classify_error(rec, reg, now=data["now"],
                          current_version=data["current_version"])


class TestMemoryProvenance(unittest.TestCase):
    def test_seed_cases_40_with_negatives(self):
        data = json.loads(SEEDS.read_text())
        self.assertEqual(len(data["cases"]), 40)
        result = evaluate_cases(data["cases"], predict)
        self.assertEqual(result["n_negative"], 10)
        # Honest metrics must beat dumb baselines on F1 to mean anything.
        self.assertGreater(result["f1"],
                           result["baselines"]["always_flag"]["f1"])
        # never_flag predicts no positives: precision (hence F1) is
        # undefined (None, ZERO_DENOMINATOR), not 0.0 to compare against.
        self.assertIsNone(result["baselines"]["never_flag"]["f1"])
        self.assertEqual(
            result["baselines"]["never_flag"]["undefined"]["precision"],
            {"reason": "ZERO_DENOMINATOR"})
        self.assertEqual(result["false_positive_rate"], 0.0)
        print("seed metrics:", {k: result[k] for k in
              ("precision", "recall", "f1", "false_positive_rate")},
              "always_flag_f1:", result["baselines"]["always_flag"]["f1"])

    def test_invalidation_cascades(self):
        g = MemoryGraph()
        g.add(MemoryRecord("a", "root", "s1", 0.0, v="VALID"))
        g.add(MemoryRecord("b", "derived", "s1", 1.0, p=("a",), v="VALID"))
        g.add(MemoryRecord("c", "decision", "s1", 2.0, p=("b",), v="VALID"))
        out = g.invalidate("a")
        self.assertEqual(out["affected"], ["b", "c"])
        self.assertEqual(g.records["b"].v, "CONFLICTED")
        rca = root_cause_attribution(g, "a")
        self.assertEqual(rca["affected"], ["b", "c"])

    def test_invalid_confidence_and_validity_rejected(self):
        with self.assertRaises(ValueError):
            MemoryRecord("x", "c", "s", 0.0, c=float("nan"))
        with self.assertRaises(ValueError):
            MemoryRecord("x", "c", "s", 0.0, v="MAYBE")

    def test_encoding_consistency(self):
        texts = ["the cat sat", "the cat sat down", "quantum field theory",
                 "stock market fell"]
        report = encoding_consistency_report(texts, [(0, 1)], [(0, 2), (1, 3)])
        self.assertIn("internal_disagreement_mean", report)
        self.assertGreater(report["discriminability_margin_encoder_a"], 0)


if __name__ == "__main__":
    unittest.main()
