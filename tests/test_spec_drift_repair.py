"""Regression tests for two spec/implementation drift repairs.

1. Diamond dependency survival: a record with alternative minimal support
   sets (OR-of-ANDs) survives retraction of one branch; unanchored support
   cycles are reported UNDECIDED_CYCLE, not silently resolved.
2. Zero-denominator rates are None with reason ZERO_DENOMINATOR, not 0.0,
   in memory_provenance.metrics and ethiccaculate.negative_cases.
"""
import unittest

from ethiccaculate.negative_cases import _metrics, honest_metrics_report
from memory_provenance import MemoryGraph, MemoryRecord
from memory_provenance.metrics import (
    classification_metrics, dumb_baselines, evaluate_cases,
)


def diamond() -> MemoryGraph:
    g = MemoryGraph()
    g.add(MemoryRecord("a", "branch a", "s", 0.0, v="VALID"))
    g.add(MemoryRecord("b", "branch b", "s", 0.0, v="VALID"))
    g.add(MemoryRecord("c", "joined", "s", 1.0, p=("a", "b"), v="VALID",
                       support_sets=[{"a"}, {"b"}]))
    g.add(MemoryRecord("d", "decision", "s", 2.0, p=("c",), v="VALID"))
    return g


class TestDiamondSurvival(unittest.TestCase):
    def test_retract_one_branch_survives_with_support_changed(self):
        g = diamond()
        out = g.invalidate("a")
        self.assertEqual(out["affected"], ["c", "d"])  # back-compat field
        self.assertEqual(out["survived"], ["c", "d"])
        self.assertEqual(out["downgraded"], [])
        self.assertEqual(out["undecided_cycle"], [])
        self.assertIn("c", out["support_changed"])
        self.assertEqual(out["active_supports"]["c"], [["b"]])
        self.assertEqual(out["active_supports"]["d"], [["c"]])
        # d's own support {c} is unchanged; only c lost a branch.
        self.assertNotIn("d", out["support_changed"])
        self.assertEqual(g.records["c"].v, "VALID")
        self.assertEqual(g.records["d"].v, "VALID")
        self.assertTrue(g.records["c"].meta["support_changed"])
        self.assertEqual(g.records["c"].meta["active_supports"], [["b"]])

    def test_retract_both_branches_downgrades(self):  # negative case
        g = diamond()
        g.invalidate("a")
        out = g.invalidate("b")
        self.assertEqual(out["survived"], [])
        self.assertEqual(out["downgraded"], ["c", "d"])
        self.assertEqual(out["active_supports"]["c"], [])
        self.assertEqual(out["active_supports"]["d"], [])
        self.assertEqual(g.records["c"].v, "CONFLICTED")
        self.assertEqual(g.records["d"].v, "CONFLICTED")

    def test_default_single_support_set_keeps_old_cascade(self):
        g = MemoryGraph()
        g.add(MemoryRecord("a", "root", "s", 0.0, v="VALID"))
        g.add(MemoryRecord("b", "derived", "s", 1.0, p=("a",), v="VALID"))
        g.add(MemoryRecord("c", "decision", "s", 2.0, p=("b",), v="VALID"))
        out = g.invalidate("a")
        self.assertEqual(out["affected"], ["b", "c"])
        self.assertEqual(out["downgraded"], ["b", "c"])
        self.assertEqual(g.records["b"].v, "CONFLICTED")
        # Non-RETRACTED root keeps the old STALE downgrade semantics.
        g2 = MemoryGraph()
        g2.add(MemoryRecord("a", "root", "s", 0.0, v="VALID"))
        g2.add(MemoryRecord("b", "derived", "s", 1.0, p=("a",), v="VALID"))
        g2.invalidate("a", new_state="STALE")
        self.assertEqual(g2.records["b"].v, "STALE")

    def test_and_support_set_needs_every_member(self):
        g = MemoryGraph()
        g.add(MemoryRecord("a", "x", "s", 0.0, v="VALID"))
        g.add(MemoryRecord("b", "y", "s", 0.0, v="VALID"))
        g.add(MemoryRecord("c", "both", "s", 1.0, p=("a", "b"), v="VALID",
                           support_sets=[{"a", "b"}]))
        out = g.invalidate("a")
        self.assertEqual(out["downgraded"], ["c"])
        self.assertEqual(g.records["c"].v, "CONFLICTED")

    def test_support_member_outside_parent_path_is_reached(self):
        g = MemoryGraph()
        g.add(MemoryRecord("a", "root", "s", 0.0, v="VALID"))
        g.add(MemoryRecord("b", "alt", "s", 0.0, v="VALID"))
        # b is a declared support but not a derivation parent.
        g.add(MemoryRecord("c", "joined", "s", 1.0, p=("a",), v="VALID",
                           support_sets=[{"a"}, {"b"}]))
        out = g.invalidate("a")
        self.assertEqual(out["survived"], ["c"])
        self.assertEqual(out["active_supports"]["c"], [["b"]])

    def test_unanchored_cycle_is_undecided_not_resolved(self):
        g = MemoryGraph()
        g.add(MemoryRecord("r", "root", "s", 0.0, v="VALID"))
        g.add(MemoryRecord("x", "x", "s", 1.0, p=("r",), v="VALID",
                           support_sets=[{"y"}]))
        g.add(MemoryRecord("y", "y", "s", 2.0, p=("x",), v="VALID",
                           support_sets=[{"x"}]))
        out = g.invalidate("r")
        self.assertEqual(out["undecided_cycle"], ["x", "y"])
        self.assertEqual(out["survived"], [])
        self.assertEqual(out["downgraded"], [])
        self.assertNotIn("x", out["active_supports"])
        # v is not silently moved to either fixed point.
        self.assertEqual(g.records["x"].v, "VALID")
        self.assertEqual(g.records["y"].v, "VALID")
        self.assertTrue(g.records["x"].meta["undecided_cycle"])
        self.assertTrue(g.records["y"].meta["undecided_cycle"])

    def test_self_support_is_undecided(self):
        g = MemoryGraph()
        g.add(MemoryRecord("r", "root", "s", 0.0, v="VALID"))
        g.add(MemoryRecord("x", "x", "s", 1.0, p=("r",), v="VALID",
                           support_sets=[{"x"}]))
        out = g.invalidate("r")
        self.assertEqual(out["undecided_cycle"], ["x"])

    def test_cycle_with_external_anchor_survives(self):
        g = MemoryGraph()
        g.add(MemoryRecord("r", "root", "s", 0.0, v="VALID"))
        g.add(MemoryRecord("anchor", "anchor", "s", 0.0, v="VALID"))
        g.add(MemoryRecord("x", "x", "s", 1.0, p=("r",), v="VALID",
                           support_sets=[{"y"}, {"anchor"}]))
        g.add(MemoryRecord("y", "y", "s", 2.0, p=("x",), v="VALID",
                           support_sets=[{"x"}]))
        out = g.invalidate("r")
        self.assertEqual(out["undecided_cycle"], [])
        self.assertEqual(out["survived"], ["x", "y"])
        # Once x is anchored, y is alive too, so both of x's sets are active.
        self.assertEqual(out["active_supports"]["x"], [["y"], ["anchor"]])
        self.assertNotIn("x", out["support_changed"])

    def test_support_sets_validated(self):
        with self.assertRaises(ValueError):
            MemoryRecord("x", "x", "s", 0.0, support_sets=["ab"])
        with self.assertRaises(ValueError):
            MemoryRecord("x", "x", "s", 0.0, support_sets=[{1}])


class TestZeroDenominatorMetrics(unittest.TestCase):
    def test_all_negative_predictions_precision_undefined(self):
        m = classification_metrics([True, False], [False, False])
        self.assertIsNone(m["precision"])  # never 0.0
        self.assertEqual(m["undefined"]["precision"],
                         {"reason": "ZERO_DENOMINATOR"})
        self.assertEqual(m["recall"], 0.0)  # defined: 0/1
        self.assertIsNone(m["f1"])  # undefined via precision
        self.assertEqual(m["undefined"]["f1"], {"reason": "ZERO_DENOMINATOR"})
        self.assertEqual(m["false_positive_rate"], 0.0)  # defined: 0/1

    def test_all_negative_truth_recall_undefined(self):
        m = classification_metrics([False, False], [False, True])
        self.assertIsNone(m["recall"])
        self.assertEqual(m["undefined"]["recall"],
                         {"reason": "ZERO_DENOMINATOR"})
        self.assertEqual(m["precision"], 0.0)  # defined: 0/1
        self.assertIsNone(m["f1"])
        self.assertEqual(m["false_positive_rate"], 0.5)

    def test_all_positive_truth_fpr_undefined(self):
        m = classification_metrics([True, True], [True, False])
        self.assertIsNone(m["false_positive_rate"])
        self.assertEqual(m["undefined"]["false_positive_rate"],
                         {"reason": "ZERO_DENOMINATOR"})
        self.assertEqual((m["precision"], m["recall"], m["f1"]),
                         (1.0, 0.5, 0.6667))

    def test_precision_recall_zero_defined_f1_stays_zero(self):
        m = classification_metrics([True, False], [False, True])
        self.assertEqual((m["precision"], m["recall"], m["f1"]),
                         (0.0, 0.0, 0.0))
        self.assertEqual(m["undefined"], {})
        self.assertIn("f1", m["notes"])

    def test_normal_case_values_unchanged(self):
        m = classification_metrics([True, True, False, False],
                                   [True, False, True, False])
        self.assertEqual((m["tp"], m["fp"], m["fn"], m["tn"]), (1, 1, 1, 1))
        self.assertEqual((m["precision"], m["recall"], m["f1"],
                          m["false_positive_rate"], m["base_rate"]),
                         (0.5, 0.5, 0.5, 0.5, 0.5))
        self.assertEqual(m["undefined"], {})

    def test_baselines_and_evaluate_cases_do_not_crash_on_none(self):
        baselines = dumb_baselines([True, False])
        self.assertIsNone(baselines["never_flag"]["precision"])
        self.assertIsNone(baselines["never_flag"]["f1"])
        self.assertEqual(baselines["always_flag"]["f1"], 0.6667)
        result = evaluate_cases(
            [{"expected": []}, {"expected": []}], lambda case: [])
        self.assertIsNone(result["recall"])
        self.assertIsNone(result["precision"])
        self.assertIn("baselines", result)

    def test_negative_cases_metrics_mirror(self):
        m = _metrics([(True, False), (False, False)])
        self.assertIsNone(m["precision"])
        self.assertEqual(m["undefined"]["precision"],
                         {"reason": "ZERO_DENOMINATOR"})
        self.assertEqual(m["recall"], 0.0)
        self.assertIsNone(m["f1"])
        self.assertEqual(m["false_alarm_rate"], 0.0)  # defined: 0/1

        m = _metrics([(False, True), (False, False)])
        self.assertIsNone(m["recall"])
        self.assertEqual(m["undefined"]["recall"],
                         {"reason": "ZERO_DENOMINATOR"})
        self.assertEqual(m["precision"], 0.0)
        self.assertIsNone(m["f1"])
        self.assertEqual(m["false_alarm_rate"], 0.5)

        m = _metrics([(True, True), (True, False)])
        self.assertIsNone(m["false_alarm_rate"])
        self.assertEqual(m["undefined"]["false_alarm_rate"],
                         {"reason": "ZERO_DENOMINATOR"})

        m = _metrics([(True, False), (False, True)])
        self.assertEqual((m["precision"], m["recall"], m["f1"]),
                         (0.0, 0.0, 0.0))
        self.assertIn("f1", m["notes"])

        m = _metrics([(True, True), (True, False),
                      (False, True), (False, False)])
        self.assertEqual((m["precision"], m["recall"], m["f1"],
                          m["false_alarm_rate"]), (0.5, 0.5, 0.5, 0.5))
        self.assertEqual(m["undefined"], {})

    def test_honest_metrics_report_baselines_carry_undefined(self):
        report = honest_metrics_report()
        never = report["overall"]["baselines"]["never_flag"]
        self.assertIsNone(never["precision"])
        self.assertEqual(never["undefined"]["precision"],
                         {"reason": "ZERO_DENOMINATOR"})
        self.assertIsNone(never["f1"])


if __name__ == "__main__":
    unittest.main()
