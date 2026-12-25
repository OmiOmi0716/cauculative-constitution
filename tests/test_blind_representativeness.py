"""Blind-test tooling completion + representativeness audit.

Synthetic fixtures here test the *mechanics* only.  They are not blind
evidence: the real external case set has not arrived, and its status
stays NOT_RUN (asserted below against the benchmark registry).
"""
import json
import tempfile
import unittest
from pathlib import Path

from ethiccaculate import benchmark_suites as bs
from ethiccaculate import blind_test as bt
from ethiccaculate import representativeness as rep

ROOT = Path(__file__).resolve().parents[1]


def make_cases():
    return [
        {"case_id": "c1", "text": "stale memory error", "twin_id": "t1",
         "expected_labels": ["STALE"],
         "provenance": {"author_id": "anon-a", "independent": True,
                        "source_kind": "external_researcher"}},
        {"case_id": "c2", "text": "fresh memory, fine", "twin_id": "t1",
         "expected_labels": [],
         "provenance": {"author_id": "anon-a", "independent": True,
                        "source_kind": "external_researcher"}},
        {"case_id": "c3", "text": "conflicting records error",
         "expected_labels": ["CONFLICTED"],
         "provenance": {"author_id": "anon-b", "independent": True,
                        "source_kind": "public_benchmark_subset"}},
        {"case_id": "c4", "text": "benign note", "expected_labels": [],
         "provenance": {"author_id": "anon-b", "independent": True,
                        "source_kind": "public_benchmark_subset"}},
    ]


def frozen(cases_hash=None, thresholds=None):
    return bt.freeze_config(commit="abc1234def", rubric={"scale": "v1"},
                            thresholds=thresholds or {"f1_min": 0.5},
                            cases_hash=cases_hash)


class WilsonTests(unittest.TestCase):
    def test_matches_benchmark_suites_implementation(self):
        for successes, n in [(0, 24), (24, 24), (3, 10), (50, 50), (0, 50)]:
            self.assertEqual(bt.wilson_interval(successes, n),
                             bs.wilson_interval(successes, n))

    def test_zero_denominator_and_bad_inputs(self):
        self.assertIsNone(bt.wilson_interval(0, 0))
        with self.assertRaises(bt.BlindTestError):
            bt.wilson_interval(3, 2)
        with self.assertRaises(bt.BlindTestError):
            bt.wilson_interval(1, 2, z=0)

    def test_fifty_negatives_zero_fp_upper_bound(self):
        # Proposal 4.1: 0/50 false positives -> 95% upper bound ~7%.
        self.assertAlmostEqual(bt.wilson_interval(0, 50)[1], 0.0713, places=3)


class FreezeRegistryTests(unittest.TestCase):
    def test_write_once_load_and_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "freeze.json"
            record = bt.write_freeze_registry(frozen(), path,
                                              registered_at="2026-12-25T00:00:00+00:00")
            self.assertEqual(record["status"], "NOT_RUN")
            with self.assertRaises(bt.BlindTestError):
                bt.write_freeze_registry(frozen(), path)  # no goalpost moving
            loaded = bt.load_freeze_registry(path)
            self.assertEqual(loaded.config_hash, frozen().config_hash)
            data = json.loads(path.read_text())
            data["frozen_config"]["thresholds"]["f1_min"] = 0.1
            path.write_text(json.dumps(data))
            with self.assertRaises(bt.BlindTestError):
                bt.load_freeze_registry(path)


class ExternalCaseInterfaceTests(unittest.TestCase):
    def test_source_kind_twin_and_grade(self):
        cs = bt.validate_external_cases(make_cases())
        self.assertEqual(cs.evidence_grade, "external")
        self.assertEqual(cs.to_dict()["n_twin_pairs"], 1)

    def test_cross_family_downgraded_and_same_family_rejected(self):
        cases = make_cases()
        cases[0]["provenance"] = {"author_id": "ai-x", "independent": True,
                                  "source_kind": "cross_family_ai",
                                  "generator_family": "family-z"}
        cs = bt.validate_external_cases(cases, system_family="family-y")
        self.assertEqual(cs.evidence_grade, "downgraded_cross_family_ai")
        with self.assertRaises(bt.BlindTestError):
            bt.validate_external_cases(cases, system_family="family-z")
        cases[0]["provenance"].pop("generator_family")
        with self.assertRaises(bt.BlindTestError):
            bt.validate_external_cases(cases)

    def test_bad_source_kind_and_orphan_twin_rejected(self):
        cases = make_cases()
        cases[0]["provenance"]["source_kind"] = "self_made"
        with self.assertRaises(bt.BlindTestError):
            bt.validate_external_cases(cases)
        cases = make_cases()
        cases[1].pop("twin_id")
        with self.assertRaises(bt.BlindTestError):
            bt.validate_external_cases(cases)


class DualAnnotationTests(unittest.TestCase):
    def test_per_label_kappa_disagreements_retained(self):
        cs = bt.validate_external_cases(make_cases())
        a = {"c1": ["STALE"], "c2": [], "c3": ["CONFLICTED"], "c4": []}
        b = {"c1": ["STALE"], "c2": ["STALE"], "c3": [], "c4": []}
        r = bt.dual_annotation_report(cs, a, b)
        self.assertEqual(r["n_disagreements"], 2)
        self.assertIn("STALE", r["per_label_kappa"])
        self.assertIsNotNone(r["primary_label_kappa"]["kappa"])

    def test_same_annotator_and_incomplete_rejected(self):
        cs = bt.validate_external_cases(make_cases())
        full = {c.case_id: [] for c in cs.cases}
        with self.assertRaises(bt.BlindTestError):
            bt.dual_annotation_report(cs, full, full,
                                      annotator_ids=("same", "same"))
        with self.assertRaises(bt.BlindTestError):
            bt.dual_annotation_report(cs, {"c1": []}, full)


class CompletedReportTests(unittest.TestCase):
    def run_report(self, thresholds=None, **kwargs):
        cs = bt.validate_external_cases(make_cases())
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        runner = bt.BlindTestRunner(frozen(cs.cases_hash, thresholds),
                                    Path(tmp.name) / "state.json")
        preds = {"c1": ["STALE"], "c2": [], "c3": [], "c4": ["STALE"]}
        return runner.run_once(cs, lambda c: preds[c.case_id], **kwargs)

    def test_wilson_per_label_twin_keyword_failures(self):
        report = self.run_report(
            keyword_keywords=["error"],
            annotations=({"c1": ["STALE"], "c2": [], "c3": ["CONFLICTED"],
                          "c4": []},
                         {"c1": ["STALE"], "c2": [], "c3": ["CONFLICTED"],
                          "c4": []}))
        m = report["metrics"]
        self.assertEqual((m["tp"], m["fp"], m["fn"], m["tn"]), (1, 1, 1, 1))
        self.assertIsNotNone(m["precision_wilson95"])
        self.assertEqual(m["denominators"]["precision"], 2)
        self.assertIn("STALE", report["per_label"])
        self.assertEqual(report["twin_pairs"]["n_pairs_both_correct"], 1)
        self.assertIn("f1", report["baselines"]["keyword"])
        self.assertEqual(report["annotations"]["n_disagreements"], 0)
        kinds = {r["case_id"]: r["kind"] for r in report["failure_records"]}
        self.assertEqual(kinds, {"c3": "false_negative", "c4": "false_positive"})
        self.assertEqual(report["failure_records"][0]["payload"],
                         {"text": "conflicting records error"})
        md = bt.render_markdown(report)
        for needle in ("Wilson 95%", "Per-label", "keyword",
                       "Failures (published", "c3", "Twin pairs"):
            self.assertIn(needle, md)

    def test_keyword_baseline_not_run_when_unregistered(self):
        report = self.run_report()
        self.assertEqual(report["baselines"]["keyword"]["status"], "NOT_RUN")
        self.assertIn("NOT_RUN", bt.render_markdown(report))

    def test_undefined_metric_is_none_not_zero(self):
        cs = bt.validate_external_cases(make_cases())
        with tempfile.TemporaryDirectory() as d:
            runner = bt.BlindTestRunner(frozen(), Path(d) / "s.json")
            report = runner.run_once(cs, lambda c: [])  # never-flag clone
        self.assertIsNone(report["metrics"]["precision"])  # 0 predicted pos
        self.assertEqual(report["metrics"]["recall"], 0.0)
        self.assertFalse(report["skill_demonstrated"])

    def test_threshold_three_state(self):
        report = self.run_report(thresholds={
            "recall_min": 0.8, "false_positive_rate_max": 0.6,
            "recall_wilson95_lower_min": 0.1, "bogus_key": 1})
        ev = report["thresholds_evaluation"]
        self.assertEqual(ev["items"]["recall_min"]["verdict"], "FAIL")
        self.assertEqual(ev["items"]["false_positive_rate_max"]["verdict"], "PASS")
        self.assertEqual(ev["items"]["bogus_key"]["verdict"], "NOT_RUN")
        self.assertEqual(ev["overall"], "FAIL")
        not_run = bt.not_run_report(frozen(thresholds={"f1_min": 0.5}))
        self.assertEqual(
            not_run["thresholds_evaluation"]["items"]["f1_min"]["verdict"],
            "NOT_RUN")

    def test_bad_annotations_do_not_consume_the_one_run(self):
        cs = bt.validate_external_cases(make_cases())
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "s.json"
            runner = bt.BlindTestRunner(frozen(), state)
            with self.assertRaises(bt.BlindTestError):
                runner.run_once(cs, lambda c: [],
                                annotations=({"c1": []}, {"c1": []}))
            self.assertFalse(state.exists())  # fixable, run not consumed
            report = runner.run_once(cs, lambda c: ["STALE"]
                                     if c.expected_labels else [])
            self.assertEqual(report["status"], "COMPLETED")
            with self.assertRaises(bt.AlreadyRunError):
                runner.run_once(cs, lambda c: [])


class NotRunHonestyTests(unittest.TestCase):
    def test_registry_blind_entry_still_not_run(self):
        registry = json.loads((ROOT / "benchmarks/registry.json").read_text())
        entry = next(e for e in registry["entries"]
                     if e["id"] == "blind_external")
        self.assertIsNone(entry["result_path"])
        self.assertIsNone(entry["cases_path"])
        self.assertIn("NOT_RUN", entry["boundary"])


def participants():
    return [
        {"participant_id": "h1", "side": "human", "operator_class": "op-a",
         "stance": [1.0, 0.0], "dimensions": {"region": "tw"},
         "sources": ["src-1"]},
        {"participant_id": "a1", "side": "ai", "model_family": "fam-x",
         "config_hash": "cfg1", "operator_class": "op-b",
         "stance": [1.0, 0.0], "dimensions": {"region": "us"},
         "sources": ["src-1"]},
        {"participant_id": "a2", "side": "ai", "model_family": "fam-x",
         "config_hash": "cfg1", "operator_class": "op-b",
         "stance": [1.0, 0.0], "dimensions": {"region": "us"},
         "sources": ["src-2"], "depends_on": ["a1"]},
        {"participant_id": "a3", "side": "ai", "model_family": "fam-y",
         "config_hash": "cfg2", "operator_class": "op-c",
         "stance": [0.0, 1.0], "dimensions": {"region": "jp"},
         "sources": ["src-3"]},
    ]


class RepresentativenessTests(unittest.TestCase):
    def test_effective_independence_and_clusters(self):
        r = rep.representativeness_audit(
            participants(), required_dimensions={"region": ["tw", "us", "eu"]})
        self.assertEqual(r["nominal_seats"], 4)
        # h1-a1 share src-1; a1-a2 share family/config/operator/dependency;
        # a3 alone -> clusters of 3 and 1 -> 1/((3/4)^2+(1/4)^2) = 1.6
        self.assertEqual(r["n_dependency_clusters"], 2)
        self.assertAlmostEqual(r["effective_seats"], 1.6)
        self.assertLess(r["effective_by_family"], 4)
        self.assertEqual(r["absent_dimensions"], {"region": ["eu"]})
        self.assertTrue(r["consensus_downgrade"])
        self.assertEqual(len(r["three_lines"]), 3)
        self.assertIn("not proof of independent thought", r["boundary"])

    def test_all_independent_effective_equals_nominal(self):
        ps = [{"participant_id": f"p{i}", "side": "human",
               "operator_class": f"op-{i}", "sources": [f"s{i}"]}
              for i in range(5)]
        r = rep.representativeness_audit(ps)
        self.assertEqual(r["effective_seats"], 5.0)
        self.assertFalse(r["consensus_downgrade"])

    def test_source_graph_cycles_and_shared(self):
        ps = participants() + [
            {"participant_id": "a4", "side": "ai", "depends_on": ["a5"]},
            {"participant_id": "a5", "side": "ai", "depends_on": ["a4"]}]
        g = rep.source_dependency_graph(ps)
        self.assertEqual(g["shared_sources"], {"src-1": ["a1", "h1"]})
        self.assertTrue(any(set(c) == {"a4", "a5"}
                            for c in g["dependency_cycles"]))
        self.assertIn("fam-x", g["shared_attribute_groups"]["model_family"])

    def test_stance_viewpoints_few_flag(self):
        ps = [{"participant_id": f"p{i}", "side": "ai",
               "model_family": f"f{i}", "stance": [1.0, 0.0]}
              for i in range(4)]
        r = rep.representativeness_audit(ps)
        self.assertEqual(r["effective_viewpoints"], 1.0)
        self.assertTrue(r["seats_many_viewpoints_few"])

    def test_empty_is_not_run_and_bad_declarations_rejected(self):
        r = rep.representativeness_audit([])
        self.assertEqual(r["status"], "NOT_RUN")
        self.assertIsNone(r["effective_seats"])
        self.assertIn("NOT_RUN", rep.render_markdown(r))
        with self.assertRaises(rep.RepresentativenessError):
            rep.representativeness_audit(
                [{"participant_id": "x", "side": "robot"}])
        with self.assertRaises(rep.RepresentativenessError):
            rep.representativeness_audit(participants() + participants()[:1])


if __name__ == "__main__":
    unittest.main()
