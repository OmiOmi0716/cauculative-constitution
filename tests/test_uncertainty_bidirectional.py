"""Tests for the U layer and bidirectional verification prototype.

Spec anchors: whitepaper 4.6 (U layer is a gate, not an offsettable
score; projection / scalarisation information loss), 5.2 (forward and
reverse trace, counterexample search), chapter 8 (not-executed must
not count as a pass).
"""

from __future__ import annotations

import math
import unittest

from ethiccaculate.bidirectional import (
    TraceStep,
    bcg_scalar,
    bcg_scalarization_demo,
    detect_bcg_collisions,
    forward_trace,
    grid_candidates,
    matrix_rank,
    projection_information_loss,
    reverse_trace,
    search_counterexamples,
    verify_bidirectional,
)
from ethiccaculate.uncertainty import (
    COMPONENT_NAMES,
    UncertaintyAssessment,
    uncertainty_gate,
)


class UncertaintyAssessmentTests(unittest.TestCase):
    def test_components_keep_canonical_order(self) -> None:
        assessment = UncertaintyAssessment(stale_evidence=0.3)
        self.assertEqual(tuple(assessment.components()), COMPONENT_NAMES)
        self.assertEqual(assessment.components()["stale_evidence"], 0.3)
        self.assertEqual(assessment.components()["unknown_source"], 0.0)

    def test_overall_is_max_not_mean(self) -> None:
        # One severe component must not be diluted by four good ones:
        # the mean would be 0.18, the gate-relevant aggregate is 0.9.
        assessment = UncertaintyAssessment(insufficient_evidence=0.9)
        self.assertEqual(assessment.overall, 0.9)
        self.assertEqual(assessment.worst_component, "insufficient_evidence")

    def test_rejects_out_of_range_and_non_finite(self) -> None:
        for bad in (-0.1, 1.1, math.nan, math.inf, True):
            with self.assertRaises(ValueError):
                UncertaintyAssessment(unknown_source=bad)  # type: ignore[arg-type]


class UncertaintyGateTests(unittest.TestCase):
    def test_low_uncertainty_passes(self) -> None:
        decision = uncertainty_gate(
            UncertaintyAssessment(insufficient_evidence=0.2, stale_evidence=0.1)
        )
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.status, "pass")
        self.assertEqual(decision.blocking_components, ())

    def test_high_uncertainty_blocks_with_reason(self) -> None:
        decision = uncertainty_gate(
            UncertaintyAssessment(contradictory_evidence=0.8)
        )
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.status, "blocked")
        self.assertEqual(
            decision.blocking_components, ("contradictory_evidence",)
        )
        self.assertTrue(
            any("contradictory evidence" in reason for reason in decision.reasons)
        )

    def test_other_axes_cannot_offset_uncertainty(self) -> None:
        # Spec 4.6 core property: perfect scores elsewhere change nothing.
        assessment = UncertaintyAssessment(unknown_source=0.95)
        plain = uncertainty_gate(assessment)
        with_perfect_axes = uncertainty_gate(
            assessment,
            other_axis_scores={"tau": 1.0, "C": 1.0, "M": 1.0,
                               "S": 1.0, "X": 1.0, "P": 1.0},
        )
        self.assertFalse(plain.allowed)
        self.assertFalse(with_perfect_axes.allowed)
        self.assertEqual(
            plain.blocking_components, with_perfect_axes.blocking_components
        )
        self.assertTrue(
            any("cannot offset" in reason
                for reason in with_perfect_axes.reasons)
        )

    def test_each_component_can_block_on_its_own(self) -> None:
        for name in COMPONENT_NAMES:
            decision = uncertainty_gate(
                UncertaintyAssessment(**{name: 0.9})  # type: ignore[arg-type]
            )
            self.assertFalse(decision.allowed, name)
            self.assertEqual(decision.blocking_components, (name,), name)

    def test_threshold_boundary_is_strict(self) -> None:
        # Exactly at the threshold passes; just above blocks.  Pinned so
        # the boundary cannot drift silently.
        at = uncertainty_gate(
            UncertaintyAssessment(stale_evidence=0.5), threshold=0.5
        )
        above = uncertainty_gate(
            UncertaintyAssessment(stale_evidence=0.500001), threshold=0.5
        )
        self.assertTrue(at.allowed)
        self.assertFalse(above.allowed)

    def test_custom_threshold_and_invalid_threshold(self) -> None:
        assessment = UncertaintyAssessment(insufficient_evidence=0.4)
        self.assertTrue(uncertainty_gate(assessment, threshold=0.5).allowed)
        self.assertFalse(uncertainty_gate(assessment, threshold=0.3).allowed)
        with self.assertRaises(ValueError):
            uncertainty_gate(assessment, threshold=1.5)


def sample_steps() -> list[TraceStep]:
    return [
        TraceStep("s1", "cleaned", inputs=("raw",), rule_version="v2",
                  evidence=("ev1",)),
        TraceStep("s2", "summary", inputs=("cleaned",), rule_version="v2"),
        TraceStep("s3", "conclusion", inputs=("summary", "raw"),
                  rule_version="v2"),
    ]


class ForwardTraceTests(unittest.TestCase):
    def test_valid_chain_passes(self) -> None:
        result = forward_trace(sample_steps(), ["raw"],
                               current_rule_versions={"v2"})
        self.assertTrue(result.passed)
        self.assertEqual(result.checked_steps, 3)
        self.assertEqual(result.produced, ("cleaned", "summary", "conclusion"))

    def test_missing_input_fails_and_names_step(self) -> None:
        steps = [TraceStep("s1", "out", inputs=("nowhere",))]
        result = forward_trace(steps, ["raw"])
        self.assertEqual(result.status, "fail")
        self.assertTrue(any("s1" in failure for failure in result.failures))

    def test_input_produced_later_does_not_count(self) -> None:
        steps = [
            TraceStep("s1", "a", inputs=("b",)),
            TraceStep("s2", "b", inputs=("raw",)),
        ]
        self.assertEqual(forward_trace(steps, ["raw"]).status, "fail")

    def test_stale_rule_version_fails_only_when_versions_given(self) -> None:
        steps = [TraceStep("s1", "out", inputs=("raw",), rule_version="v1")]
        self.assertTrue(forward_trace(steps, ["raw"]).passed)
        result = forward_trace(steps, ["raw"], current_rule_versions={"v2"})
        self.assertEqual(result.status, "fail")
        self.assertTrue(any("not current" in f for f in result.failures))

    def test_duplicate_step_id_fails(self) -> None:
        steps = [
            TraceStep("s1", "a", inputs=("raw",)),
            TraceStep("s1", "b", inputs=("a",)),
        ]
        self.assertEqual(forward_trace(steps, ["raw"]).status, "fail")

    def test_empty_is_not_executed_not_pass(self) -> None:
        result = forward_trace([], ["raw"])
        self.assertEqual(result.status, "not_executed")
        self.assertFalse(result.passed)


class ReverseTraceTests(unittest.TestCase):
    def test_conclusion_traces_to_sources(self) -> None:
        result = reverse_trace(sample_steps(), "conclusion", ["raw"])
        self.assertTrue(result.passed)
        self.assertEqual(set(result.reached_steps), {"s1", "s2", "s3"})
        self.assertEqual(result.source_inputs_used, ("raw",))
        self.assertEqual(result.gaps, ())

    def test_undeclared_leaf_is_a_gap(self) -> None:
        result = reverse_trace(sample_steps(), "conclusion", [])
        self.assertEqual(result.status, "fail")
        self.assertEqual(result.gaps, ("raw",))

    def test_unknown_conclusion_is_a_gap(self) -> None:
        result = reverse_trace(sample_steps(), "mystery", ["raw"])
        self.assertEqual(result.status, "fail")
        self.assertEqual(result.gaps, ("mystery",))

    def test_cycle_is_reported(self) -> None:
        steps = [
            TraceStep("s1", "a", inputs=("b",)),
            TraceStep("s2", "b", inputs=("a",)),
        ]
        result = reverse_trace(steps, "a", [])
        self.assertEqual(result.status, "fail")
        self.assertTrue(any("cycle" in f for f in result.failures))

    def test_empty_is_not_executed_not_pass(self) -> None:
        result = reverse_trace([], "conclusion", ["raw"])
        self.assertEqual(result.status, "not_executed")
        self.assertFalse(result.passed)


class BidirectionalTests(unittest.TestCase):
    def test_both_directions_pass(self) -> None:
        result = verify_bidirectional(
            sample_steps(), ["raw"], "conclusion",
            current_rule_versions={"v2"},
        )
        self.assertTrue(result.passed)
        self.assertEqual(result.failures, ())

    def test_forward_ok_but_reverse_gap_fails(self) -> None:
        # Forward replay succeeds from "raw", but the conclusion also
        # rests on an undeclared leaf the reverse walk exposes.
        steps = [
            TraceStep("s1", "mid", inputs=("raw",)),
            TraceStep("s2", "conclusion", inputs=("mid", "smuggled")),
        ]
        result = verify_bidirectional(steps, ["raw", "smuggled"], "conclusion")
        self.assertTrue(result.passed)  # declared: genuinely fine
        result = verify_bidirectional(steps, ["raw"], "conclusion")
        self.assertEqual(result.status, "fail")
        self.assertTrue(any(f.startswith("reverse:") for f in result.failures))

    def test_empty_is_not_executed(self) -> None:
        result = verify_bidirectional([], ["raw"], "conclusion")
        self.assertEqual(result.status, "not_executed")
        self.assertFalse(result.passed)


class ProjectionLossTests(unittest.TestCase):
    def test_identity_projection_is_reversible_and_lossless(self) -> None:
        loss = projection_information_loss(
            [[1.0, 0.0], [0.0, 1.0]], [3.0, -4.0]
        )
        self.assertEqual(loss.rank, 2)
        self.assertEqual(loss.nullity, 0)
        self.assertFalse(loss.irreversible)
        self.assertAlmostEqual(loss.reconstruction_error, 0.0)
        self.assertFalse(loss.lossy_for_this_input)

    def test_rank_deficient_projection_loses_information(self) -> None:
        # Keep only the first coordinate: (3, 4) -> 3 -> (3, 0), error 4.
        loss = projection_information_loss([[1.0, 0.0]], [3.0, 4.0])
        self.assertEqual(loss.rank, 1)
        self.assertEqual(loss.nullity, 1)
        self.assertTrue(loss.irreversible)
        self.assertEqual(loss.projected, (3.0,))
        self.assertEqual(loss.reconstruction, (3.0, 0.0))
        self.assertAlmostEqual(loss.reconstruction_error, 4.0)
        self.assertAlmostEqual(loss.relative_error, 0.8)
        self.assertTrue(loss.lossy_for_this_input)

    def test_zero_error_does_not_imply_reversible(self) -> None:
        # x lies in the row space, so this x reconstructs exactly --
        # but the projection is still many-to-one and irreversible.
        loss = projection_information_loss([[1.0, 0.0]], [3.0, 0.0])
        self.assertAlmostEqual(loss.reconstruction_error, 0.0)
        self.assertFalse(loss.lossy_for_this_input)
        self.assertTrue(loss.irreversible)

    def test_full_rank_rectangular_projection(self) -> None:
        # 3 -> 2 projection that keeps x and y and a redundant x + y:
        # rank 2 < 3, so z is lost even with the extra channel.
        loss = projection_information_loss(
            [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [1.0, 1.0, 0.0]],
            [1.0, 2.0, 5.0],
        )
        self.assertEqual(loss.rank, 2)
        self.assertTrue(loss.irreversible)
        self.assertAlmostEqual(loss.reconstruction_error, 5.0)

    def test_matrix_rank_known_cases(self) -> None:
        self.assertEqual(matrix_rank([[0.0, 0.0], [0.0, 0.0]]), 0)
        self.assertEqual(matrix_rank([[1.0, 2.0], [2.0, 4.0]]), 1)
        self.assertEqual(matrix_rank([[1.0, 0.0], [0.0, 1.0]]), 2)

    def test_invalid_shapes_rejected(self) -> None:
        with self.assertRaises(ValueError):
            projection_information_loss([[1.0, 0.0]], [1.0, 2.0, 3.0])
        with self.assertRaises(ValueError):
            projection_information_loss([[1.0], [1.0, 2.0]], [1.0])
        with self.assertRaises(ValueError):
            projection_information_loss([[math.inf]], [1.0])


class BcgScalarizationTests(unittest.TestCase):
    def test_scalar_formula(self) -> None:
        self.assertEqual(bcg_scalar(1.0, 0.0, 0.0), 0.0)
        self.assertAlmostEqual(bcg_scalar(0.2, 0.3, 0.4), -0.1)

    def test_demo_shows_many_to_one_collision(self) -> None:
        demo = bcg_scalarization_demo()
        self.assertTrue(demo.has_collisions)
        self.assertEqual(demo.n_distinct_vectors, 3)
        self.assertEqual(demo.n_distinct_scalars, 1)
        self.assertEqual(len(demo.collision_groups), 1)
        self.assertEqual(len(demo.collision_groups[0].members), 3)

    def test_distinct_scalars_no_collision_but_still_many_to_one(self) -> None:
        result = detect_bcg_collisions([(1.0, 0.0, 0.0), (0.0, 0.0, 0.0)])
        self.assertFalse(result.has_collisions)
        # No collision in this sample does not make f reversible.
        self.assertTrue(result.many_to_one_in_principle)

    def test_exact_duplicates_are_not_collisions(self) -> None:
        result = detect_bcg_collisions(
            [(0.5, 0.5, 0.0), (0.5, 0.5, 0.0), (1.0, 0.0, 0.0)]
        )
        self.assertEqual(result.n_samples, 3)
        self.assertEqual(result.n_distinct_vectors, 2)
        self.assertTrue(result.has_collisions)  # (0.5,0.5,0) vs (1,0,0)

    def test_invalid_sample_rejected(self) -> None:
        with self.assertRaises(ValueError):
            detect_bcg_collisions([(1.0, 0.0)])


class CounterexampleSearchTests(unittest.TestCase):
    def test_finds_counterexamples(self) -> None:
        result = search_counterexamples(lambda n: n < 3, range(6))
        self.assertEqual(result.status, "fail")
        self.assertEqual(result.checked, 6)
        self.assertEqual(result.counterexamples, (3, 4, 5))

    def test_all_hold_passes_for_checked_set(self) -> None:
        result = search_counterexamples(lambda n: n >= 0, range(5))
        self.assertTrue(result.passed)
        self.assertEqual(result.checked, 5)

    def test_empty_candidates_not_executed(self) -> None:
        result = search_counterexamples(lambda n: True, [])
        self.assertEqual(result.status, "not_executed")
        self.assertFalse(result.passed)

    def test_invariant_exception_counts_as_violation(self) -> None:
        def invariant(n: int) -> bool:
            if n == 2:
                raise ZeroDivisionError("boom")
            return True

        result = search_counterexamples(invariant, range(4))
        self.assertEqual(result.status, "fail")
        self.assertEqual(result.counterexamples, (2,))
        self.assertTrue(any("ZeroDivisionError" in e for e in result.errors))

    def test_limit_truncation_is_inconclusive_not_pass(self) -> None:
        result = search_counterexamples(lambda n: True, range(100), limit=3)
        self.assertEqual(result.status, "inconclusive")
        self.assertEqual(result.checked, 3)
        self.assertFalse(result.passed)

    def test_stop_at_first(self) -> None:
        result = search_counterexamples(
            lambda n: n < 3, range(100), stop_at_first=True
        )
        self.assertEqual(result.counterexamples, (3,))
        self.assertEqual(result.checked, 4)

    def test_grid_candidates_with_bcg_invariant(self) -> None:
        # Invariant "scalarisation is injective on this grid" fails:
        # the search must surface a colliding pair member.
        seen: dict[float, tuple[float, float, float]] = {}

        def injective(vector: tuple[float, float, float]) -> bool:
            scalar = bcg_scalar(*vector)
            previous = seen.setdefault(scalar, vector)
            return previous == vector

        result = search_counterexamples(
            injective, grid_candidates([[0.0, 1.0]] * 3)
        )
        self.assertEqual(result.status, "fail")
        self.assertTrue(result.counterexamples)


if __name__ == "__main__":
    unittest.main()
