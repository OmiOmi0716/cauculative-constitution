"""Tests for UNSAT / ABSTAIN as first-class constraint outcomes.

Synthetic finite-domain checks only: they verify the solver returns
the status it claims (assignments re-checked against the constraints,
conflict sets re-solved member by member).  This is a small
backtracking solver, not a general SAT solver, and nothing here is
evidence about real governance constraint sets.
"""

from __future__ import annotations

import unittest

from ethiccaculate.unsat_state import ABSTAIN, SAT, UNSAT, Constraint, solve


class SatTests(unittest.TestCase):
    def test_sat_assignment_actually_satisfies(self) -> None:
        constraints = [
            Constraint("A", "hard", allowed={"x": {1, 2}}),
            Constraint(
                "B", "hard",
                predicate=lambda a: a["x"] < a["y"], variables=("x", "y"),
            ),
            Constraint("S", "soft", allowed={"y": {3}}),
        ]
        result = solve(constraints, {"x": [1, 2, 3], "y": [1, 2, 3]})
        self.assertEqual(result.status, SAT)
        self.assertIsNotNone(result.assignment)
        assert result.assignment is not None
        for constraint in constraints:
            self.assertTrue(constraint.is_satisfied_by(result.assignment))
        self.assertEqual(result.dropped_soft, ())
        self.assertEqual(result.conflict_set, ())

    def test_no_constraints_is_sat_with_first_values(self) -> None:
        result = solve([], {"x": [5, 6], "y": ["a"]})
        self.assertEqual(result.status, SAT)
        self.assertEqual(result.assignment, {"x": 5, "y": "a"})

    def test_predicate_without_declared_variables(self) -> None:
        constraints = [
            Constraint("P", "hard", predicate=lambda a: a["x"] + a["y"] == 3)
        ]
        result = solve(constraints, {"x": [1, 2], "y": [1, 2]})
        self.assertEqual(result.status, SAT)
        assert result.assignment is not None
        self.assertEqual(result.assignment["x"] + result.assignment["y"], 3)


class SoftTrimmingTests(unittest.TestCase):
    def test_conflicting_soft_dropped_and_recorded(self) -> None:
        constraints = [
            Constraint("H", "hard", allowed={"x": {1}}),
            Constraint("S", "soft", allowed={"x": {2}}),
        ]
        result = solve(constraints, {"x": [1, 2]})
        self.assertEqual(result.status, SAT)
        self.assertEqual(result.assignment, {"x": 1})  # hard wins
        self.assertEqual(result.dropped_soft, ("S",))
        self.assertIn("not claimed satisfied", result.reason)

    def test_earlier_soft_protected_before_later(self) -> None:
        soft = [
            Constraint("S1", "soft", allowed={"x": {1}}),
            Constraint("S2", "soft", allowed={"x": {2}}),
        ]
        forward = solve(soft, {"x": [1, 2]})
        self.assertEqual((forward.assignment, forward.dropped_soft),
                         ({"x": 1}, ("S2",)))
        backward = solve(list(reversed(soft)), {"x": [1, 2]})
        self.assertEqual((backward.assignment, backward.dropped_soft),
                         ({"x": 2}, ("S1",)))


class UnsatTests(unittest.TestCase):
    def test_docstring_example_conflict_set_excludes_innocent(self) -> None:
        constraints = [
            Constraint("A", "hard", allowed={"x": {1}}),
            Constraint("B", "hard", allowed={"x": {2}}),
            Constraint("C", "hard", allowed={"y": {"a"}}),
        ]
        domains = {"x": [1, 2], "y": ["a", "b"]}
        result = solve(constraints, domains)
        self.assertEqual(result.status, UNSAT)
        self.assertIsNone(result.assignment)  # never a fake assignment
        self.assertEqual(set(result.conflict_set), {"A", "B"})
        # Minimality, re-verified: removing any member makes it SAT.
        for member in result.conflict_set:
            rest = [c for c in constraints if c.id in result.conflict_set
                    and c.id != member]
            self.assertEqual(solve(rest, domains).status, SAT)

    def test_hard_conflict_never_trimmed_for_soft(self) -> None:
        constraints = [
            Constraint("A", "hard", allowed={"x": {1}}),
            Constraint("B", "hard", allowed={"x": {2}}),
            Constraint("S", "soft", allowed={"x": {1, 2}}),
        ]
        result = solve(constraints, {"x": [1, 2]})
        self.assertEqual(result.status, UNSAT)
        self.assertIsNone(result.assignment)
        self.assertEqual(set(result.conflict_set), {"A", "B"})
        # Soft is neither blamed nor reported dropped: hard conflict
        # is the outcome, full stop.
        self.assertEqual(result.dropped_soft, ())

    def test_predicate_conflict(self) -> None:
        constraints = [
            Constraint("P", "hard",
                       predicate=lambda a: a["x"] > 1, variables=("x",)),
            Constraint("Q", "hard",
                       predicate=lambda a: a["x"] < 1, variables=("x",)),
        ]
        result = solve(constraints, {"x": [0, 1, 2]})
        self.assertEqual(result.status, UNSAT)
        self.assertEqual(set(result.conflict_set), {"P", "Q"})
        self.assertIsNone(result.assignment)


class AbstainTests(unittest.TestCase):
    def test_missing_domain_abstains(self) -> None:
        constraints = [Constraint("A", "hard", allowed={"z": {1}})]
        result = solve(constraints, {"x": [1, 2]})
        self.assertEqual(result.status, ABSTAIN)
        self.assertIsNone(result.assignment)
        self.assertIn("no domain", result.reason)

    def test_empty_domain_abstains(self) -> None:
        result = solve([], {"x": []})
        self.assertEqual(result.status, ABSTAIN)
        self.assertIn("empty", result.reason)

    def test_predicate_exception_abstains(self) -> None:
        def boom(_assignment: object) -> bool:
            raise RuntimeError("cannot evaluate")

        constraints = [Constraint("P", "hard", predicate=boom, variables=("x",))]
        result = solve(constraints, {"x": [1]})
        self.assertEqual(result.status, ABSTAIN)
        self.assertIsNone(result.assignment)
        self.assertIn("RuntimeError", result.reason)

    def test_node_budget_exhaustion_abstains(self) -> None:
        constraints = [
            Constraint("P", "hard",
                       predicate=lambda a: False, variables=("x", "y"))
        ]
        result = solve(
            constraints,
            {"x": list(range(10)), "y": list(range(10))},
            max_nodes=5,
        )
        self.assertEqual(result.status, ABSTAIN)
        self.assertIn("budget", result.reason)


class ValidationTests(unittest.TestCase):
    def test_constraint_shape_validation(self) -> None:
        with self.assertRaises(ValueError):
            Constraint("A", "medium", allowed={"x": {1}})
        with self.assertRaises(ValueError):
            Constraint("A", "hard")  # neither form
        with self.assertRaises(ValueError):
            Constraint("A", "hard", allowed={"x": {1}},
                       predicate=lambda a: True)  # both forms
        with self.assertRaises(ValueError):
            Constraint("", "hard", allowed={"x": {1}})

    def test_duplicate_ids_and_string_domain_rejected(self) -> None:
        dup = [
            Constraint("A", "hard", allowed={"x": {1}}),
            Constraint("A", "soft", allowed={"x": {2}}),
        ]
        with self.assertRaises(ValueError):
            solve(dup, {"x": [1, 2]})
        with self.assertRaises(ValueError):
            solve([], {"x": "abc"})  # type: ignore[dict-item]


if __name__ == "__main__":
    unittest.main()
