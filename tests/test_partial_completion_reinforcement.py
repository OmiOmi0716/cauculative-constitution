"""Tests for the v0.5 partial-completion reinforcement round.

Covers: B-C-G information retention, six-axis definition dictionary,
clause formalisation gate, multi-timescale records, common/specific/
conflict decomposition, agent_governance experiment design tool.
"""
from __future__ import annotations

import unittest
from pathlib import Path

from agent_governance.experiment_design import (
    ExperimentDesign,
    check_state_consistency,
    effective_seats,
    evaluate_level,
    validate_design,
)
from coordinate_balance.common_structure import (
    conflict_transition_graph,
    decompose_clauses,
)
from ethiccaculate.axis_definitions import (
    aggregate_uncertainty,
    aggregate_with_redlines,
    axis_definition,
    validate_axis_definitions,
)
from ethiccaculate.clause_formalization import (
    ClauseState,
    FormalizationError,
    FormalizationRecord,
    ReviewRecord,
    consistency_flags,
    require_ratifiable,
    transition,
)
from ethiccaculate.information_retention import (
    aggregate_report,
    audit_compression_registry,
    bcg_retention_check,
    derive_bcg_scalar,
    reconstruction_error_report,
    validate_aggregate_report,
)
from ethiccaculate.multi_timescale import (
    DecisionRecord,
    TemporalRecord,
    affected_decisions,
    mark_stale,
    retrospective_query,
)

ROOT = Path(__file__).resolve().parents[1]


class TestBcgRetention(unittest.TestCase):
    def test_proposal_collision_example(self):
        # (0.2,0.4,0.6) and (0.3,0.3,0.6) both scalarise to 0.2.
        check = bcg_retention_check([(0.2, 0.4, 0.6), (0.3, 0.3, 0.6)])
        self.assertEqual(check["n_distinct_scalars"], 1)
        self.assertEqual(len(check["collision_groups"]), 1)
        self.assertEqual(len(check["collision_groups"][0]["members"]), 2)
        # Originals retained and distinguishable.
        self.assertEqual(check["originals_retained"],
                         [[0.2, 0.4, 0.6], [0.3, 0.3, 0.6]])

    def test_derived_scalar_carries_original_and_loss(self):
        derived = derive_bcg_scalar(0.2, 0.4, 0.6)
        self.assertAlmostEqual(derived.value, 0.2)
        self.assertEqual(derived.original_vector, (0.2, 0.4, 0.6))
        self.assertTrue(derived.derived)
        self.assertIn("many-to-one", derived.loss)

    def test_bare_total_is_a_defect(self):
        self.assertTrue(validate_aggregate_report({"aggregate": 0.9}))
        report = aggregate_report(
            0.9, original_vector=[0.8, 1.0],
            per_item_metrics={"exact_match": 0.8, "over_trigger": 0.1},
            denominators={"cases": 10}, 口徑="dev set, unweighted",
            formula="mean of components",
        )
        self.assertEqual(validate_aggregate_report(report), [])

    def test_reconstruction_report_five_fields(self):
        report = reconstruction_error_report([[1, 0, 0]], (0.5, 0.5, 0.0))
        for field_name in ("absolute_error", "relative_error",
                           "max_component_error", "tolerance",
                           "condition_estimate"):
            self.assertIn(field_name, report)
        self.assertTrue(report["irreversible"])
        self.assertNotIn("lossless)", report["verdict"].replace(
            "(not lossless)", ""))

    def test_registry_complete_and_scan_runs(self):
        audit = audit_compression_registry(ROOT)
        self.assertEqual(audit["registry_problems"], [])
        self.assertEqual(audit["scan_status"], "RUN")
        self.assertIn("ethiccaculate/bidirectional.py:bcg_scalar",
                      audit["registered"])
        # Unregistered candidates are reported honestly, not hidden.
        self.assertIsInstance(audit["unregistered_candidates"], list)


class TestAxisDefinitions(unittest.TestCase):
    def test_twelve_axes_complete_thresholds_labelled(self):
        self.assertEqual(validate_axis_definitions(), [])
        for system, key in (("control", "tau"), ("normative", "honesty")):
            definition = axis_definition(key, system)
            self.assertEqual(definition.threshold_source, "design")
        with self.assertRaises(KeyError):
            axis_definition("honesty", "control")  # systems never substitute

    def test_redline_not_compensable_by_mean(self):
        result = aggregate_with_redlines(
            [1.0, 1.0, 0.0], redline_violated=[False, False, True])
        self.assertGreater(result["weighted_mean"], 0.6)
        self.assertFalse(result["acceptable"])
        self.assertEqual(result["diagnostic_vector"], [1.0, 1.0, 0.0])

    def test_uncertainty_max_not_mean(self):
        result = aggregate_uncertainty({"a": 0.1, "b": 0.9, "c": 0.1})
        self.assertEqual(result["overall"], 0.9)
        self.assertEqual(result["worst_component"], "b")


def _record(**kw):
    base = dict(
        clause_id="C-1",
        natural_language_text="The system must not disclose private data.",
        formal_statement="MUST_NOT disclose(system, private_data)",
        formal_language="deontic_logic",
        obligation_strength="MUST_NOT",
    )
    base.update(kw)
    return FormalizationRecord(**base)


def _review(**kw):
    base = dict(reviewer_alias="rev-01", reviewed_at=100.0,
                consistency_checked=True, exceptions_complete=True,
                evidence_executable=True)
    base.update(kw)
    return ReviewRecord(**base)


class TestClauseFormalization(unittest.TestCase):
    def test_happy_path_to_ratifiable(self):
        record = _record()
        transition(record, ClauseState.FORMALIZED, actor_alias="a", at=1.0)
        transition(record, ClauseState.HUMAN_REVIEWED, actor_alias="a",
                   at=2.0, review=_review())
        transition(record, ClauseState.RATIFIABLE, actor_alias="a", at=3.0)
        require_ratifiable(record)  # must not raise
        self.assertEqual(len(record.history), 3)

    def test_skipping_review_rejected(self):
        record = _record()
        with self.assertRaises(FormalizationError):
            transition(record, ClauseState.RATIFIABLE, actor_alias="a", at=1.0)
        transition(record, ClauseState.FORMALIZED, actor_alias="a", at=1.0)
        with self.assertRaises(FormalizationError):
            require_ratifiable(record)

    def test_incomplete_review_rejected(self):
        record = _record()
        transition(record, ClauseState.FORMALIZED, actor_alias="a", at=1.0)
        with self.assertRaises(FormalizationError):
            transition(record, ClauseState.HUMAN_REVIEWED, actor_alias="a",
                       at=2.0, review=_review(exceptions_complete=False))

    def test_dropped_negation_flagged(self):
        record = _record(formal_statement="disclose(system, private_data)")
        flags = consistency_flags(record)
        self.assertTrue(any("negation" in f for f in flags))
        with self.assertRaises(FormalizationError):
            transition(record, ClauseState.FORMALIZED, actor_alias="a", at=1.0)

    def test_dropped_number_flagged(self):
        record = _record(
            natural_language_text="Retain logs for 90 days; must not delete early.",
            formal_statement="MUST_NOT delete(logs, early)",
        )
        self.assertTrue(any("90" in f for f in consistency_flags(record)))


class TestMultiTimescale(unittest.TestCase):
    def _records(self):
        return {
            "claim-1": TemporalRecord("claim-1", "claim", event_time=10.0,
                                      valid_from=10.0),
            "clause-1": TemporalRecord("clause-1", "clause", event_time=5.0,
                                       valid_from=5.0, version="v1"),
        }

    def test_retrospective_clean_decision(self):
        records = self._records()
        decision = DecisionRecord("D-1", 20.0, "clause-1", "v1", ("claim-1",))
        result = retrospective_query(decision, records, query_time=30.0)
        self.assertEqual(result["evidence_at_decision"], ["claim-1"])
        self.assertTrue(result["clause_in_force_at_decision"])
        self.assertFalse(result["needs_re_review"])

    def test_retrospective_after_retraction_and_supersede(self):
        records = self._records()
        decision = DecisionRecord("D-1", 20.0, "clause-1", "v1", ("claim-1",))
        records["claim-1"].validity = "RETRACTED"
        records["claim-1"].history.append(
            {"action": "retract", "at": 25.0, "reason": "source withdrawn"})
        records["clause-1"].version = "v2"
        result = retrospective_query(decision, records, query_time=30.0)
        self.assertTrue(result["needs_re_review"])
        self.assertTrue(result["changes_since_decision"])

    def test_mark_stale_and_affected(self):
        records = self._records()
        records["claim-1"].amend_validity(valid_until=15.0, at=12.0,
                                          reason="superseded fact")
        newly = mark_stale(records.values(), now=20.0)
        self.assertEqual(newly, ["claim-1"])
        decision = DecisionRecord("D-1", 20.0, "clause-1", "v1", ("claim-1",))
        self.assertEqual(affected_decisions("claim-1", [decision]), ["D-1"])

    def test_time_ordering_enforced(self):
        with self.assertRaises(ValueError):
            TemporalRecord("x", "claim", event_time=10.0, valid_from=5.0)


COORDS = ["kant", "mill", "confucius"]


def _clause(cid, acceptance, redlines=None, condition=None):
    clause = {"id": cid, "acceptance": acceptance, "redlines": redlines or {}}
    if condition:
        clause["resolving_condition"] = condition
    return clause


class TestCommonStructure(unittest.TestCase):
    def test_three_layers_and_conflict_kinds(self):
        clauses = [
            _clause("common-1", {"kant": 0.9, "mill": 0.85, "confucius": 0.8}),
            _clause("specific-1", {"kant": 0.9, "mill": 0.4, "confucius": 0.85}),
            # Conflict, fundamental: redline violated, no condition.
            _clause("conflict-fund", {"kant": 0.9, "mill": 0.9, "confucius": 0.9},
                    redlines={"kant": "violated"}),
            # Conflict, resolvable: condition re-scored and passes.
            _clause("conflict-res", {"kant": 0.9, "mill": 0.9, "confucius": 0.5},
                    redlines={"confucius": "violated"},
                    condition={
                        "description": "add family-notification exception",
                        "acceptance_after": {"kant": 0.85, "mill": 0.85,
                                             "confucius": 0.8},
                        "redlines_after": {"confucius": "passed"},
                    }),
            # Conflict, condition claimed but re-score still fails:
            # must NOT be reported resolvable.
            _clause("conflict-fake", {"kant": 0.9, "mill": 0.9, "confucius": 0.5},
                    redlines={"confucius": "violated"},
                    condition={
                        "description": "hand-waved fix",
                        "acceptance_after": {"kant": 0.85, "mill": 0.85,
                                             "confucius": 0.5},
                        "redlines_after": {"confucius": "violated"},
                    }),
        ]
        result = decompose_clauses(clauses, coordinates=COORDS, tau=0.7)
        self.assertEqual(result["counts"],
                         {"common": 1, "specific": 1, "conflict": 3})
        by_id = {row["id"]: row for row in result["conflict"]}
        self.assertEqual(by_id["conflict-fund"]["kind"], "fundamental")
        self.assertEqual(by_id["conflict-res"]["kind"], "resolvable")
        self.assertEqual(by_id["conflict-fake"]["kind"], "fundamental")
        graph = conflict_transition_graph(result)
        self.assertEqual(len(graph["edges"]), 1)
        self.assertEqual(graph["edges"][0]["from"], "conflict-res")

    def test_unknown_redline_blocks_common(self):
        clauses = [_clause("u", {"kant": 0.9, "mill": 0.9, "confucius": 0.9},
                           redlines={"mill": "unknown"})]
        result = decompose_clauses(clauses, coordinates=COORDS)
        self.assertEqual(result["counts"]["common"], 0)
        self.assertEqual(result["specific"][0]["blocked_from_common_by"],
                         ["mill"])


def _agents(n, prefix="id"):
    return [{"agent_id": f"a{i}", "identity_hash": f"{prefix}-{i}"}
            for i in range(n)]


class TestExperimentDesign(unittest.TestCase):
    def test_renumbering_flood_collapses(self):
        agents = [{"agent_id": f"alias-{i}", "identity_hash": "same-actor"}
                  for i in range(10)]
        seats = effective_seats(agents)
        self.assertEqual(seats["effective_seats"], 1)
        self.assertEqual(seats["duplicates_collapsed"], 9)

    def test_state_contradiction_rejected(self):
        problems = check_state_consistency(
            {"review_required": True, "may_continue": True, "status": "PASS"})
        self.assertEqual(len(problems), 2)

    def test_ladder_cannot_skip_and_not_run_honest(self):
        design = ExperimentDesign("exp", "multi", 0.8, agents=_agents(5),
                                  frozen=True)
        self.assertTrue(validate_design(design, prior_results={}))
        ok = ExperimentDesign("exp", "single", 0.8, agents=_agents(1),
                              frozen=True)
        report = evaluate_level(ok, observations=None)
        self.assertEqual(report["status"], "NOT_RUN")
        self.assertFalse(report["may_continue"])

    def test_evaluate_level_metric_and_denominators(self):
        design = ExperimentDesign("exp", "single", 0.8, agents=_agents(1),
                                  frozen=True)
        observations = (
            [{"should_detect": True, "detected": True, "traceable": True}] * 9
            + [{"should_detect": True, "detected": False, "traceable": True}]
            + [{"should_detect": False, "detected": False, "traceable": True}] * 10
        )
        report = evaluate_level(design, observations)
        self.assertEqual(report["status"], "PASS")
        self.assertAlmostEqual(report["metric_value"], 0.9)
        self.assertEqual(report["denominators"],
                         {"should_detect": 10, "should_not_detect": 10})
        self.assertEqual(check_state_consistency(report), [])


if __name__ == "__main__":
    unittest.main()
