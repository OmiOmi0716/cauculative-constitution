"""Tests for the shared-budget ledger (x_H + x_A <= B).

Synthetic arithmetic checks only: they verify the ledger enforces its
own cap and records trims; they are not evidence about any real
resource, demand orthogonality, or governance outcome.
"""

from __future__ import annotations

import math
import unittest

from ethiccaculate.shared_budget import SharedBudget


class WorkedExampleTests(unittest.TestCase):
    def test_docstring_example(self) -> None:
        budget = SharedBudget("compute-hours", 100)
        first = budget.allocate("human", 62, priority=1)
        second = budget.allocate("ai", 38, priority=1)
        self.assertEqual((first.approved, second.approved), (62.0, 38.0))
        usage = budget.usage()
        self.assertEqual((usage.human, usage.ai, usage.remaining), (62.0, 38.0, 0.0))

        # Budget exactly full: one more unit at equal priority must trim.
        extra = budget.allocate("ai", 1, priority=1)
        self.assertEqual(extra.status, "denied")
        self.assertEqual((extra.approved, extra.trimmed), (0.0, 1.0))
        self.assertEqual(len(extra.ledger_entries), 1)
        entry = extra.ledger_entries[0]
        self.assertEqual(
            (entry.side, entry.requested, entry.approved, entry.trimmed),
            ("ai", 1.0, 0.0, 1.0),
        )
        self.assertIn("budget exhausted", entry.reason)

        # Higher priority preempts: human +10 at priority 5 cuts the
        # later priority-1 approval (ai 38 -> 28), recorded in ledger.
        urgent = budget.allocate("human", 10, priority=5)
        self.assertEqual(urgent.status, "approved")
        self.assertEqual(urgent.approved, 10.0)
        preemptions = [e for e in urgent.ledger_entries if "preempted" in e.reason]
        self.assertEqual(len(preemptions), 1)
        self.assertEqual(
            (preemptions[0].side, preemptions[0].requested,
             preemptions[0].approved, preemptions[0].trimmed),
            ("ai", 38.0, 28.0, 10.0),
        )
        usage = budget.usage()
        self.assertEqual((usage.human, usage.ai), (72.0, 28.0))
        self.assertEqual(usage.human + usage.ai + usage.remaining, usage.total)


class TrimmingRuleTests(unittest.TestCase):
    def test_partial_trim_to_fit(self) -> None:
        budget = SharedBudget("attention", 10)
        budget.allocate("human", 7, priority=1)
        result = budget.allocate("ai", 5, priority=1)
        self.assertEqual(result.status, "trimmed")
        self.assertEqual((result.approved, result.trimmed), (3.0, 2.0))
        self.assertEqual(budget.usage().used, 10.0)

    def test_lower_priority_never_preempts_higher(self) -> None:
        budget = SharedBudget("energy", 10)
        budget.allocate("ai", 10, priority=9)
        result = budget.allocate("human", 4, priority=1)
        self.assertEqual(result.approved, 0.0)
        self.assertEqual(budget.usage().ai, 10.0)
        # Only the new request was trimmed; no preemption entries.
        self.assertTrue(all("preempted" not in e.reason for e in budget.ledger))

    def test_equal_priority_earlier_arrival_protected(self) -> None:
        budget = SharedBudget("energy", 10)
        budget.allocate("human", 8, priority=3)
        result = budget.allocate("ai", 8, priority=3)
        self.assertEqual(result.approved, 2.0)
        self.assertEqual(budget.usage().human, 8.0)

    def test_cap_invariant_over_mixed_sequence(self) -> None:
        budget = SharedBudget("compute", 50)
        requests = [
            ("human", 20, 1), ("ai", 20, 2), ("human", 20, 3),
            ("ai", 5, 0), ("human", 1, 10), ("ai", 30, 2),
        ]
        for side, amount, priority in requests:
            budget.allocate(side, amount, priority=priority)
            usage = budget.usage()
            self.assertLessEqual(usage.human + usage.ai, usage.total)
            self.assertAlmostEqual(
                usage.human + usage.ai + usage.remaining, usage.total
            )
        # Every trim that ever happened is in the ledger with a reason.
        self.assertTrue(budget.ledger)
        self.assertTrue(all(e.reason and e.trimmed > 0 for e in budget.ledger))


class BoundaryAndValidationTests(unittest.TestCase):
    def test_zero_amount_and_zero_budget(self) -> None:
        budget = SharedBudget("compute", 0)
        result = budget.allocate("human", 0, priority=1)
        self.assertEqual((result.status, result.approved), ("approved", 0.0))
        denied = budget.allocate("ai", 1, priority=99)
        self.assertEqual(denied.status, "denied")
        self.assertEqual(budget.usage().remaining, 0.0)

    def test_rejects_negative_non_finite_and_bool(self) -> None:
        budget = SharedBudget("compute", 10)
        for bad in (-1, math.nan, math.inf, -math.inf, True, "5"):
            with self.assertRaises(ValueError):
                budget.allocate("human", bad, priority=1)  # type: ignore[arg-type]
        # Priority may be any finite number (negative = least protected);
        # only non-finite / non-numeric priorities are rejected.
        for bad in (math.nan, math.inf, -math.inf, True, "5"):
            with self.assertRaises(ValueError):
                budget.allocate("human", 1, priority=bad)  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            SharedBudget("compute", -10)
        with self.assertRaises(ValueError):
            SharedBudget("compute", math.inf)
        with self.assertRaises(ValueError):
            SharedBudget("", 10)

    def test_rejects_unknown_side(self) -> None:
        budget = SharedBudget("compute", 10)
        with self.assertRaises(ValueError):
            budget.allocate("system", 1, priority=1)


if __name__ == "__main__":
    unittest.main()
