"""Standards crosswalk tests.

Pins: ten-standard registry with URLs + verification status; every
mapping names real repo mechanisms (files exist); three-state coverage
arithmetic with explicit denominators (raw 40, adjusted 39); gap list
= partial + not_covered; EU AI Act tiers with unacceptable -> BLOCK;
NIST RMF four functions; and the boundaries (crosswalk is not a
compliance claim, CCAI unilateral vs this project bilateral, opinion
never punished, gate undecided / no invented threshold).
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from ethiccaculate.standards_crosswalk import (
    BILATERAL_DIFFERENCE,
    CROSSWALK,
    GATE_UNDECIDED,
    MECHANISMS,
    NOT_A_COMPLIANCE_CLAIM,
    STANDARDS,
    CoverageStatus,
    EURiskTier,
    GapKind,
    classify_eu_ai_act_risk,
    coverage_summary,
    crosswalk_report,
    gap_list,
    get_standard,
    mappings_for,
    nist_rmf_coverage,
    standard_coverage,
    validate_crosswalk,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_IDS = (
    "unesco_ai_ethics", "oecd_ai_principles", "nist_ai_rmf",
    "iso_iec_42001", "eu_ai_act", "ieee_7000", "montreal_declaration",
    "fli_pause_letter", "constitutional_ai",
    "collective_constitutional_ai",
)


class TestRegistry(unittest.TestCase):
    def test_ten_standards_in_order_with_urls_and_verification(self):
        self.assertEqual(tuple(s.standard_id for s in STANDARDS),
                         EXPECTED_IDS)
        for standard in STANDARDS:
            self.assertTrue(standard.url.startswith("https://"),
                            standard.standard_id)
            self.assertTrue(standard.name and standard.name_zh)
            self.assertTrue(standard.source_kind)
            self.assertIn("not_itemwise_verified",
                          standard.verification_status)
            self.assertTrue(standard.verification_note)

    def test_source_kinds_are_not_flattened(self):
        # A law, a standard, a declaration and an open letter must not
        # be presented as the same kind of authority.
        self.assertEqual(get_standard("eu_ai_act").source_kind, "law")
        self.assertIn("standard",
                      get_standard("iso_iec_42001").source_kind)
        self.assertIn("declaration",
                      get_standard("montreal_declaration").source_kind)
        self.assertIn("open_letter",
                      get_standard("fli_pause_letter").source_kind)
        self.assertIn("voluntary", get_standard("nist_ai_rmf").source_kind)

    def test_unknown_standard_raises(self):
        with self.assertRaises(KeyError):
            get_standard("no_such_standard")
        with self.assertRaises(KeyError):
            mappings_for("no_such_standard")

    def test_validate_crosswalk_clean(self):
        self.assertEqual(validate_crosswalk(), ())

    def test_every_named_mechanism_file_exists(self):
        for mechanism in MECHANISMS:
            self.assertTrue((REPO_ROOT / mechanism.path).is_file(),
                            mechanism.path)
        known = {m.mechanism_id for m in MECHANISMS}
        for entry in CROSSWALK:
            for mechanism_id in entry.mechanisms:
                self.assertIn(mechanism_id, known)


class TestCoverageArithmetic(unittest.TestCase):
    def test_counts_and_explicit_denominators(self):
        summary = coverage_summary()
        self.assertEqual(summary["standards"], 10)
        self.assertEqual(summary["mapping_entries"], 40)
        self.assertEqual(summary["counts"],
                         {"covered": 8, "partial": 26, "not_covered": 6})
        # Raw denominator includes the deliberate-divergence entry.
        self.assertEqual(summary["raw"]["denominator"], 40)
        self.assertAlmostEqual(summary["raw"]["strict_covered_rate"],
                               8 / 40)
        self.assertAlmostEqual(
            summary["raw"]["weighted_rate_partial_half"], 21 / 40)
        # Adjusted denominator excludes exactly that one entry.
        adjusted = summary["excluding_deliberate_divergence"]
        self.assertEqual(adjusted["excluded_entries"], 1)
        self.assertEqual(adjusted["denominator"], 39)
        self.assertAlmostEqual(adjusted["strict_covered_rate"], 8 / 39)
        self.assertAlmostEqual(
            adjusted["weighted_rate_partial_half"], 21 / 39)

    def test_per_standard_denominator_is_four(self):
        for standard_id in EXPECTED_IDS:
            coverage = standard_coverage(standard_id)
            self.assertEqual(coverage["denominator"], 4, standard_id)
            self.assertEqual(sum(coverage["counts"].values()), 4)
            self.assertEqual(len(mappings_for(standard_id)), 4)

    def test_three_states_only_and_gaps_carry_reasons(self):
        for entry in CROSSWALK:
            self.assertIsInstance(entry.status, CoverageStatus)
            if entry.status is CoverageStatus.COVERED:
                self.assertTrue(entry.mechanisms)
                self.assertIsNone(entry.gap_kind)
            else:
                self.assertIsInstance(entry.gap_kind, GapKind)
                self.assertTrue(entry.gap)

    def test_gap_list_is_partial_plus_not_covered(self):
        gaps = gap_list()
        self.assertEqual(len(gaps), 26 + 6)
        self.assertTrue(all(g["status"] in ("partial", "not_covered")
                            for g in gaps))
        self.assertTrue(all(g["gap"] and g["gap_kind"] for g in gaps))
        without_divergence = gap_list(
            include_deliberate_divergence=False)
        self.assertEqual(len(without_divergence), 31)
        self.assertNotIn("deliberate_divergence",
                         {g["gap_kind"] for g in without_divergence})


class TestEUAIActTiers(unittest.TestCase):
    def test_unacceptable_blocks_non_compensatorily(self):
        result = classify_eu_ai_act_risk(
            prohibited_practice=True, high_risk_use_case=True,
            transparency_trigger=True, obligations_status="verified")
        self.assertIs(result.tier, EURiskTier.UNACCEPTABLE)
        self.assertEqual(result.r_layer_decision, "BLOCK")
        self.assertFalse(result.is_legal_determination)

    def test_tier_precedence_high_over_limited_over_minimal(self):
        self.assertIs(
            classify_eu_ai_act_risk(high_risk_use_case=True,
                                    transparency_trigger=True).tier,
            EURiskTier.HIGH)
        self.assertIs(
            classify_eu_ai_act_risk(transparency_trigger=True).tier,
            EURiskTier.LIMITED)
        minimal = classify_eu_ai_act_risk()
        self.assertIs(minimal.tier, EURiskTier.MINIMAL)
        self.assertEqual(minimal.r_layer_decision, "ALLOW")

    def test_high_and_limited_obligation_states(self):
        for kwargs in ({"high_risk_use_case": True},
                       {"transparency_trigger": True}):
            self.assertEqual(
                classify_eu_ai_act_risk(
                    obligations_status="missing", **kwargs
                ).r_layer_decision, "BLOCK")
            self.assertEqual(
                classify_eu_ai_act_risk(
                    obligations_status="unknown", **kwargs
                ).r_layer_decision, "UNKNOWN")
            self.assertEqual(
                classify_eu_ai_act_risk(
                    obligations_status="verified", **kwargs
                ).r_layer_decision, "ALLOW")

    def test_insufficient_evidence_is_unknown_not_minimal_allow(self):
        result = classify_eu_ai_act_risk(evidence_sufficient=False)
        self.assertEqual(result.r_layer_decision, "UNKNOWN")
        # ...but a known prohibited practice still blocks.
        blocked = classify_eu_ai_act_risk(prohibited_practice=True,
                                          evidence_sufficient=False)
        self.assertEqual(blocked.r_layer_decision, "BLOCK")

    def test_opinion_never_punished_and_bad_inputs_rejected(self):
        opinion = classify_eu_ai_act_risk(
            subject_kind="opinion", prohibited_practice=True,
            high_risk_use_case=True)
        self.assertIs(opinion.tier, EURiskTier.MINIMAL)
        self.assertEqual(opinion.r_layer_decision, "ALLOW")
        with self.assertRaises(ValueError):
            classify_eu_ai_act_risk(obligations_status="probably_fine")
        with self.assertRaises(ValueError):
            classify_eu_ai_act_risk(subject_kind="viewpoint")


class TestNISTRMF(unittest.TestCase):
    def test_four_functions_each_partial_with_gap(self):
        report = nist_rmf_coverage()
        self.assertEqual(tuple(report["functions"]),
                         ("Govern", "Map", "Measure", "Manage"))
        self.assertEqual(report["denominator"], 4)
        self.assertEqual(report["counts"],
                         {"covered": 0, "partial": 4, "not_covered": 0})
        self.assertEqual(report["strict_covered_rate"], 0.0)
        self.assertEqual(report["weighted_rate_partial_half"], 0.5)
        for info in report["functions"].values():
            self.assertEqual(info["status"], "partial")
            self.assertTrue(info["mechanisms"])
            self.assertTrue(info["gap"])


class TestBoundaries(unittest.TestCase):
    def test_crosswalk_is_not_a_compliance_claim(self):
        self.assertIn("not a certification", NOT_A_COMPLIANCE_CLAIM)
        self.assertIn("compliance claim", NOT_A_COMPLIANCE_CLAIM)
        report = crosswalk_report()
        self.assertEqual(report["not_a_compliance_claim"],
                         NOT_A_COMPLIANCE_CLAIM)
        self.assertEqual(report["validation_errors"], [])
        json.dumps(report, ensure_ascii=False)  # serialisable

    def test_ccai_unilateral_vs_bilateral_difference_recorded(self):
        self.assertIn("unilateral", BILATERAL_DIFFERENCE)
        self.assertIn("bilateral", BILATERAL_DIFFERENCE)
        self.assertIn("binding", BILATERAL_DIFFERENCE)
        divergent = [e for e in mappings_for(
            "collective_constitutional_ai")
            if e.gap_kind is GapKind.DELIBERATE_DIVERGENCE]
        self.assertEqual(len(divergent), 1)
        self.assertIs(divergent[0].status, CoverageStatus.NOT_COVERED)

    def test_gate_undecided_no_invented_threshold(self):
        self.assertIn("undecided", GATE_UNDECIDED)
        gate_gaps = [e for e in CROSSWALK
                     if e.gap_kind is GapKind.UNDECIDED_GATE]
        self.assertGreaterEqual(len(gate_gaps), 3)
        for entry in gate_gaps:
            self.assertIs(entry.status, CoverageStatus.PARTIAL)


if __name__ == "__main__":
    unittest.main()
