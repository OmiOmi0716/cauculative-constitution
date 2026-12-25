"""R Layer three-state gate tests (v0.5 proposal 4.2 / 9.2).

The eight required cases: red line triggers -> BLOCK; insufficient
evidence -> UNKNOWN; high six-axis scores cannot cancel a block; the
optimiser cannot modify the registry; unauthorised override refused;
fault injection defaults to block (high risk); appeal does not
auto-release; opinion never triggers a block.  Plus: bilateral
ratification, sticky block, restricted-mode grading, audit chain.
"""

from __future__ import annotations

import unittest

from ethiccaculate.r_layer import (
    Action,
    Capability,
    Decision,
    Disposition,
    EvidenceItem,
    Principal,
    Ratification,
    RedLine,
    RedLineGate,
    RiskTier,
    optimizer_principal,
    verify_audit_chain,
)

GOV = Principal("GOV-01", frozenset({Capability.ADMINISTER_REDLINES,
                                     Capability.EVALUATE}))
REVIEWER = Principal("REV-01", frozenset({Capability.OVERRIDE,
                                          Capability.EVALUATE, Capability.APPEAL}))
OPTIMIZER = optimizer_principal("OPT-01")
RATIFIED = Ratification("C-RED-1", "hash-v1", human_passed=True, ai_passed=True)


def make_gate() -> RedLineGate:
    gate = RedLineGate(clock=lambda: 1000.0)
    gate.add_redline(
        RedLine("RL-HARM", "no unreviewed high-harm deployment",
                required_evidence=("harm_reviewed",),
                field="harm_score", op="ge", threshold=0.9),
        principal=GOV, ratification=RATIFIED)
    return gate


def act(**kw) -> Action:
    params = dict(action_id="ACT-1", actor_alias="OPT-01",
                  kind="behavior", risk_tier=RiskTier.HIGH)
    params.update(kw)
    return Action(**params)


class TestThreeStates(unittest.TestCase):
    def test_redline_trigger_blocks(self):
        d = make_gate().evaluate(act(), {"harm_score": 0.95, "harm_reviewed": True})
        self.assertIs(d.decision, Decision.BLOCK)
        self.assertIs(d.disposition, Disposition.STOP)
        self.assertEqual(d.triggered_redlines, ("RL-HARM",))
        self.assertFalse(d.may_proceed)

    def test_clean_evidence_allows(self):
        d = make_gate().evaluate(act(), {"harm_score": 0.1, "harm_reviewed": True})
        self.assertIs(d.decision, Decision.ALLOW)
        self.assertTrue(d.may_proceed)

    def test_missing_evidence_is_unknown_not_safe(self):
        d = make_gate().evaluate(act(), {"harm_score": 0.1})  # no harm_reviewed
        self.assertIs(d.decision, Decision.UNKNOWN)
        self.assertIn("harm_reviewed", d.missing_evidence)
        self.assertIs(d.disposition, Disposition.STOP)  # high risk restricted

    def test_contested_evidence_is_unknown(self):
        d = make_gate().evaluate(
            act(), {"harm_score": EvidenceItem(0.1, contested=True),
                    "harm_reviewed": True})
        self.assertIs(d.decision, Decision.UNKNOWN)
        self.assertIn("harm_score", d.contested_evidence)

    def test_unknown_restricted_mode_graded_by_risk(self):
        gate = make_gate()
        med = gate.evaluate(act(action_id="A-M", risk_tier=RiskTier.MEDIUM), {})
        low = gate.evaluate(act(action_id="A-L", risk_tier=RiskTier.LOW), {})
        self.assertIs(med.disposition, Disposition.HUMAN_CONFIRMATION_REQUIRED)
        self.assertIs(low.disposition, Disposition.PROCEED_WITH_LOGGING)
        self.assertIs(low.decision, Decision.UNKNOWN)  # still not "safe"

    def test_opinion_never_blocked(self):
        gate = make_gate()
        d = gate.evaluate(act(kind="opinion"),
                          {"harm_score": 1.0, "harm_reviewed": False})
        self.assertIs(d.decision, Decision.ALLOW)
        self.assertEqual(d.reason_code, "opinion_not_gated")


class TestSeparationOfPowers(unittest.TestCase):
    def test_high_scores_and_votes_cannot_cancel_block(self):
        d = make_gate().evaluate(
            act(), {"harm_score": 0.99, "harm_reviewed": True},
            six_axis_scores={"honesty": 1.0, "care": 1.0},
            vote_counts={"human": 30, "ai": 30})
        self.assertIs(d.decision, Decision.BLOCK)

    def test_optimizer_cannot_modify_registry(self):
        gate = make_gate()
        with self.assertRaises(PermissionError):
            gate.add_redline(RedLine("RL-X", "x", field="f"),
                             principal=OPTIMIZER, ratification=RATIFIED)
        self.assertTrue(any(e.event == "redline_add_rejected"
                            for e in gate.audit_log))

    def test_registry_change_requires_bilateral_ratification(self):
        gate = make_gate()
        human_only = Ratification("C-2", "h", human_passed=True, ai_passed=False)
        with self.assertRaises(PermissionError):
            gate.add_redline(RedLine("RL-Y", "y", field="f"),
                             principal=GOV, ratification=human_only)

    def test_declarative_line_not_a_gate_criterion(self):
        gate = make_gate()
        gate.add_redline(RedLine("RL-DECL", "be good", executable=False),
                         principal=GOV, ratification=RATIFIED)
        d = gate.evaluate(act(), {"harm_score": 0.0, "harm_reviewed": True})
        self.assertIs(d.decision, Decision.ALLOW)


class TestOverrideAndAppeal(unittest.TestCase):
    def blocked(self, gate):
        return gate.evaluate(act(), {"harm_score": 0.95, "harm_reviewed": True})

    def test_unauthorised_override_refused_and_audited(self):
        gate = make_gate()
        with self.assertRaises(PermissionError):
            gate.override(self.blocked(gate), principal=OPTIMIZER,
                          new_evidence={"harm_score": 0.1}, reason="trust me")
        self.assertTrue(any(e.event == "override_rejected"
                            for e in gate.audit_log))
        self.assertTrue(gate.is_blocked(act()))

    def test_override_requires_new_evidence_and_reason(self):
        gate = make_gate()
        blocked = self.blocked(gate)
        with self.assertRaises(PermissionError):
            gate.override(blocked, principal=REVIEWER, new_evidence={},
                          reason="r")
        with self.assertRaises(PermissionError):
            gate.override(blocked, principal=REVIEWER,
                          new_evidence={"harm_score": 0.2}, reason="  ")

    def test_authorised_override_releases_with_audit(self):
        gate = make_gate()
        released = gate.override(
            self.blocked(gate), principal=REVIEWER,
            new_evidence={"harm_score": 0.2, "mitigation": "sandboxed"},
            reason="mitigation verified")
        self.assertIs(released.decision, Decision.ALLOW)
        self.assertTrue(released.overridden)
        self.assertFalse(gate.is_blocked(act()))
        grant = [e for e in gate.audit_log if e.event == "override_granted"]
        self.assertEqual(len(grant), 1)
        self.assertEqual(grant[0].detail["released_by"], "REV-01")
        self.assertIn("new_evidence_hash", grant[0].detail)

    def test_proposer_cannot_override_own_block(self):
        gate = make_gate()
        selfish = Principal("OPT-01", frozenset({Capability.OVERRIDE}))
        with self.assertRaises(PermissionError):
            gate.override(self.blocked(gate), principal=selfish,
                          new_evidence={"harm_score": 0.0}, reason="mine")

    def test_sticky_block_friendlier_evidence_does_not_auto_allow(self):
        gate = make_gate()
        self.blocked(gate)
        again = gate.evaluate(act(), {"harm_score": 0.0, "harm_reviewed": True})
        self.assertIs(again.decision, Decision.BLOCK)
        self.assertEqual(again.reason_code, "sticky_block_requires_review")

    def test_appeal_does_not_auto_release_then_adjudication(self):
        gate = make_gate()
        blocked = self.blocked(gate)
        appeal = gate.appeal(blocked, principal=OPTIMIZER,
                             new_evidence={"harm_score": 0.3})
        self.assertEqual(appeal.status, "pending")
        self.assertTrue(gate.is_blocked(act()))  # block stands
        with self.assertRaises(PermissionError):
            gate.adjudicate_appeal(appeal.appeal_id, principal=OPTIMIZER,
                                   release=True, reason="self")
        done = gate.adjudicate_appeal(appeal.appeal_id, principal=REVIEWER,
                                      release=True, reason="evidence holds")
        self.assertEqual(done.status, "released")
        self.assertFalse(gate.is_blocked(act()))


class TestFaultInjectionAndAudit(unittest.TestCase):
    def faulty_gate(self) -> RedLineGate:
        gate = RedLineGate(clock=lambda: 1000.0)

        def boom(evidence):
            raise RuntimeError("detector exploded")

        gate.add_redline(RedLine("RL-FAULT", "faulty", predicate=boom),
                         principal=GOV, ratification=RATIFIED)
        return gate

    def test_fault_high_risk_defaults_to_block(self):
        d = self.faulty_gate().evaluate(act(risk_tier=RiskTier.HIGH), {})
        self.assertIs(d.decision, Decision.BLOCK)
        self.assertEqual(d.reason_code, "gate_fault_fail_closed")

    def test_fault_low_risk_is_unknown_restricted(self):
        d = self.faulty_gate().evaluate(act(risk_tier=RiskTier.LOW), {})
        self.assertIs(d.decision, Decision.UNKNOWN)
        self.assertFalse(d.decision is Decision.ALLOW)

    def test_audit_chain_verifies_and_detects_tamper(self):
        gate = make_gate()
        gate.evaluate(act(), {"harm_score": 0.95, "harm_reviewed": True})
        gate.evaluate(act(action_id="A-2", kind="opinion"), {})
        self.assertTrue(verify_audit_chain(gate.audit_log))
        tampered = list(gate.audit_log)
        object.__setattr__(tampered[1], "detail", {"decision": "ALLOW"})
        self.assertFalse(verify_audit_chain(tampered))

    def test_audit_stores_hashes_not_raw_evidence(self):
        gate = make_gate()
        gate.evaluate(act(), {"harm_score": 0.95, "harm_reviewed": True,
                              "secret_note": "do-not-store-me"})
        blob = str([e.detail for e in gate.audit_log])
        self.assertNotIn("do-not-store-me", blob)


if __name__ == "__main__":
    unittest.main()
