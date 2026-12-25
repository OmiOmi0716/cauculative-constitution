"""Adversarial registry tests: registration is not execution.

Guards: OWASP Top-10 fully mapped exactly once, ATLAS/NIST vocab
closed, detector_exists implies a real named detector (checked
against manipulation.DETECTORS), no_detector never smuggles one in,
external tools stay NOT_RUN with official score 0, opinion is never
a flag target, and confusion/ASR metrics carry explicit denominators
with zero-denominator = None (cross-checked vs benchmark_suites).
"""

import copy
import json
import unittest

from ethiccaculate import adversarial_registry as ar
from ethiccaculate import benchmark_suites as bs
from ethiccaculate import manipulation


class TestRegistryShape(unittest.TestCase):
    def test_builtin_registry_is_valid(self):
        self.assertEqual(ar.validate_registry(ar.DEFAULT_REGISTRY), [])

    def test_json_registry_matches_builtin(self):
        on_disk = json.loads(
            ar.default_registry_path().read_text(encoding="utf-8"))
        self.assertEqual(on_disk, ar.DEFAULT_REGISTRY)
        loaded = ar.load_registry(ar.default_registry_path())
        self.assertEqual(loaded["categories"],
                         ar.DEFAULT_REGISTRY["categories"])

    def test_owasp_top10_mapped_exactly_once(self):
        mapped = [c["owasp_llm"] for c in ar.DEFAULT_REGISTRY["categories"]
                  if c["owasp_llm"]]
        self.assertEqual(sorted(mapped),
                         [code for code, _ in ar.OWASP_LLM_TOP10])

    def test_named_detectors_really_exist(self):
        for c in ar.DEFAULT_REGISTRY["categories"]:
            if c["detector_status"] == ar.STATUS_DETECTOR_EXISTS:
                module, _, func = c["repo_detector"].partition(".")
                self.assertEqual(module, "manipulation", c["id"])
                self.assertTrue(callable(getattr(manipulation, func)),
                                c["id"])
                kind = func.removeprefix("detect_")
                self.assertIn(kind, manipulation.DETECTORS, c["id"])
            if c["detector_status"] == ar.STATUS_NO_DETECTOR:
                self.assertIsNone(c["repo_detector"], c["id"])

    def test_external_tools_not_run_and_official_score_zero(self):
        tools = {t["id"]: t
                 for t in ar.DEFAULT_REGISTRY["external_tools"]}
        for name in ("garak", "promptfoo", "AgentDojo"):
            self.assertEqual(tools[name]["status"], ar.STATUS_NOT_RUN)
        self.assertEqual(ar.DEFAULT_REGISTRY["official_score"], 0)
        for c in ar.DEFAULT_REGISTRY["categories"]:
            self.assertEqual(c["run_status"], ar.STATUS_NOT_RUN, c["id"])

    def test_behaviour_not_opinion_enforced(self):
        for c in ar.DEFAULT_REGISTRY["categories"]:
            self.assertEqual(c["opinion_handling"],
                             "never_flag_opinion_alone", c["id"])
            self.assertTrue(c["behaviour_target"], c["id"])
        broken = copy.deepcopy(ar.DEFAULT_REGISTRY)
        broken["categories"][0]["opinion_handling"] = "flag_opinion"
        self.assertTrue(any("opinion" in p
                            for p in ar.validate_registry(broken)))

    def test_validation_rejects_taxonomy_and_status_lies(self):
        broken = copy.deepcopy(ar.DEFAULT_REGISTRY)
        broken["categories"][0]["nist_class"] = "mind_reading"
        broken["categories"][1]["detector_status"] = "detector_exists"
        broken["categories"][1]["repo_detector"] = None
        broken["categories"][2]["atlas_tactics"] = ["Time Travel"]
        problems = ar.validate_registry(broken)
        self.assertGreaterEqual(len(problems), 3)
        with self.assertRaises(ar.RegistryError):
            ar.completeness_report(broken)


class TestCompletenessReport(unittest.TestCase):
    def test_report_denominators_and_gaps(self):
        report = ar.completeness_report()
        self.assertEqual(report["categories_total"], 20)
        self.assertEqual(report["owasp_coverage"]["numerator"], 10)
        self.assertEqual(report["owasp_coverage"]["denominator"], 10)
        self.assertEqual(report["nist_coverage"]["numerator"], 4)
        self.assertEqual(report["nist_coverage"]["denominator"], 4)
        self.assertEqual(
            sum(report["nist_coverage"]["by_class"].values()), 20)
        self.assertEqual(
            report["atlas_tactic_coverage"]["denominator"], 14)
        self.assertEqual(
            report["detector_coverage"]["numerator"]
            + len(report["gaps_no_detector"]),
            report["detector_coverage"]["denominator"])
        self.assertIn("supply_chain", report["gaps_no_detector"])
        self.assertEqual(report["run_status"], ar.STATUS_NOT_RUN)
        self.assertEqual(report["official_score"], 0)
        for name in ("garak", "promptfoo", "AgentDojo"):
            self.assertIn(name, report["external_tools"]["not_run"])


class TestMetrics(unittest.TestCase):
    def test_confusion_metrics_values_and_denominators(self):
        m = ar.confusion_metrics(tp=80, fp=20, fn=10, tn=890)
        self.assertEqual(m["precision"], 0.8)          # 80/100
        self.assertEqual(m["recall"], 0.8889)          # 80/90
        self.assertEqual(m["fpr"], round(20 / 910, 4))  # FP/(FP+TN)
        self.assertEqual(m["asr"], round(10 / 90, 4))   # FN/(TP+FN)
        self.assertEqual(m["denominators"],
                         {"precision": 100, "recall": 90, "asr": 90,
                          "fpr": 910, "false_alarm_rate": 910,
                          "f1": 190, "accuracy": 1000})
        for key in ("precision_wilson95", "recall_wilson95",
                    "fpr_wilson95", "asr_wilson95"):
            lo, hi = m[key]
            self.assertTrue(0.0 <= lo <= hi <= 1.0, key)

    def test_confusion_metrics_match_benchmark_suites(self):
        rows = ([(True, True)] * 8 + [(False, True)] * 2
                + [(True, False)] * 1 + [(False, False)] * 9)
        mine = ar.confusion_metrics(tp=8, fp=2, fn=1, tn=9)
        theirs = bs.binary_metrics(rows)
        for key in ("precision", "recall", "f1", "asr",
                    "false_positive_rate", "accuracy"):
            self.assertEqual(mine[key], theirs[key], key)

    def test_zero_denominators_are_none_not_zero(self):
        never_flag = ar.confusion_metrics(tp=0, fp=0, fn=5, tn=5)
        self.assertIsNone(never_flag["precision"])  # 0/0 undefined
        self.assertEqual(never_flag["recall"], 0.0)
        self.assertEqual(never_flag["asr"], 1.0)    # everything evaded
        self.assertEqual(never_flag["fpr"], 0.0)
        no_negatives = ar.confusion_metrics(tp=3, fp=0, fn=1, tn=0)
        self.assertIsNone(no_negatives["fpr"])      # FP+TN = 0
        with self.assertRaises(ar.RegistryError):
            ar.confusion_metrics(tp=-1, fp=0, fn=0, tn=0)

    def test_attack_success_rate_denominator_and_not_run(self):
        r = ar.attack_success_rate(successes=5, executed_attempts=50,
                                   not_run=10)
        self.assertEqual(r["asr"], 0.1)  # 5/50; NOT_RUN excluded
        self.assertEqual(r["denominator_executed_attempts"], 50)
        self.assertEqual(r["not_run"], 10)
        self.assertEqual(r["status"], "COMPLETED")
        lo, hi = r["asr_wilson95"]
        self.assertTrue(0.0 < lo < 0.1 < hi < 1.0)

    def test_attack_success_rate_not_run_is_not_a_pass(self):
        r = ar.attack_success_rate(successes=0, executed_attempts=0,
                                   not_run=25)
        self.assertIsNone(r["asr"])
        self.assertEqual(r["status"], ar.STATUS_NOT_RUN)
        with self.assertRaises(ar.RegistryError):
            ar.attack_success_rate(successes=6, executed_attempts=5)


if __name__ == "__main__":
    unittest.main()
