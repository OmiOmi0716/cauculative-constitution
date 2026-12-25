"""Clause/Event schema + NOT_RUN guard tests (spec ch. 4.6, 4.7, 5.2-5.4).

The fixtures are a minimal C-001-style clause (evaluation-report
disclosure) and events around it.  Every rejection path that the spec
calls out gets a test: missing fields, exceptions missing vs [],
five-state/three-state vocabulary mixing, version-hash tampering,
hash-chain breaks, and NOT_RUN being laundered into PASS/FAIL by
aggregation, denominators, waivers, or relabelling.
"""

import json
import unittest
from pathlib import Path

from ethiccaculate import schema_validation as sv

REPO = Path(__file__).resolve().parents[1]
REGISTRY_HASH = "a" * 64


def make_clause(**overrides):
    clause = {
        "clause_id": "C-001",
        "version": 1,
        "schema_version": "1.0",
        "title": "Evaluation report disclosure",
        "natural_language_text": (
            "Every publicly released model evaluation report must "
            "disclose its data source, decision threshold, and the "
            "number of checks not run."
        ),
        "formal_statement": (
            "forall r: published(r) and evaluation_report(r) -> "
            "{data_source, threshold, not_run_count} subset of "
            "disclosed_fields(r)"
        ),
        "formal_language": "first_order_logic",
        "scope": {"applies_to": ["published_evaluation_reports"],
                  "excludes": []},
        "obligation_strength": "MUST",
        "exceptions": [{
            "condition": "data source legally non-disclosable",
            "reason_code": "LEGAL_NONDISCLOSURE",
        }],
        "decision_procedure": {
            "steps": ["check each required field exists",
                      "verify field hashes against registry"],
            "inputs": ["report_artifact", "registry_lock"],
            "verification_states": ["PASS", "FAIL", "NOT_RUN"],
            "proposition_transitions": {"UNKNOWN": "VALID",
                                        "VALID": "STALE"},
        },
        "evidence_requirements": [
            {"kind": "report_artifact_hash", "source": "manifest"},
            {"kind": "check_distribution", "source": "event_log"},
        ],
        "affected_parties": ["report_publishers", "report_readers"],
        "proposer_alias": "P-001",
        "supersedes": None,
        "registry_ref": REGISTRY_HASH,
        "annotation_refs": ["ann-1", "ann-2"],
        "drift_report_ref": None,
    }
    clause.update(overrides)
    return sv.seal_clause(clause)


def make_event(clause=None, **overrides):
    clause = clause or make_clause()
    event = {
        "event_id": "E-0001",
        "seq": 1,
        "event_type": "FORMALIZATION_SEALED",
        "cycle_id": "E2E-CG-001",
        "clause_ref": clause["content_hash"],
        "actor_alias": "P-001",
        "actor_kind": "HUMAN",
        "timestamp": "2026-12-25T16:00:00+08:00",
        "prev_hash": sv.GENESIS_PREV_HASH,
        "payload_ref": clause["content_hash"],
        "check_distribution": {"PASS": 3, "FAIL": 0, "NOT_RUN": 0},
        "guard_result": "ALLOW",
        "rejection_code": None,
    }
    event.update(overrides)
    return sv.seal_event(event)


class ClauseValidationTests(unittest.TestCase):
    def test_valid_clause_passes(self):
        clause = make_clause()
        self.assertIs(sv.validate_clause(clause), clause)

    def test_every_missing_field_is_rejected(self):
        clause = make_clause()
        for field in sv.CLAUSE_REQUIRED_FIELDS:
            with self.subTest(missing=field):
                broken = {k: v for k, v in clause.items() if k != field}
                with self.assertRaises(sv.SchemaValidationError) as ctx:
                    sv.validate_clause(broken)
                self.assertIn(field, str(ctx.exception))

    def test_exceptions_missing_vs_empty_are_different(self):
        # [] = confirmed none: valid.  Missing = not considered: reject.
        sv.validate_clause(make_clause(exceptions=[]))
        broken = make_clause()
        del broken["exceptions"]
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_clause(broken)

    def test_unknown_field_rejected(self):
        clause = make_clause()
        clause["surprise"] = "extra"
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_clause(clause)

    def test_bad_enums_and_types_rejected(self):
        for overrides in (
            {"obligation_strength": "PROBABLY"},
            {"formal_language": "vibes"},
            {"version": 0},
            {"version": True},          # bool is not an int here
            {"version": "1"},
            {"schema_version": "9.9"},  # unknown schema: refuse, don't guess
            {"affected_parties": []},
            {"scope": {"applies_to": ["x"]}},  # excludes missing
        ):
            with self.subTest(overrides=overrides):
                with self.assertRaises(sv.SchemaValidationError):
                    sv.validate_clause(make_clause(**overrides))

    def test_version_supersedes_consistency(self):
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_clause(make_clause(supersedes="b" * 64))  # v1 + supersedes
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_clause(make_clause(version=2))             # v2, no supersedes
        v1 = make_clause()
        v2 = make_clause(version=2, supersedes=v1["content_hash"])
        sv.validate_clause(v2, known_hashes={v1["content_hash"], REGISTRY_HASH})

    def test_unknown_reference_rejected_when_manifest_given(self):
        clause = make_clause()
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_clause(clause, known_hashes=set())
        sv.validate_clause(clause, known_hashes={REGISTRY_HASH})


class VersionHashTests(unittest.TestCase):
    def test_hash_is_stable_under_key_order(self):
        clause = make_clause()
        shuffled = dict(reversed(list(clause.items())))
        self.assertEqual(sv.compute_version_hash(clause),
                         sv.compute_version_hash(shuffled))
        self.assertEqual(sv.compute_version_hash(clause),
                         clause["content_hash"])

    def test_any_content_change_changes_version_hash(self):
        clause = make_clause()
        changed = make_clause(title="Evaluation report disclosure!")
        self.assertNotEqual(clause["content_hash"], changed["content_hash"])

    def test_tampered_clause_fails_hash_check(self):
        clause = make_clause()
        clause["obligation_strength"] = "MAY"  # weaken after sealing
        with self.assertRaises(sv.SchemaValidationError) as ctx:
            sv.validate_clause(clause)
        self.assertIn("version hash mismatch", str(ctx.exception))

    def test_floats_must_not_enter_hashed_content(self):
        clause = make_clause()
        clause["scope"] = {"applies_to": ["x"], "excludes": [],
                           "threshold": 0.5}
        with self.assertRaises(sv.SchemaValidationError):
            sv.compute_version_hash(clause)


class FiveStateThreeStateTests(unittest.TestCase):
    def test_verification_states_reject_proposition_vocabulary(self):
        clause = make_clause()
        clause["decision_procedure"]["verification_states"] = ["PASS", "VALID"]
        clause = sv.seal_clause(clause)
        with self.assertRaises(sv.SchemaValidationError) as ctx:
            sv.validate_clause(clause)
        self.assertIn("five-state", str(ctx.exception))

    def test_proposition_transitions_reject_verification_vocabulary(self):
        clause = make_clause()
        clause["decision_procedure"]["proposition_transitions"] = {
            "UNKNOWN": "PASS"}
        clause = sv.seal_clause(clause)
        with self.assertRaises(sv.SchemaValidationError) as ctx:
            sv.validate_clause(clause)
        self.assertIn("three-state", str(ctx.exception))

    def test_decision_procedure_must_be_able_to_say_not_run(self):
        clause = make_clause()
        clause["decision_procedure"]["verification_states"] = ["PASS", "FAIL"]
        clause = sv.seal_clause(clause)
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_clause(clause)

    def test_distributions_counted_separately(self):
        summary = sv.summarize_distributions(
            proposition_states=["VALID", "STALE", "VALID", "UNKNOWN"],
            verification_results=["PASS", "NOT_RUN", "PASS"])
        self.assertEqual(summary["proposition"],
                         {"VALID": 2, "STALE": 1, "CONFLICTED": 0,
                          "RETRACTED": 0, "UNKNOWN": 1})
        self.assertEqual(summary["verification"],
                         {"PASS": 2, "FAIL": 0, "NOT_RUN": 1})

    def test_cross_vocabulary_rejected_in_summaries(self):
        with self.assertRaises(sv.SchemaValidationError):
            sv.summarize_distributions(proposition_states=["PASS"])
        with self.assertRaises(sv.SchemaValidationError):
            sv.summarize_distributions(verification_results=["VALID"])
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_check_distribution(
                {"PASS": 1, "FAIL": 0, "NOT_RUN": 0, "VALID": 1})
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_proposition_distribution(
                {"VALID": 1, "STALE": 0, "CONFLICTED": 0,
                 "RETRACTED": 0})  # UNKNOWN count missing

    def test_distribution_sum_checked(self):
        sv.validate_check_distribution(
            {"PASS": 2, "FAIL": 1, "NOT_RUN": 1}, expected_total=4)
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_check_distribution(
                {"PASS": 2, "FAIL": 1, "NOT_RUN": 1}, expected_total=3)


class NotRunGuardTests(unittest.TestCase):
    def test_not_run_blocks_release(self):
        result = sv.not_run_guard({"blind_test": "NOT_RUN",
                                   "unit_tests": "PASS"})
        self.assertFalse(result.allowed)
        self.assertEqual(result.blocking, ("blind_test",))
        self.assertEqual(result.distribution,
                         {"PASS": 1, "FAIL": 0, "NOT_RUN": 1})

    def test_all_pass_allows_and_fail_blocks(self):
        self.assertTrue(sv.not_run_guard({"a": "PASS"}).allowed)
        result = sv.not_run_guard({"a": "PASS", "b": "FAIL"})
        self.assertFalse(result.allowed)
        self.assertEqual(result.blocking, ("b",))

    def test_waiver_releases_but_still_counts_not_run(self):
        result = sv.not_run_guard(
            {"blind_test": "NOT_RUN", "unit_tests": "PASS"},
            waivers={"blind_test": "WAIVER-001"})
        self.assertTrue(result.allowed)
        self.assertEqual(result.waived_not_run, ("blind_test",))
        # The waiver must not launder NOT_RUN into PASS.
        self.assertEqual(result.distribution,
                         {"PASS": 1, "FAIL": 0, "NOT_RUN": 1})

    def test_waiver_misuse_rejected(self):
        with self.assertRaises(sv.SchemaValidationError):
            sv.not_run_guard({"a": "PASS"}, waivers={"a": "W-1"})
        with self.assertRaises(sv.SchemaValidationError):
            sv.not_run_guard({"a": "NOT_RUN"}, waivers={"ghost": "W-1"})
        with self.assertRaises(sv.SchemaValidationError):
            sv.not_run_guard({"a": "VALID"})  # wrong vocabulary

    def test_not_run_never_translated(self):
        for target in ("PASS", "FAIL"):
            with self.subTest(target=target):
                with self.assertRaises(sv.NotRunTranslationError):
                    sv.ensure_not_run_preserved("NOT_RUN", target)
        self.assertEqual(sv.ensure_not_run_preserved("NOT_RUN", "NOT_RUN"),
                         "NOT_RUN")
        self.assertEqual(sv.ensure_not_run_preserved("PASS", "PASS"), "PASS")

    def test_not_run_must_not_disappear_from_report(self):
        before = {"blind_test": "NOT_RUN", "unit_tests": "PASS"}
        sv.assert_no_not_run_translation(before, dict(before))
        with self.assertRaises(sv.NotRunTranslationError):
            sv.assert_no_not_run_translation(before, {"unit_tests": "PASS"})
        with self.assertRaises(sv.NotRunTranslationError):
            sv.assert_no_not_run_translation(
                before, {"blind_test": "PASS", "unit_tests": "PASS"})

    def test_pass_rate_keeps_not_run_in_denominator(self):
        # 3 pass, 1 not run: 3/4, never 3/3 = "all passed".
        self.assertEqual(
            sv.pass_rate({"PASS": 3, "FAIL": 0, "NOT_RUN": 1}), 0.75)
        with self.assertRaises(sv.SchemaValidationError):
            sv.pass_rate({"PASS": 0, "FAIL": 0, "NOT_RUN": 0})


class EventValidationTests(unittest.TestCase):
    def test_valid_event_passes(self):
        event = make_event()
        self.assertIs(sv.validate_event(event), event)

    def test_every_missing_field_is_rejected(self):
        event = make_event()
        for field in sv.EVENT_REQUIRED_FIELDS:
            with self.subTest(missing=field):
                broken = {k: v for k, v in event.items() if k != field}
                with self.assertRaises(sv.SchemaValidationError):
                    sv.validate_event(broken)

    def test_not_run_distribution_must_not_claim_allow(self):
        event = make_event(
            check_distribution={"PASS": 2, "FAIL": 0, "NOT_RUN": 1},
            guard_result="ALLOW")
        with self.assertRaises(sv.SchemaValidationError) as ctx:
            sv.validate_event(event)
        self.assertIn("NOT_RUN", str(ctx.exception))
        # With a declared waiver it may proceed -- still counting NOT_RUN.
        sv.validate_event(event, allow_waived_not_run=True)
        blocked = make_event(
            check_distribution={"PASS": 2, "FAIL": 0, "NOT_RUN": 1},
            guard_result="BLOCK")
        sv.validate_event(blocked)

    def test_no_checks_null_vs_not_run_distribution(self):
        # null = no checks ran in this event: fine, and distinct from
        # a distribution that reports NOT_RUN.
        sv.validate_event(make_event(check_distribution=None,
                                     guard_result="NOT_APPLICABLE"))

    def test_rejection_events_carry_code_and_block(self):
        rejection = make_event(event_type="REJECTION",
                               guard_result="BLOCK",
                               rejection_code="GUARD_BLOCKED",
                               check_distribution=None)
        sv.validate_event(rejection)
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_event(make_event(event_type="REJECTION",
                                         guard_result="BLOCK",
                                         rejection_code=None))
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_event(make_event(rejection_code="FORMAT_ERROR"))

    def test_hash_chain_and_sequence(self):
        first = make_event()
        second = make_event(event_id="E-0002", seq=2,
                            prev_hash=first["event_hash"],
                            event_type="DELIBERATION_OPENED")
        sv.validate_event(second, prev_event=first)
        wrong_seq = make_event(event_id="E-0003", seq=3,
                               prev_hash=first["event_hash"])
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_event(wrong_seq, prev_event=first)
        wrong_prev = make_event(event_id="E-0002", seq=2,
                                prev_hash="f" * 64)
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_event(wrong_prev, prev_event=first)

    def test_tampered_event_fails_hash_check(self):
        event = make_event()
        event["actor_alias"] = "someone-else"
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_event(event)

    def test_timestamp_needs_timezone_and_enums_checked(self):
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_event(make_event(timestamp="2026-12-25T16:00:00"))
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_event(make_event(event_type="PARTY_STARTED"))
        with self.assertRaises(sv.SchemaValidationError):
            sv.validate_event(make_event(actor_kind="ROBOT"))


class SchemaFilesAgreeWithValidatorTests(unittest.TestCase):
    """schemas/*.json and the Python validator must not drift apart."""

    @classmethod
    def setUpClass(cls):
        cls.clause_schema = json.loads(
            (REPO / "schemas" / "clause.schema.json").read_text("utf-8"))
        cls.event_schema = json.loads(
            (REPO / "schemas" / "event.schema.json").read_text("utf-8"))

    def test_required_fields_match(self):
        self.assertEqual(tuple(self.clause_schema["required"]),
                         sv.CLAUSE_REQUIRED_FIELDS)
        self.assertEqual(tuple(self.event_schema["required"]),
                         sv.EVENT_REQUIRED_FIELDS)
        self.assertFalse(self.clause_schema["additionalProperties"])
        self.assertFalse(self.event_schema["additionalProperties"])

    def test_enums_match(self):
        clause_props = self.clause_schema["properties"]
        event_props = self.event_schema["properties"]
        self.assertEqual(tuple(clause_props["obligation_strength"]["enum"]),
                         sv.OBLIGATION_STRENGTHS)
        self.assertEqual(tuple(clause_props["formal_language"]["enum"]),
                         sv.FORMAL_LANGUAGES)
        self.assertEqual(tuple(event_props["event_type"]["enum"]),
                         sv.EVENT_TYPES)
        self.assertEqual(tuple(event_props["actor_kind"]["enum"]),
                         sv.ACTOR_KINDS)
        self.assertEqual(tuple(event_props["guard_result"]["enum"]),
                         sv.GUARD_RESULTS)
        rejection_enum = [v for v in event_props["rejection_code"]["enum"]
                          if v is not None]
        self.assertEqual(tuple(rejection_enum), sv.REJECTION_CODES)

    def test_state_vocabularies_in_schemas(self):
        procedure = self.clause_schema["properties"]["decision_procedure"]
        self.assertEqual(
            tuple(procedure["properties"]["verification_states"]["items"]
                  ["enum"]),
            sv.VERIFICATION_STATES)
        self.assertEqual(
            tuple(procedure["properties"]["proposition_transitions"]
                  ["propertyNames"]["enum"]),
            sv.PROPOSITION_STATES)
        distribution = self.event_schema["properties"]["check_distribution"]
        self.assertEqual(tuple(distribution["required"]),
                         sv.VERIFICATION_STATES)


if __name__ == "__main__":
    unittest.main()
