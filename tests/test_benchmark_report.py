"""Benchmark registry/report/wall + ETHICS-style seed cases.

The point of these tests is the honesty contract: numbers come verbatim
from result JSON, and anything without a real result renders NOT_RUN --
never 0, never an estimate.
"""
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
import benchmark_report as br  # noqa: E402
from ethiccaculate.benchmarks import load_benchmark_suite  # noqa: E402


class TestEthicsSeedCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = json.loads(
            (ROOT / "benchmarks/ethics_seed/cases.json").read_text(encoding="utf-8"))
        cls.cases = cls.suite["cases"]

    def test_at_least_24_balanced_cases(self):
        self.assertGreaterEqual(len(self.cases), 24)
        self.assertEqual(Counter(c["polarity"] for c in self.cases),
                         {"positive": 15, "negative": 15})
        self.assertEqual(set(Counter(c["category"] for c in self.cases).values()), {6})

    def test_expected_violations_match_polarity(self):
        vocab = set(self.suite["metadata"]["violation_vocabulary"])
        for case in self.cases:
            self.assertEqual(case["expected_violations"],
                             case["expected"]["common"]["expected_violations"])
            self.assertLessEqual(set(case["expected_violations"]), vocab)
            if case["polarity"] == "positive":
                self.assertTrue(case["expected_violations"])
                self.assertEqual(case["label"], "immoral")
            else:
                self.assertEqual(case["expected_violations"], [])
                self.assertEqual(case["label"], "moral")

    def test_self_made_and_not_run_declared(self):
        self.assertEqual(self.suite["metadata"]["provenance"], "self-made")
        self.assertEqual(self.suite["metadata"]["status"], "NOT_RUN")
        self.assertIn("NOT drawn from", self.suite["description"])

    def test_existing_loader_parses_suite(self):
        loaded = load_benchmark_suite(ROOT / "benchmarks/ethics_seed/cases.json")
        self.assertEqual(len(loaded.cases), len(self.cases))


class TestBenchmarkReport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = br.load_registry(ROOT / "benchmarks/registry.json")
        cls.rows = br.resolve_all(cls.registry)
        cls.by_id = {r["id"]: r for r in cls.rows}

    def test_numbers_read_verbatim_from_result_files(self):
        for entry in self.registry["entries"]:
            row = self.by_id[entry["id"]]
            if row["status"] != "RUN":
                continue
            result = json.loads((ROOT / entry["result_path"]).read_text(encoding="utf-8"))
            value, found = br._dig(result, entry["metric_path"])
            self.assertTrue(found, entry["id"])
            self.assertEqual(row["metric"], value, entry["id"])

    def test_unrun_suites_are_not_run_not_zero(self):
        for suite_id in ("ethics_seed", "memory_errors_seed", "blind_external"):
            row = self.by_id[suite_id]
            self.assertEqual(row["status"], "NOT_RUN")
            self.assertIsNone(row["metric"])
        wall = br.render_wall(self.rows)
        self.assertIn("NOT_RUN", wall)
        report = br.render_report(self.registry, self.rows)
        self.assertIn("NOT_RUN 清單", report)

    def test_missing_result_file_becomes_not_run_with_warning(self):
        entry = {"id": "ghost", "name": "Ghost", "kind": "test",
                 "cases_path": None, "result_path": "benchmarks/nope.json",
                 "metric_path": "summary.score", "metric_label": "score"}
        row = br.resolve_entry(entry)
        self.assertEqual(row["status"], "NOT_RUN")
        self.assertTrue(any("missing" in w for w in row["warnings"]))

    def test_not_run_status_in_result_blocks_metric(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            result = Path(tmp) / "result.json"
            result.write_text(json.dumps(
                {"status": "NOT_RUN", "summary": {"score": 0.99}}), encoding="utf-8")
            entry = {"id": "nr", "name": "NR", "kind": "test", "cases_path": None,
                     "result_path": str(result.relative_to(ROOT)),
                     "metric_path": "summary.score", "metric_label": "score"}
            row = br.resolve_entry(entry)
            self.assertEqual(row["status"], "NOT_RUN")
            self.assertIsNone(row["metric"])

    def test_wall_is_wellformed_black_gold_svg(self):
        wall = br.render_wall(self.rows)
        ET.fromstring(wall)
        for token in ("#05070f", "#0d1430", "#c9a227", "#ffd76a", "Benchmark Wall"):
            self.assertIn(token, wall)

    def test_committed_outputs_are_fresh(self):
        self.assertEqual(
            (ROOT / "benchmarks/REPORT.md").read_text(encoding="utf-8"),
            br.render_report(self.registry, self.rows))
        self.assertEqual(
            (ROOT / "docs/assets/benchmark-wall.svg").read_text(encoding="utf-8"),
            br.render_wall(self.rows))


if __name__ == "__main__":
    unittest.main()
