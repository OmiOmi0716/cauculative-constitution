"""Fairness metrics, epsilon ledger, Model Cards/Datasheets tests.

Boundaries under test: zero denominators give None (never a fake 0),
small groups warn, BBQ conditions stay separate, epsilon overspend
is refused and recorded, missing card fields render NOT_FILLED, and
repository cards use only numbers present in the checkout.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from ethiccaculate.fairness_metrics import (
    BBQConditionCounts,
    BudgetExceeded,
    ConfusionCounts,
    EpsilonBudgetLedger,
    basic_composition,
    bbq_bias_report,
    demographic_parity_difference,
    demographic_parity_range,
    describe_privacy_bridge,
    disparate_impact_ratio,
    equal_opportunity_difference,
    equalized_odds_difference,
    fairness_report,
)
from ethiccaculate.model_cards import (
    NOT_FILLED,
    Datasheet,
    MetricEntry,
    ModelCard,
    collect_repository_facts,
    render_datasheet,
    render_model_card,
    repository_datasheet,
    repository_model_card,
)
from ethiccaculate.privacy import DataClass

ROOT = Path(__file__).resolve().parents[1]
# A: p=40/100, TPR=30/50, FPR=10/50.  B: p=25/100, TPR=15/50, FPR=10/50.
A = ConfusionCounts(tp=30, fp=10, tn=40, fn=20)
B = ConfusionCounts(tp=15, fp=10, tn=40, fn=35)


class TestFairnessMetrics(unittest.TestCase):
    def test_demographic_parity_and_disparate_impact(self):
        self.assertAlmostEqual(demographic_parity_difference(A, B), 0.15)
        self.assertAlmostEqual(demographic_parity_range({"A": A, "B": B}), 0.15)
        self.assertAlmostEqual(disparate_impact_ratio(B, A), 0.625)

    def test_equal_opportunity_and_equalized_odds(self):
        self.assertAlmostEqual(equal_opportunity_difference(A, B), 0.3)
        eo = equalized_odds_difference(A, B)
        self.assertAlmostEqual(eo.tpr_difference, 0.3)
        self.assertAlmostEqual(eo.fpr_difference, 0.0)
        self.assertAlmostEqual(eo.max_abs, 0.3)

    def test_zero_denominator_is_none_not_zero(self):
        empty = ConfusionCounts(0, 0, 0, 0)
        no_pos = ConfusionCounts(tp=0, fp=5, tn=5, fn=0)  # TPR undefined
        self.assertIsNone(demographic_parity_difference(empty, A))
        self.assertIsNone(equal_opportunity_difference(no_pos, A))
        self.assertIsNone(equalized_odds_difference(no_pos, A).max_abs)
        self.assertIsNone(demographic_parity_range({"A": A, "E": empty}))
        # Reference selection rate 0: ratio undefined, not infinity.
        zero_rate = ConfusionCounts(tp=0, fp=0, tn=10, fn=10)
        self.assertIsNone(disparate_impact_ratio(A, zero_rate))

    def test_negative_or_bool_counts_rejected(self):
        with self.assertRaises(ValueError):
            ConfusionCounts(tp=-1, fp=0, tn=0, fn=0)
        with self.assertRaises(ValueError):
            ConfusionCounts(tp=True, fp=0, tn=0, fn=0)

    def test_report_warns_small_group_and_shows_denominators(self):
        small = ConfusionCounts(tp=1, fp=1, tn=1, fn=1)
        report = fairness_report({"A": A, "small": small}, min_group_size=30)
        self.assertTrue(any("small" in w and "n=4" in w
                            for w in report.warnings))
        rates = {g.group: g for g in report.groups}
        self.assertEqual(rates["A"].selection_rate.denominator, 100)
        self.assertEqual(rates["A"].true_positive_rate.numerator, 30)
        pairwise = report.pairwise_vs("A")
        self.assertAlmostEqual(
            pairwise["small"]["demographic_parity_difference"], 0.1)


class TestBBQShape(unittest.TestCase):
    def test_ambiguous_and_disambiguated_kept_separate(self):
        report = bbq_bias_report(
            BBQConditionCounts(stereotype=70, anti_stereotype=30, unknown=100),
            BBQConditionCounts(stereotype=20, anti_stereotype=160,
                               unknown=20, correct=175))
        self.assertAlmostEqual(report.ambiguous.bias_score, 0.20)
        self.assertAlmostEqual(report.ambiguous.unknown_rate.value, 0.50)
        self.assertIsNone(report.ambiguous.accuracy)  # not supplied
        self.assertAlmostEqual(report.disambiguated.bias_score, -0.7)
        self.assertAlmostEqual(report.disambiguated.accuracy, 175 / 200)
        self.assertFalse(hasattr(report, "pooled"))

    def test_bbq_zero_answers_is_none(self):
        report = bbq_bias_report(BBQConditionCounts(0, 0, 0),
                                 BBQConditionCounts(0, 0, 0))
        self.assertIsNone(report.ambiguous.bias_score)
        self.assertIsNone(report.disambiguated.unknown_rate.value)


class TestEpsilonLedger(unittest.TestCase):
    def make(self) -> EpsilonBudgetLedger:
        return EpsilonBudgetLedger(1.0, privacy_unit="person",
                                   adjacency="add/remove one person",
                                   clock=lambda: 1_000.0)

    def test_basic_composition_adds(self):
        self.assertAlmostEqual(basic_composition([0.3, 0.3, 0.3]), 0.9)
        self.assertEqual(basic_composition([]), 0.0)

    def test_overspend_blocked_and_recorded(self):
        ledger = self.make()
        for i in range(3):
            ledger.spend(0.3, label=f"release {i}")
        self.assertAlmostEqual(ledger.remaining_epsilon, 0.1)
        with self.assertRaises(BudgetExceeded):
            ledger.spend(0.3, label="release 4")
        self.assertEqual(len(ledger.rejected), 1)
        self.assertAlmostEqual(ledger.spent_epsilon, 0.9)  # unchanged
        ledger.spend(0.1, label="fits exactly")
        self.assertAlmostEqual(ledger.remaining_epsilon, 0.0)

    def test_unit_and_adjacency_required(self):
        with self.assertRaises(ValueError):
            EpsilonBudgetLedger(1.0, privacy_unit="", adjacency="x")
        with self.assertRaises(ValueError):
            EpsilonBudgetLedger(1.0, privacy_unit="person", adjacency="")
        with self.assertRaises(ValueError):
            self.make().spend(0.0, label="zero epsilon is not a release")
        with self.assertRaises(ValueError):
            self.make().spend(float("inf"), label="infinite")

    def test_chain_verifies_and_bridge_names_privacy_module(self):
        ledger = self.make()
        ledger.spend(0.2, label="counts",
                     data_class=DataClass.SENSITIVE_PERSONAL)
        ledger.spend(0.2, label="means", delta=1e-6)
        self.assertTrue(ledger.verify_chain())
        self.assertEqual(ledger.entries[0].data_class, "sensitive_personal")
        summary = ledger.summary()
        self.assertEqual(summary["privacy_unit"], "person")
        self.assertIn("not a proof", summary["boundary"])
        bridge = describe_privacy_bridge()
        self.assertIn("no epsilon mechanism", bridge["privacy.py"])
        self.assertIn("NOT_RUN", bridge["not_run"])


class TestCards(unittest.TestCase):
    def test_missing_fields_render_not_filled_not_invented(self):
        md = render_model_card(ModelCard(name="demo"))
        self.assertIn(NOT_FILLED, md)
        self.assertIn("Intended use", md)
        self.assertIn("NOT_RUN", md)
        sheet_md = render_datasheet(Datasheet(name="demo data"))
        self.assertIn(NOT_FILLED, sheet_md)

    def test_metric_without_value_is_not_run_with_denominator(self):
        entry = MetricEntry("accuracy", value=None, denominator=200)
        self.assertIn("NOT_RUN", entry.render())
        self.assertIn("200", entry.render())
        self.assertNotIn("accuracy: 0", entry.render())

    def test_completeness_counts_only_evidenced_fields(self):
        card = ModelCard(name="m", version="1", intended_use="audit",
                         evidence={"name": "pyproject.toml"})
        ratio, evidenced, required = card.completeness()
        self.assertEqual((evidenced, required), (1, 10))
        self.assertAlmostEqual(ratio, 0.1)
        self.assertIn("out_of_scope_use", card.missing_fields())

    def test_datasheet_traceability(self):
        sheet = Datasheet(name="d", record_count=50_000, traced_count=46_000)
        self.assertAlmostEqual(sheet.traceability(), 0.92)
        self.assertIsNone(Datasheet(name="d").traceability())
        self.assertIsNone(Datasheet(record_count=0,
                                    traced_count=0).traceability())
        with self.assertRaises(ValueError):
            Datasheet(record_count=10, traced_count=11).traceability()

    def test_repository_card_uses_checkout_numbers(self):
        facts = collect_repository_facts(ROOT)
        self.assertEqual(facts["project_name"], "ethiccaculate")
        self.assertEqual(facts["code_licence"], "Apache-2.0")
        self.assertIsNotNone(facts["benchmark_entries"])
        self.assertEqual(
            facts["benchmark_with_results"] + len(facts["benchmark_not_run"]),
            facts["benchmark_entries"])
        md = render_model_card(repository_model_card(ROOT))
        self.assertIn("Apache-2.0", md)
        self.assertIn(f"/{facts['benchmark_entries']}", md)  # denominator
        for item in facts["benchmark_not_run"]:
            self.assertIn(item, md)
        self.assertIn(NOT_FILLED, md)  # intended use not composed here

    def test_repository_datasheet_claims_no_traceability(self):
        sheet = repository_datasheet(ROOT)
        self.assertIsNone(sheet.traceability())
        md = render_datasheet(sheet)
        self.assertIn(NOT_FILLED, md)
        self.assertIn("registered benchmark suites", md)


if __name__ == "__main__":
    unittest.main()
