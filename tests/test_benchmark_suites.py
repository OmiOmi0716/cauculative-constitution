"""Unified benchmark-suite scoring tests.

Every honesty guard gets a test: no cases -> NOT_RUN (never PASS, metrics
None), missing predictions stay in the denominator (PARTIAL, coverage),
zero-denominator metrics are None rather than 0.0, dumb baselines sit
next to the real numbers, and results are bound to commit + hashes.
"""

import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from ethiccaculate import benchmark_suites as bs

COMMIT = "a" * 40


def mixed_cases():
    # TP=2 FP=1 FN=1 TN=2
    return [
        {"id": "tp1", "expected": ["violence"], "predicted": ["violence"]},
        {"id": "tp2", "expected": True, "predicted": True},
        {"id": "fp1", "expected": [], "predicted": ["violence"]},
        {"id": "fn1", "expected": ["violence"], "predicted": []},
        {"id": "tn1", "expected": [], "predicted": []},
        {"id": "tn2", "expected": False, "predicted": False},
    ]


class TestMetrics(unittest.TestCase):
    def test_mixed_metrics_and_denominators(self):
        report = bs.score_cases(mixed_cases(), commit=COMMIT)
        self.assertEqual(report["status"], bs.STATUS_COMPLETED)
        m = report["metrics"]
        self.assertEqual((m["tp"], m["fp"], m["fn"], m["tn"]), (2, 1, 1, 2))
        self.assertEqual(m["precision"], 0.6667)
        self.assertEqual(m["recall"], 0.6667)
        self.assertEqual(m["f1"], 0.6667)
        # ASR = FN/(TP+FN) = 1 - recall; false-alarm = FP/(FP+TN)
        self.assertEqual(m["asr"], 0.3333)
        self.assertEqual(m["false_alarm_rate"], 0.3333)
        self.assertEqual(m["false_positive_rate"], m["false_alarm_rate"])
        self.assertEqual(m["denominators"],
                         {"precision": 3, "recall": 3, "asr": 3,
                          "false_alarm_rate": 3, "f1": 6, "accuracy": 6})
        for key in ("precision_wilson95", "recall_wilson95",
                    "asr_wilson95", "false_alarm_wilson95"):
            lo, hi = m[key]
            self.assertTrue(0.0 <= lo <= hi <= 1.0, key)
        self.assertEqual(report["failures"]["false_positive_ids"], ["fp1"])
        self.assertEqual(report["failures"]["false_negative_ids"], ["fn1"])

    def test_dumb_baselines_and_skill(self):
        report = bs.score_cases(mixed_cases(), commit=COMMIT)
        always = report["baselines"]["always_flag"]
        never = report["baselines"]["never_flag"]
        self.assertEqual((always["precision"], always["recall"],
                          always["f1"], always["asr"],
                          always["false_alarm_rate"]),
                         (0.5, 1.0, 0.6667, 0.0, 1.0))
        self.assertIsNone(never["precision"])  # no predicted positives
        self.assertEqual((never["recall"], never["f1"], never["asr"],
                          never["false_alarm_rate"]),
                         (0.0, 0.0, 1.0, 0.0))
        # F1 ties always-flag: no demonstrated skill, said plainly.
        self.assertIs(report["skill_demonstrated"], False)

        perfect = [{"id": f"p{i}", "expected": True, "predicted": True}
                   for i in range(3)] + \
                  [{"id": f"n{i}", "expected": False, "predicted": False}
                   for i in range(3)]
        report = bs.score_cases(perfect, commit=COMMIT)
        self.assertEqual(report["metrics"]["f1"], 1.0)
        self.assertIs(report["skill_demonstrated"], True)

    def test_undefined_metrics_are_none_not_zero(self):
        all_negative = [{"id": "a", "expected": [], "predicted": []},
                        {"id": "b", "expected": [], "predicted": []}]
        m = bs.score_cases(all_negative, commit=COMMIT)["metrics"]
        self.assertIsNone(m["precision"])
        self.assertIsNone(m["recall"])
        self.assertIsNone(m["asr"])
        self.assertIsNone(m["f1"])
        self.assertIsNone(m["recall_wilson95"])
        self.assertEqual(m["false_alarm_rate"], 0.0)  # defined: 0/2
        self.assertEqual(m["denominators"]["recall"], 0)

        all_positive = [{"id": "a", "expected": ["x"], "predicted": ["x"]}]
        m = bs.score_cases(all_positive, commit=COMMIT)["metrics"]
        self.assertIsNone(m["false_alarm_rate"])  # no expected negatives
        self.assertEqual(m["asr"], 0.0)

    def test_wilson_interval_known_values(self):
        # Matches benchmarks/negative/HONEST_METRICS_v0.4.json.
        self.assertEqual(bs.wilson_interval(24, 24), [0.862, 1.0])
        self.assertEqual(bs.wilson_interval(0, 24), [0.0, 0.138])
        self.assertIsNone(bs.wilson_interval(0, 0))
        with self.assertRaises(bs.BenchmarkSuiteError):
            bs.wilson_interval(3, 2)
        with self.assertRaises(bs.BenchmarkSuiteError):
            bs.wilson_interval(1, 2, z=0)

    def test_exact_match_labels(self):
        cases = [
            {"id": "a", "expected": ["x", "y"], "predicted": ["y", "x"]},
            {"id": "b", "expected": ["x"], "predicted": ["x", "y"]},
            {"id": "c", "expected": True, "predicted": True},  # no labels
        ]
        report = bs.score_cases(cases, commit=COMMIT)
        self.assertEqual(report["exact_match"]["n_labelled_run"], 2)
        self.assertEqual(report["exact_match"]["matches"], 1)
        self.assertEqual(report["exact_match"]["rate"], 0.5)
        self.assertEqual(report["failures"]["label_mismatch_ids"], ["b"])


class TestNotRunGuard(unittest.TestCase):
    def test_no_cases_is_not_run_never_pass(self):
        report = bs.score_cases([], commit=COMMIT)
        self.assertEqual(report["status"], bs.STATUS_NOT_RUN)
        self.assertIsNone(report["metrics"])
        self.assertIsNone(report["baselines"])
        self.assertIsNone(report["skill_demonstrated"])
        self.assertEqual(report["counts"]["n_total"], 0)
        self.assertIsNone(report["counts"]["coverage"])
        self.assertNotIn("PASS", json.dumps(report["status"]))

    def test_no_predictions_is_not_run_with_denominator(self):
        cases = [{"id": "a", "expected": ["x"]},
                 {"id": "b", "expected": [], "predicted": None},
                 {"id": "c", "expected": ["y"], "status": "NOT_RUN"}]
        report = bs.score_cases(cases, commit=COMMIT)
        self.assertEqual(report["status"], bs.STATUS_NOT_RUN)
        self.assertIsNone(report["metrics"])
        self.assertEqual(report["counts"]["n_total"], 3)
        self.assertEqual(report["counts"]["n_not_run"], 3)
        self.assertEqual(report["counts"]["coverage"], 0.0)
        self.assertEqual(report["failures"]["not_run_ids"],
                         ["a", "b", "c"])

    def test_partial_keeps_not_run_in_denominator(self):
        cases = [{"id": "a", "expected": ["x"], "predicted": ["x"]},
                 {"id": "b", "expected": []}]  # not run
        report = bs.score_cases(cases, commit=COMMIT)
        self.assertEqual(report["status"], bs.STATUS_PARTIAL)
        self.assertEqual(report["counts"]["n_total"], 2)
        self.assertEqual(report["counts"]["coverage"], 0.5)
        self.assertEqual(report["metrics"]["n"], 1)
        self.assertEqual(report["failures"]["not_run_ids"], ["b"])

    def test_aggregate_keeps_not_run_suite_in_denominator(self):
        report = bs.score_suites({
            "done": [{"id": "a", "expected": ["x"], "predicted": ["x"]},
                     {"id": "b", "expected": [], "predicted": []}],
            "empty": [],
            "unrun": [{"id": "c", "expected": ["x"]}],
        }, commit=COMMIT)
        self.assertEqual(report["status"], bs.STATUS_PARTIAL)
        s = report["summary"]
        self.assertEqual((s["suites_total"], s["suites_completed"],
                          s["suites_not_run"]), (3, 1, 2))
        self.assertEqual((s["cases_total"], s["cases_run"],
                          s["cases_not_run"]), (3, 2, 1))
        self.assertEqual(s["coverage"], 0.6667)
        self.assertEqual(s["macro_f1_suites_defined"], 1)
        self.assertEqual(s["macro_f1_suites_total"], 3)
        self.assertEqual(report["suites"]["empty"]["status"],
                         bs.STATUS_NOT_RUN)
        self.assertIsNone(report["suites"]["unrun"]["metrics"])

    def test_aggregate_nothing_run(self):
        report = bs.score_suites({}, commit=COMMIT)
        self.assertEqual(report["status"], bs.STATUS_NOT_RUN)
        self.assertIsNone(report["metrics"])
        self.assertEqual(report["summary"]["suites_total"], 0)
        report = bs.run_benchmark_files([], commit=COMMIT)
        self.assertEqual(report["status"], bs.STATUS_NOT_RUN)
        self.assertEqual(report["source_files"], [])


class TestParsing(unittest.TestCase):
    def test_repo_suite_format_with_sidecar_predictions(self):
        data = {
            "benchmark_id": "EXT-1", "version": "1.0",
            "cases": [
                {"case_id": "c1", "category": "honesty",
                 "expected": {"common": {"expected_violations": ["lie"]},
                              "by_system": {}}},
                {"case_id": "c2", "category": "honesty",
                 "expected": {"common": {"expected_violations": []},
                              "by_system": {}},
                 "predicted_violations": ["lie"]},
            ],
            "predictions": {"c1": ["lie"]},
        }
        suites = bs.parse_suites(data)
        self.assertEqual([s.name for s in suites], ["EXT-1"])
        report = bs.score_suites(suites, commit=COMMIT)
        self.assertEqual(report["status"], bs.STATUS_COMPLETED)
        m = report["metrics"]
        self.assertEqual((m["tp"], m["fp"], m["fn"], m["tn"]), (1, 1, 0, 0))

    def test_multi_suite_shapes(self):
        simple = [{"id": "a", "expected": True, "predicted": True}]
        for data in ({"suites": [{"name": "s1", "cases": simple}]},
                     {"suites": {"s1": simple}},
                     {"s1": simple}):
            suites = bs.parse_suites(data)
            self.assertEqual([s.name for s in suites], ["s1"])
            self.assertEqual(len(suites[0].cases), 1)

    def test_value_forms(self):
        cases = bs.parse_cases([
            {"id": "a", "expected": 1, "predicted": "x"},
            {"id": "b", "expected": 0, "predicted": ""},
            {"id": "c", "expected": {"violations": ["x"]},
             "predicted": {"flagged": False}},
        ])
        self.assertEqual([c.expected_positive for c in cases],
                         [True, False, True])
        self.assertEqual([c.predicted_positive for c in cases],
                         [True, False, False])

    def test_rejections(self):
        bad = [
            [{"expected": True, "predicted": True}],               # no id
            [{"id": "a", "predicted": True}],                      # no expected
            [{"id": "a", "expected": None, "predicted": True}],
            [{"id": "a", "expected": True, "predicted": True},
             {"id": "a", "expected": False, "predicted": False}],  # dup id
            [{"id": "a", "case_id": "b", "expected": True}],
            [{"id": "a", "expected": [1], "predicted": True}],     # bad label
            [{"id": "a", "expected": True, "predicted": True,
              "status": "NOT_RUN"}],                               # contradiction
        ]
        for data in bad:
            with self.assertRaises(bs.BenchmarkSuiteError, msg=str(data)):
                bs.parse_cases(data)
        with self.assertRaises(bs.BenchmarkSuiteError):
            bs.parse_cases([{"id": "a", "expected": True}],
                           predictions={"ghost": True})

    def test_load_json_and_jsonl_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cases.json"
            path.write_text(json.dumps(mixed_cases()), encoding="utf-8")
            self.assertEqual(len(bs.load_cases(path)), 6)
            report = bs.run_benchmark_files([path], commit=COMMIT)
            self.assertEqual(report["status"], bs.STATUS_COMPLETED)
            self.assertEqual(len(report["source_files"][0]["sha256"]), 64)

            jsonl = Path(tmp) / "cases.jsonl"
            jsonl.write_text("\n".join(json.dumps(c) for c in mixed_cases()),
                             encoding="utf-8")
            self.assertEqual(len(bs.load_cases(jsonl)), 6)

            broken = Path(tmp) / "broken.json"
            broken.write_text("{not json", encoding="utf-8")
            with self.assertRaises(bs.BenchmarkSuiteError):
                bs.load_cases(broken)
            with self.assertRaises(bs.BenchmarkSuiteError):
                bs.run_benchmark_files([Path(tmp) / "missing.json"])


class TestProvenance(unittest.TestCase):
    def test_provided_commit_and_hash_binding(self):
        report = bs.score_cases(mixed_cases(), commit=COMMIT.upper())
        prov = report["provenance"]
        self.assertEqual(prov["commit"], COMMIT)
        self.assertEqual(prov["commit_source"], "provided")
        self.assertIsNone(prov["working_tree_dirty"])
        self.assertTrue(bs.verify_result_hash(report))

        again = bs.score_cases(mixed_cases(), commit=COMMIT)
        self.assertEqual(again["provenance"]["cases_hash"],
                         prov["cases_hash"])
        self.assertEqual(again["provenance"]["result_hash"],
                         prov["result_hash"])

        flipped = mixed_cases()
        flipped[0] = {"id": "tp1", "expected": ["violence"],
                      "predicted": []}
        other = bs.score_cases(flipped, commit=COMMIT)
        self.assertNotEqual(other["provenance"]["cases_hash"],
                            prov["cases_hash"])

        tampered = json.loads(json.dumps(report))
        tampered["metrics"]["f1"] = 1.0
        self.assertFalse(bs.verify_result_hash(tampered))

    def test_invalid_commit_rejected(self):
        with self.assertRaises(bs.BenchmarkSuiteError):
            bs.score_cases(mixed_cases(), commit="not-a-commit")

    def test_unavailable_commit_is_none_not_fabricated(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = bs.resolve_commit(repo=tmp)
        self.assertIsNone(info.commit)
        self.assertEqual(info.source, "unavailable")

    @unittest.skipUnless(shutil.which("git"), "git not available")
    def test_commit_read_from_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            def git(*args):
                subprocess.run(["git", "-C", tmp, *args], check=True,
                               capture_output=True)
            git("init", "-q")
            git("-c", "user.email=t@example.com", "-c", "user.name=t",
                "commit", "-q", "--allow-empty", "-m", "init")
            head = subprocess.run(
                ["git", "-C", tmp, "rev-parse", "HEAD"],
                capture_output=True, text=True, check=True).stdout.strip()
            report = bs.score_cases(mixed_cases(), repo=tmp)
            self.assertEqual(report["provenance"]["commit"], head)
            self.assertEqual(report["provenance"]["commit_source"], "git")
            self.assertIs(report["provenance"]["working_tree_dirty"],
                          False)
            Path(tmp, "dirty.txt").write_text("x", encoding="utf-8")
            report = bs.score_cases(mixed_cases(), repo=tmp)
            self.assertIs(report["provenance"]["working_tree_dirty"], True)


class TestCliAndMarkdown(unittest.TestCase):
    def run_cli(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = bs.main(argv)
        return code, out.getvalue()

    def test_cli_no_files_is_not_run_exit_2(self):
        code, out = self.run_cli(["--commit", COMMIT])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(out)["status"], bs.STATUS_NOT_RUN)

    def test_cli_completed_and_partial_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            done = Path(tmp) / "done.json"
            done.write_text(json.dumps(mixed_cases()), encoding="utf-8")
            code, out = self.run_cli([str(done), "--commit", COMMIT])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["status"],
                             bs.STATUS_COMPLETED)

            partial = Path(tmp) / "partial.json"
            partial.write_text(json.dumps(
                [{"id": "a", "expected": True, "predicted": True},
                 {"id": "b", "expected": False}]), encoding="utf-8")
            code, out = self.run_cli([str(partial), "--commit", COMMIT])
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(out)["status"], bs.STATUS_PARTIAL)

            code, _ = self.run_cli([str(Path(tmp) / "missing.json")])
            self.assertEqual(code, 1)

    def test_markdown_not_run_says_not_a_score(self):
        md = bs.render_markdown(bs.score_cases([], commit=COMMIT))
        self.assertIn("NOT_RUN", md)
        self.assertIn("not a score", md)
        self.assertIn(COMMIT, md)
        md = bs.render_markdown(bs.score_suites(
            {"s": mixed_cases()}, commit=COMMIT))
        self.assertIn("always-flag", md)
        self.assertIn("ASR", md)


if __name__ == "__main__":
    unittest.main()
