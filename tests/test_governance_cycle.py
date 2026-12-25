"""E2E-CG-001 governance cycle tests.

Spec anchors: whitepaper ch.4 (nine stages, single entry, registry.lock,
manifest SSOT, five-state/three-state split, NOT_RUN guard) and ch.5
(clause/event schema, dual annotation). Bilateral rule under test:
votes counted separately per side, both sides must pass, the AI side
is binding -- not advisory.
"""

from __future__ import annotations

import copy
import unittest

from ethiccaculate.governance_cycle import (
    ActorKind,
    ClauseValidity,
    GovernanceCycle,
    GovernanceError,
    RegistryLock,
    Stage,
    VoteChoice,
    run_demo_cycle,
    verify_event_chain,
)

H, A = ActorKind.HUMAN, ActorKind.AI


def make_cycle(**overrides) -> GovernanceCycle:
    params = dict(
        cycle_id="E2E-CG-001-test",
        human_roster=("H-01", "H-02", "H-03", "H-04"),
        ai_roster=("A-01", "A-02", "A-03", "A-04"),
        human_threshold=0.5, ai_threshold=0.5,
        human_quorum=0.5, ai_quorum=0.5,
        required_checks=("detection", "reverification"),
    )
    params.update(overrides)
    return GovernanceCycle(RegistryLock(**params))


def to_deliberation(cycle: GovernanceCycle) -> GovernanceCycle:
    cycle.submit_proposal(
        "A-01", A, title="Disclose NOT_RUN", motivation="m",
        affected_parties=["publishers"], expected_effect="checkable",
        known_risks=[], relation="new",
        natural_language_text="Reports must disclose NOT_RUN counts.")
    cycle.formalize(
        "H-01", H, clause_id="C-001",
        formal_statement="forall r: published(r) -> disclosed(r)",
        formal_language="fol", scope={"applies_to": "reports"},
        obligation_strength="must", exceptions=[],
        decision_procedure={"output": "PASS/FAIL/NOT_RUN"},
        evidence_requirements=["report hash"],
        annotations=[
            {"annotator_alias": "H-02", "annotator_kind": "human",
             "verdicts": ["PASS", "FAIL"]},
            {"annotator_alias": "A-02", "annotator_kind": "ai",
             "verdicts": ["PASS", "FAIL"]},
        ])
    return cycle


def to_vote(cycle: GovernanceCycle) -> GovernanceCycle:
    to_deliberation(cycle)
    cycle.deliberate("H-01", H, stance="support", claim="c",
                     evidence="e", reasoning="r")
    cycle.deliberate("A-01", A, stance="support", claim="c",
                     evidence="e", reasoning="r")
    cycle.close_deliberation("H-01", H)
    return cycle


def pass_vote(cycle: GovernanceCycle) -> GovernanceCycle:
    to_vote(cycle)
    for alias in ("H-01", "H-02", "H-03"):
        cycle.cast_vote(alias, H, VoteChoice.APPROVE)
    for alias in ("A-01", "A-02", "A-03"):
        cycle.cast_vote(alias, A, VoteChoice.APPROVE)
    assert cycle.close_vote("H-01", H)["outcome"] == "passed"
    return cycle


def to_detection(cycle: GovernanceCycle) -> GovernanceCycle:
    pass_vote(cycle)
    cycle.execute("A-01", A, clause_hash=cycle.clause["content_hash"],
                  operations=["enable gate"], state_before={"gate": "off"},
                  state_after={"gate": "on", "disclosed": False})
    return cycle


class TestFullCycle(unittest.TestCase):
    def test_demo_runs_all_nine_stages_to_closed(self):
        cycle = run_demo_cycle()
        summary = cycle.summary()
        self.assertEqual(summary["stage"], "closed")
        self.assertEqual(summary["clause_validity"], "VALID")
        self.assertTrue(summary["chain_ok"])
        self.assertEqual(summary["dissents_preserved"], 1)
        types = [e["event_type"] for e in cycle.events]
        for expected in ("REGISTRY_LOCKED", "PROPOSAL_SUBMITTED",
                         "FORMALIZATION_SEALED", "DELIBERATION_CLOSED",
                         "VOTE_CLOSED", "EXECUTION_APPLIED", "DETECTION_RUN",
                         "TRACEBACK_OPENED", "REMEDIATION_APPLIED",
                         "REVERIFICATION_RUN", "CYCLE_CLOSED"):
            self.assertIn(expected, types)
        # Stage order in the log is the spec order.
        order = [types.index(t) for t in (
            "PROPOSAL_SUBMITTED", "FORMALIZATION_SEALED",
            "DELIBERATION_CLOSED", "VOTE_CLOSED", "EXECUTION_APPLIED",
            "DETECTION_RUN", "TRACEBACK_OPENED", "REMEDIATION_APPLIED",
            "REVERIFICATION_RUN", "CYCLE_CLOSED")]
        self.assertEqual(order, sorted(order))

    def test_clean_detection_closes_without_repair(self):
        cycle = to_detection(make_cycle())
        record = cycle.detect(
            "H-01", H, severity="normal", findings="all disclosed",
            check_results={"detection": "PASS", "reverification": "PASS"})
        self.assertTrue(record["negative_result"])  # negative result kept
        self.assertEqual(cycle.stage, Stage.CLOSABLE)
        cycle.close("H-01", H)
        self.assertEqual(cycle.stage, Stage.CLOSED)

    def test_manifest_and_chain_verify_and_tamper_is_located(self):
        cycle = run_demo_cycle()
        ok, bad = cycle.verify_manifest()
        self.assertTrue(ok, bad)
        tampered = copy.deepcopy(cycle.events)
        tampered[5]["payload"]["clause_id"] = "C-999"
        ok, first_bad = verify_event_chain(tampered)
        self.assertFalse(ok)
        self.assertEqual(first_bad, tampered[5]["seq"])


class TestBilateralVote(unittest.TestCase):
    def test_ai_side_failure_blocks_unanimous_humans(self):
        """AI is a party, not advisory: human 4/4 cannot override AI."""
        cycle = to_vote(make_cycle())
        for alias in ("H-01", "H-02", "H-03", "H-04"):
            cycle.cast_vote(alias, H, VoteChoice.APPROVE)
        for alias in ("A-01", "A-02", "A-03"):
            cycle.cast_vote(alias, A, VoteChoice.REJECT)
        cycle.cast_vote("A-04", A, VoteChoice.APPROVE)
        result = cycle.close_vote("H-01", H)
        self.assertEqual(result["outcome"], "not_passed")
        self.assertTrue(result["human"]["passed"])
        self.assertFalse(result["ai"]["passed"])
        self.assertFalse(result["ai_advisory"])
        self.assertTrue(result["ai"]["binding"])
        self.assertEqual(cycle.stage, Stage.NOT_PASSED)

    def test_human_side_failure_blocks_unanimous_ai(self):
        cycle = to_vote(make_cycle())
        for alias in ("A-01", "A-02", "A-03", "A-04"):
            cycle.cast_vote(alias, A, VoteChoice.APPROVE)
        for alias in ("H-01", "H-02", "H-03"):
            cycle.cast_vote(alias, H, VoteChoice.REJECT)
        cycle.cast_vote("H-04", H, VoteChoice.APPROVE)
        result = cycle.close_vote("A-01", A)
        self.assertEqual(result["outcome"], "not_passed")
        self.assertFalse(result["human"]["passed"])
        self.assertTrue(result["ai"]["passed"])

    def test_counts_are_separate_not_pooled(self):
        """Pooled majority must not pass when one side is below threshold."""
        cycle = to_vote(make_cycle(human_threshold=0.75, ai_threshold=0.75))
        for alias in ("H-01", "H-02", "H-03", "H-04"):
            cycle.cast_vote(alias, H, VoteChoice.APPROVE)   # human 100%
        cycle.cast_vote("A-01", A, VoteChoice.APPROVE)
        cycle.cast_vote("A-02", A, VoteChoice.APPROVE)
        cycle.cast_vote("A-03", A, VoteChoice.REJECT)
        cycle.cast_vote("A-04", A, VoteChoice.REJECT)        # AI 50% < 75%
        result = cycle.close_vote("H-01", H)
        self.assertEqual(result["outcome"], "not_passed")    # pooled 75% n/a
        recount = cycle.recount_votes()
        self.assertEqual(recount["human"]["approve"], 4)
        self.assertEqual(recount["ai"]["approve"], 2)
        self.assertEqual(recount["ai"]["reject"], 2)

    def test_quorum_failure_is_invalid_not_failed_and_revote_works(self):
        cycle = to_vote(make_cycle())
        cycle.cast_vote("H-01", H, VoteChoice.APPROVE)
        cycle.cast_vote("H-02", H, VoteChoice.APPROVE)
        cycle.cast_vote("A-01", A, VoteChoice.APPROVE)  # AI quorum missed
        result = cycle.close_vote("H-01", H)
        self.assertEqual(result["outcome"], "invalid")
        self.assertEqual(cycle.stage, Stage.VOTE)       # revote, not terminal
        self.assertEqual(cycle.ballots, {})
        for alias in ("H-01", "H-02", "H-03"):
            cycle.cast_vote(alias, H, VoteChoice.APPROVE)
        for alias in ("A-01", "A-02", "A-03"):
            cycle.cast_vote(alias, A, VoteChoice.APPROVE)
        self.assertEqual(cycle.close_vote("H-01", H)["outcome"], "passed")
        self.assertEqual(len(cycle.vote_history), 2)    # invalid kept in history

    def test_side_mismatch_and_duplicate_and_unknown_rejected(self):
        cycle = to_vote(make_cycle())
        with self.assertRaises(GovernanceError) as ctx:
            cycle.cast_vote("H-01", A, VoteChoice.APPROVE)  # human as AI
        self.assertEqual(ctx.exception.code, "SIDE_MISMATCH")
        with self.assertRaises(GovernanceError) as ctx:
            cycle.cast_vote("X-99", H, VoteChoice.APPROVE)
        self.assertEqual(ctx.exception.code, "UNKNOWN_ALIAS")
        cycle.cast_vote("H-01", H, VoteChoice.APPROVE)
        with self.assertRaises(GovernanceError) as ctx:
            cycle.cast_vote("H-01", H, VoteChoice.REJECT)
        self.assertEqual(ctx.exception.code, "DUPLICATE_VOTE")
        rejections = [e for e in cycle.events
                      if e["event_type"] == "REJECTION"]
        self.assertEqual(len(rejections), 3)  # rejections are events too


class TestDissentPreservation(unittest.TestCase):
    def test_dissent_verbatim_no_penalty_survives_pass_and_close(self):
        cycle = to_deliberation(make_cycle())
        text = "  Threshold disclosure leaks design — 原文保留。  "
        cycle.deliberate("H-01", H, stance="support", claim="c",
                         evidence="e", reasoning="r")
        cycle.deliberate("A-03", A, stance="dissent", claim=text,
                         evidence="e", reasoning="r")
        cycle.add_dissent("H-04", H, "human minority objection")
        cycle.close_deliberation("H-01", H)
        for alias in ("H-01", "H-02", "H-03"):
            cycle.cast_vote(alias, H, VoteChoice.APPROVE)
        for alias in ("A-01", "A-02", "A-03"):
            cycle.cast_vote(alias, A, VoteChoice.APPROVE)
        cycle.close_vote("H-01", H)  # dissent does not block the clause
        self.assertEqual([d["text"] for d in cycle.dissents],
                         [text, "human minority objection"])
        standing = cycle.participant_standing("A-03")
        self.assertTrue(standing["eligible"])
        self.assertEqual(standing["penalty"], 0)
        self.assertEqual(standing["dissent_count"], 1)

    def test_deliberation_must_be_bilateral(self):
        cycle = to_deliberation(make_cycle())
        cycle.deliberate("H-01", H, stance="support", claim="c",
                         evidence="e", reasoning="r")
        with self.assertRaises(GovernanceError) as ctx:
            cycle.close_deliberation("H-01", H)
        self.assertEqual(ctx.exception.code, "DELIBERATION_NOT_BILATERAL")


class TestGuardsAndRepair(unittest.TestCase):
    def test_not_run_blocks_detection_advance(self):
        cycle = to_detection(make_cycle())
        record = cycle.detect(
            "H-01", H, severity="normal", findings="looks fine",
            check_results={"detection": "PASS"})  # reverification missing
        self.assertEqual(record["check_distribution"]["NOT_RUN"], 1)
        self.assertEqual(cycle.stage, Stage.DETECTION)  # guard holds
        cycle.detect("H-01", H, severity="normal", findings="reran",
                     check_results={"detection": "PASS",
                                    "reverification": "PASS"})
        self.assertEqual(cycle.stage, Stage.CLOSABLE)

    def test_execution_version_mismatch_rejected(self):
        cycle = pass_vote(make_cycle())
        with self.assertRaises(GovernanceError) as ctx:
            cycle.execute("H-01", H, clause_hash="0" * 64,
                          operations=["x"], state_before={},
                          state_after={})
        self.assertEqual(ctx.exception.code, "VERSION_MISMATCH")
        self.assertEqual(cycle.stage, Stage.EXECUTION)

    def test_repair_reverify_loop_then_pass(self):
        cycle = to_detection(make_cycle())
        cycle.detect("H-01", H, severity="anomaly", findings="not disclosed",
                     check_results={"detection": "FAIL",
                                    "reverification": "NOT_RUN"})
        self.assertEqual(cycle.stage, Stage.TRACEBACK)
        self.assertEqual(cycle.clause_validity, ClauseValidity.CONFLICTED)
        cycle.traceback("A-01", A, root_cause_stage="execution",
                        category="procedure", evidence="state diff",
                        searched_scope="execution record")
        cycle.remediate("H-01", H, plan="fix disclosure",
                        authorization="clause",
                        state_after={"gate": "on", "disclosed": True})
        first = cycle.reverify(
            "A-01", A, check_results={"detection": "PASS",
                                      "reverification": "FAIL"})
        self.assertFalse(first["passed"])
        self.assertEqual(cycle.stage, Stage.TRACEBACK)  # loop back
        cycle.traceback("A-01", A, root_cause_stage="remediation",
                        category="content", evidence="field still missing",
                        searched_scope="report")
        cycle.remediate("H-01", H, plan="backfill field",
                        authorization="clause",
                        state_after={"gate": "on", "disclosed": True})
        second = cycle.reverify(
            "A-01", A, check_results={"detection": "PASS",
                                      "reverification": "PASS"})
        self.assertTrue(second["passed"])
        self.assertEqual(cycle.clause_validity, ClauseValidity.VALID)
        cycle.close("H-01", H)
        self.assertEqual(cycle.reverify_failures, 1)

    def test_reverify_not_run_holds_without_counting_failure(self):
        cycle = to_detection(make_cycle())
        cycle.detect("H-01", H, severity="severe", findings="bad",
                     check_results={"detection": "FAIL",
                                    "reverification": "PASS"})
        cycle.traceback("A-01", A, root_cause_stage="execution",
                        category="unknown", evidence="insufficient",
                        searched_scope="logs", unsearched_scope="vendor")
        cycle.remediate("H-01", H, plan="stopgap",
                        authorization="emergency", ratified=False,
                        state_after={"gate": "on"})
        with self.assertRaises(GovernanceError) as ctx:
            cycle.reverify("A-01", A,
                           check_results={"detection": "PASS",
                                          "reverification": "PASS"})
        self.assertEqual(ctx.exception.code, "UNRATIFIED_EMERGENCY_REPAIR")
        cycle.ratify_remediation("H-02", H)
        record = cycle.reverify("A-01", A,
                                check_results={"detection": "PASS"})
        self.assertFalse(record["passed"])
        self.assertEqual(cycle.stage, Stage.REVERIFICATION)
        self.assertEqual(cycle.reverify_failures, 0)

    def test_repeated_reverify_failure_escalates(self):
        cycle = to_detection(make_cycle(max_reverify_failures=2))
        for _ in range(2):
            cycle.detect("H-01", H, severity="anomaly", findings="bad",
                         check_results={"detection": "FAIL",
                                        "reverification": "PASS"})
            cycle.traceback("A-01", A, root_cause_stage="execution",
                            category="content", evidence="e",
                            searched_scope="s")
            cycle.remediate("H-01", H, plan="p", authorization="clause",
                            state_after={})
            cycle.reverify("A-01", A,
                           check_results={"detection": "FAIL",
                                          "reverification": "PASS"})
            if cycle.stage is Stage.TRACEBACK:
                # re-enter via traceback->remediation path next round:
                cycle.traceback("A-01", A, root_cause_stage="remediation",
                                category="content", evidence="e",
                                searched_scope="s")
                cycle.remediate("H-01", H, plan="p2",
                                authorization="clause", state_after={})
                cycle.reverify("A-01", A,
                               check_results={"detection": "FAIL",
                                              "reverification": "PASS"})
                break
        self.assertEqual(cycle.stage, Stage.ESCALATED)


class TestFormalizationAndRegistry(unittest.TestCase):
    def test_annotation_disagreement_sends_formalization_back(self):
        cycle = make_cycle()
        cycle.submit_proposal(
            "H-01", H, title="t", motivation="m", affected_parties=["x"],
            expected_effect="e", known_risks=[], relation="new",
            natural_language_text="text")
        with self.assertRaises(GovernanceError) as ctx:
            cycle.formalize(
                "H-01", H, clause_id="C-1", formal_statement="f",
                formal_language="fol", scope={}, obligation_strength="must",
                exceptions=[], decision_procedure={},
                evidence_requirements=[],
                annotations=[
                    {"annotator_alias": "H-02", "annotator_kind": "human",
                     "verdicts": ["PASS", "PASS", "PASS", "PASS"]},
                    {"annotator_alias": "A-02", "annotator_kind": "ai",
                     "verdicts": ["FAIL", "FAIL", "PASS", "PASS"]},
                ])
        self.assertEqual(ctx.exception.code, "ANNOTATION_DISAGREEMENT")
        self.assertEqual(cycle.stage, Stage.FORMALIZATION)

    def test_registry_is_frozen_and_bilateral(self):
        with self.assertRaises(ValueError):
            RegistryLock(cycle_id="x", human_roster=("H-1",), ai_roster=())
        with self.assertRaises(ValueError):
            RegistryLock(cycle_id="x", human_roster=("S-1",),
                         ai_roster=("S-1",))
        cycle = make_cycle()
        with self.assertRaises(Exception):  # frozen dataclass
            cycle.registry.human_threshold = 0.1  # type: ignore[misc]
        payload = cycle.registry.to_payload()
        self.assertTrue(payload["ai_vote_binding"])

    def test_wrong_stage_and_duplicate_proposal(self):
        cycle = make_cycle()
        with self.assertRaises(GovernanceError) as ctx:
            cycle.cast_vote("H-01", H, VoteChoice.APPROVE)
        self.assertEqual(ctx.exception.code, "WRONG_STAGE")
        kwargs = dict(title="t", motivation="m", affected_parties=["x"],
                      expected_effect="e", known_risks=[], relation="new",
                      natural_language_text="text")
        first = cycle.submit_proposal("H-01", H, **kwargs)
        # Same content again: stage has moved on, so entry rejects rather
        # than minting a duplicate governance path.
        with self.assertRaises(GovernanceError):
            cycle.submit_proposal("H-01", H, **kwargs)
        self.assertTrue(first.endswith("P001"))


if __name__ == "__main__":
    unittest.main()
