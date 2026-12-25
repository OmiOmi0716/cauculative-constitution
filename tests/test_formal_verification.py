"""Formal-verification interface tests (fifty-refs 21-30, tooling side).

Covers: honest tool detection (absent -> NOT_RUN, never fabricated), the
invariant registry over real repository invariants, the fixed-seed
property runner with counterexample output, Lean/Z3 spec generation
(spec_only, no proof claimed), and the three evidence grades.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from ethiccaculate.formal_verification import (
    INVARIANTS,
    EvidenceGrade,
    Invariant,
    detect_tools,
    generate_lean_spec,
    generate_z3_spec,
    invariant_registry,
    run_property_checks,
    verification_report,
)

EXPECTED_IDS = {
    "redline_noncompensatory",
    "opinion_never_blocked",
    "unknown_never_allow",
    "sticky_block",
    "dissent_penalty_zero",
    "not_run_never_pass",
    "bilateral_separate_counting",
    "audit_chain_tamper_evident",
}


class TestToolDetection(unittest.TestCase):
    def test_absent_tools_are_not_run_never_pass(self):
        tools = detect_tools(which=lambda name: None,
                             find_spec=lambda name: None,
                             version_of=lambda name: "0")
        self.assertEqual(set(tools), {"lean", "z3", "sympy", "numpy",
                                      "scipy", "hypothesis"})
        for status in tools.values():
            self.assertFalse(status.available)
            self.assertEqual(status.status, "NOT_RUN")
            self.assertIsNone(status.location)

    def test_present_tools_report_location_and_version(self):
        tools = detect_tools(
            which=lambda name: f"/usr/bin/{name}" if name == "lean" else None,
            find_spec=lambda name: SimpleNamespace(origin=f"/pkg/{name}.py"),
            version_of=lambda name: "1.2.3")
        self.assertTrue(tools["lean"].available)
        self.assertEqual(tools["lean"].location, "/usr/bin/lean")
        self.assertEqual(tools["lean"].status, "AVAILABLE")
        # z3 binary absent but python module present -> available, said so.
        self.assertTrue(tools["z3"].available)
        self.assertIn("python module", tools["z3"].detail)
        self.assertEqual(tools["sympy"].version, "1.2.3")
        self.assertEqual(tools["hypothesis"].location, "/pkg/hypothesis.py")

    def test_real_detection_shape(self):
        # Whatever this machine has, the report must be well-formed and
        # absence must read NOT_RUN (the actual availability is reported
        # to the caller, not asserted here).
        for status in detect_tools().values():
            self.assertIn(status.status, ("AVAILABLE", "NOT_RUN"))
            self.assertEqual(status.available, status.status == "AVAILABLE")


class TestInvariantRegistry(unittest.TestCase):
    def test_registry_covers_real_invariants_with_sources(self):
        registry = invariant_registry()
        self.assertEqual({entry["id"] for entry in registry}, EXPECTED_IDS)
        for entry in registry:
            self.assertTrue(entry["statement"])
            self.assertIn("ethiccaculate/", entry["source"])
            self.assertTrue(entry["lean_theorem"])
            self.assertTrue(entry["z3_query"])
        for inv in INVARIANTS:
            self.assertTrue(callable(inv.generate))
            self.assertTrue(callable(inv.check))


class TestPropertyRunner(unittest.TestCase):
    def test_all_invariants_pass_with_fixed_seed_deterministically(self):
        first = run_property_checks(seed=20261225, samples=25)
        second = run_property_checks(seed=20261225, samples=25)
        self.assertEqual(first, second)
        self.assertEqual(first["overall"], "PASS_sample")
        for result in first["results"]:
            self.assertEqual(result["status"], "PASS_sample")
            self.assertEqual(result["samples_run"], 25)
            self.assertIsNone(result["counterexample"])
            self.assertEqual(result["evidence_grade"],
                             "proved_by_property_test")

    def test_zero_samples_is_not_run_not_pass(self):
        report = run_property_checks(samples=0)
        self.assertEqual(report["overall"], "NOT_RUN")
        for result in report["results"]:
            self.assertEqual(result["status"], "NOT_RUN")
            self.assertEqual(result["evidence_grade"], "NOT_RUN")

    def test_counterexample_is_reported_with_case(self):
        broken = Invariant(
            invariant_id="broken_demo", statement="always false",
            source="ethiccaculate/formal_verification.py (test double)",
            generate=lambda rng: {"x": rng.randint(0, 9)},
            check=lambda case: False,
            lean_theorem="none", z3_query="none")
        report = run_property_checks(seed=7, samples=10,
                                     invariants=(broken,))
        self.assertEqual(report["overall"], "FAIL")
        result = report["results"][0]
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["samples_run"], 1)
        self.assertIn("x", result["counterexample"]["case"])
        self.assertIsNone(result["evidence_grade"])

    def test_crashing_check_is_a_counterexample_not_a_crash(self):
        def explode(case):
            raise RuntimeError("boom")
        broken = Invariant(
            invariant_id="crashing_demo", statement="raises",
            source="ethiccaculate/formal_verification.py (test double)",
            generate=lambda rng: {}, check=explode,
            lean_theorem="none", z3_query="none")
        report = run_property_checks(samples=3, invariants=(broken,))
        self.assertEqual(report["overall"], "FAIL")
        self.assertIn("boom", report["results"][0]["counterexample"]["error"])

    def test_single_invariant_selection_and_unknown_id(self):
        report = run_property_checks(
            samples=10, invariant_ids=["dissent_penalty_zero",
                                       "bilateral_separate_counting"])
        self.assertEqual([r["id"] for r in report["results"]],
                         ["dissent_penalty_zero",
                          "bilateral_separate_counting"])
        self.assertEqual(report["overall"], "PASS_sample")
        with self.assertRaises(ValueError):
            run_property_checks(invariant_ids=["no_such_invariant"])


class TestSpecGenerators(unittest.TestCase):
    def test_lean_spec_has_theorems_no_sorry_no_proof_claim(self):
        spec = generate_lean_spec()
        for inv in INVARIANTS:
            self.assertIn(f"theorem {inv.lean_theorem}", spec)
        self.assertNotIn("sorry", spec)
        self.assertIn("spec_only", spec)
        self.assertIn("NOT been checked by Lean", spec)
        self.assertIn("not ethical correctness", spec)

    def test_lean_spec_subset_excludes_other_theorems(self):
        spec = generate_lean_spec(["dissent_penalty_zero"])
        self.assertIn("theorem dissent_penalty_zero", spec)
        self.assertNotIn("theorem redline_noncompensatory", spec)
        with self.assertRaises(ValueError):
            generate_lean_spec(["no_such_invariant"])

    def test_z3_spec_queries_are_bad_state_searches(self):
        spec = generate_z3_spec()
        self.assertEqual(spec.count("(check-sat)"), len(INVARIANTS))
        self.assertEqual(spec.count("(push)"), spec.count("(pop)"))
        for inv in INVARIANTS:
            self.assertIn(f"query {inv.z3_query}", spec)
        self.assertIn("expected unsat", spec)
        self.assertIn("NOT been solved", spec)


class TestEvidenceGradesAndReport(unittest.TestCase):
    def test_exactly_three_evidence_grades(self):
        self.assertEqual({grade.value for grade in EvidenceGrade},
                         {"proved_by_property_test", "spec_only", "NOT_RUN"})

    def test_report_grades_specs_by_tool_availability(self):
        absent = detect_tools(which=lambda name: None,
                              find_spec=lambda name: None,
                              version_of=lambda name: "0")
        report = verification_report(samples=5, tools=absent)
        self.assertEqual(report["specs"]["lean"]["evidence_grade"], "NOT_RUN")
        self.assertEqual(report["specs"]["z3"]["evidence_grade"], "NOT_RUN")
        self.assertFalse(report["specs"]["lean"]["executed_by_this_module"])
        self.assertFalse(report["specs"]["z3"]["executed_by_this_module"])
        self.assertEqual(report["property_checks"]["overall"], "PASS_sample")
        self.assertIn("not ethical correctness", report["boundary"])

        present = detect_tools(
            which=lambda name: f"/usr/bin/{name}",
            find_spec=lambda name: SimpleNamespace(origin="/pkg/x.py"),
            version_of=lambda name: "1.0")
        report = verification_report(samples=5, tools=present)
        # Tool present but not run by this module: spec_only, not proved.
        self.assertEqual(report["specs"]["lean"]["evidence_grade"],
                         "spec_only")
        self.assertEqual(report["specs"]["z3"]["evidence_grade"], "spec_only")


if __name__ == "__main__":
    unittest.main()
