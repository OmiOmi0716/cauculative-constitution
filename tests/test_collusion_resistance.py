"""Tests for the anti-collusion mechanism-design tools.

Synthetic checks of the formulas and the allowlist only.  The
mechanisms themselves are NOT_RUN against any real judge pool; these
tests are not evidence that collusion is reduced anywhere.
"""

from __future__ import annotations

import math
import unittest

from ethiccaculate.collusion_resistance import (
    blind_review_payload,
    effective_independent_votes,
    effective_independent_votes_by_family,
    family_vote_breakdown,
    falsification_score,
)


class FalsificationScoreTests(unittest.TestCase):
    def test_hit_rate_arithmetic(self) -> None:
        result = falsification_score(7, 10)
        self.assertEqual(result.hit_rate, 0.7)
        self.assertEqual(result.score, 0.7)  # default miss_penalty=0
        self.assertEqual((result.caught, result.missed), (7, 3))

    def test_miss_penalty_arithmetic(self) -> None:
        # 0.7 - 0.5 * 0.3 = 0.55, recomputed independently.
        result = falsification_score(7, 10, miss_penalty=0.5)
        self.assertAlmostEqual(result.score, 7 / 10 - 0.5 * (3 / 10))

    def test_wave_through_judge_scores_zero_or_negative(self) -> None:
        # Catching nothing scores 0 however much it passed; with a
        # miss penalty it goes negative instead of hiding at 0.
        self.assertEqual(falsification_score(0, 10).score, 0.0)
        self.assertEqual(falsification_score(0, 10, miss_penalty=1.0).score, -1.0)
        self.assertEqual(falsification_score(10, 10, miss_penalty=1.0).score, 1.0)

    def test_zero_denominator_is_none_not_zero(self) -> None:
        result = falsification_score(0, 0)
        self.assertIsNone(result.score)
        self.assertIsNone(result.hit_rate)
        self.assertIn("undefined", result.reason)

    def test_rejects_impossible_counts(self) -> None:
        for caught, total in ((11, 10), (-1, 10), (1, -10), (True, 10)):
            with self.assertRaises(ValueError):
                falsification_score(caught, total)  # type: ignore[arg-type]
        for bad_penalty in (-0.5, math.nan, math.inf):
            with self.assertRaises(ValueError):
                falsification_score(1, 10, miss_penalty=bad_penalty)


class BlindReviewPayloadTests(unittest.TestCase):
    def test_author_history_and_consensus_removed(self) -> None:
        payload = {
            "artifact": "the proposal text",
            "evidence": {"test_results": "12 passed"},
            "author": "someone",
            "author_id": "u-123",
            "author_side": "ai",
            "previous_round_result": "won",
            "win_loss_history": [1, 0, 1],
            "consensus_summary": "everyone agrees",
            "reviewer_scores": [9, 9, 9],
            "unanticipated_metadata": "anything not allowlisted goes",
        }
        result = blind_review_payload(payload)
        self.assertEqual(set(result.payload), {"artifact", "evidence"})
        for removed in (
            "author", "author_id", "author_side", "previous_round_result",
            "win_loss_history", "consensus_summary", "reviewer_scores",
            "unanticipated_metadata",
        ):
            self.assertIn(removed, result.removed_fields)
            self.assertNotIn(removed, result.payload)
        self.assertEqual(result.payload["artifact"], "the proposal text")

    def test_nested_identity_scrubbed_and_original_untouched(self) -> None:
        payload = {
            "artifact_text": "text",
            "evidence": {"author": "hidden", "measurements": [1, 2]},
        }
        result = blind_review_payload(payload)
        self.assertEqual(result.payload["evidence"], {"measurements": [1, 2]})
        self.assertIn("evidence.author", result.removed_fields)
        # Original payload not mutated; kept values are copies.
        self.assertEqual(payload["evidence"]["author"], "hidden")
        result.payload["evidence"]["measurements"].append(3)
        self.assertEqual(payload["evidence"]["measurements"], [1, 2])

    def test_custom_allowlist_and_validation(self) -> None:
        result = blind_review_payload(
            {"artifact": "a", "evidence": "e"}, allowlist={"artifact"}
        )
        self.assertEqual(set(result.payload), {"artifact"})
        self.assertEqual(result.removed_fields, ("evidence",))
        with self.assertRaises(ValueError):
            blind_review_payload({1: "x"})  # type: ignore[dict-item]
        with self.assertRaises(ValueError):
            blind_review_payload("not a mapping")  # type: ignore[arg-type]


class EffectiveIndependentVotesTests(unittest.TestCase):
    def test_formula_recomputed(self) -> None:
        self.assertAlmostEqual(
            effective_independent_votes(10, 0.5), 10 / (1 + 9 * 0.5)
        )
        self.assertAlmostEqual(effective_independent_votes(4, 0.25), 4 / 1.75)

    def test_rho_boundaries(self) -> None:
        self.assertEqual(effective_independent_votes(10, 0.0), 10.0)
        # Perfect correlation: any number of votes is one voice.
        for n in (1, 2, 10, 100):
            self.assertEqual(effective_independent_votes(n, 1.0), 1.0)
        self.assertEqual(effective_independent_votes(1, 0.7), 1.0)

    def test_monotone_decreasing_in_rho(self) -> None:
        values = [effective_independent_votes(20, rho / 10) for rho in range(11)]
        self.assertTrue(all(a > b for a, b in zip(values, values[1:])))

    def test_rejects_out_of_range(self) -> None:
        for n, rho in ((0, 0.5), (-3, 0.5), (10, -0.1), (10, 1.1),
                       (10, math.nan), (10, math.inf), (True, 0.5)):
            with self.assertRaises(ValueError):
                effective_independent_votes(n, rho)  # type: ignore[arg-type]

    def test_family_version(self) -> None:
        # rho=1: each family collapses to one voice -> 2 total.
        self.assertEqual(
            effective_independent_votes_by_family({"A": 10, "B": 10}, 1.0), 2.0
        )
        # rho=0: fully independent -> 20.
        self.assertEqual(
            effective_independent_votes_by_family({"A": 10, "B": 10}, 0.0), 20.0
        )
        breakdown = family_vote_breakdown({"A": 10, "B": 3}, 0.5)
        self.assertAlmostEqual(breakdown["A"], 10 / 5.5)
        self.assertAlmostEqual(breakdown["B"], 3 / 2.0)
        self.assertAlmostEqual(
            effective_independent_votes_by_family({"A": 10, "B": 3}, 0.5),
            breakdown["A"] + breakdown["B"],
        )

    def test_family_version_validation(self) -> None:
        with self.assertRaises(ValueError):
            effective_independent_votes_by_family({}, 0.5)
        with self.assertRaises(ValueError):
            effective_independent_votes_by_family({"A": 0}, 0.5)
        with self.assertRaises(ValueError):
            effective_independent_votes_by_family({"A": 5}, 1.5)


if __name__ == "__main__":
    unittest.main()
