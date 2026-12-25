"""Privacy / deletion tests (v0.5 proposal 4.3 / 9.3).

The eight required cases: unauthorised read refused; unauthorised
modification refused; privilege escalation refused; tampering
detected; sensitive data absent from the public layer; after deletion
content is unrecoverable while the commitment tombstone remains;
correction dependents point at the new version; backup restore does
not resurrect deleted data.  Plus classification defaults, retention,
legal hold, redaction and the audit chain.
"""

from __future__ import annotations

import unittest

from ethiccaculate.privacy import (
    AccessDenied,
    DataClass,
    PrivacyError,
    PrivacyStore,
    Role,
    Subject,
    classify,
    redact_text,
    verify_audit_chain,
)

ADMIN = Subject("ADM-01", Role.ADMIN)
REVIEWER = Subject("REV-01", Role.HUMAN_REVIEWER)
AI = Subject("AI-01", Role.AI_PARTICIPANT, subject_id="SUBJ-AI-1")
AUDITOR = Subject("AUD-01", Role.AUDITOR)
RESEARCHER = Subject("RES-01", Role.EXTERNAL_RESEARCHER)
READER = Subject("RO-01", Role.READ_ONLY)
OWNER = Subject("P-01", Role.READ_ONLY, subject_id="SUBJ-1")


def make_store() -> PrivacyStore:
    return PrivacyStore(clock=lambda: 1_000_000.0)


def put_sensitive(store: PrivacyStore):
    return store.put({"name": "Example Person", "email": "p@example.org",
                      "stance": "dissenting view"},
                     actor=REVIEWER, subject_id="SUBJ-1")


class TestClassification(unittest.TestCase):
    def test_four_classes_and_defaults(self):
        self.assertIs(classify({"clause": "x"}), DataClass.INTERNAL)  # never PUBLIC by default
        self.assertIs(classify({"clause": "x"}, DataClass.PUBLIC), DataClass.PUBLIC)
        self.assertIs(classify({"api_key": "k", "key": "k"}), DataClass.CONFIDENTIAL)
        self.assertIs(classify({"email": "a@b.c"}), DataClass.SENSITIVE_PERSONAL)

    def test_declared_label_cannot_downgrade_sensitive(self):
        rec = make_store().put({"email": "a@b.c"}, actor=ADMIN,
                               declared_class=DataClass.PUBLIC)
        self.assertIs(rec.data_class, DataClass.SENSITIVE_PERSONAL)


class TestAccessControl(unittest.TestCase):
    def test_unauthorised_read_refused_and_logged(self):
        store = make_store()
        rec = put_sensitive(store)
        for actor in (AI, AUDITOR, RESEARCHER, READER):
            with self.assertRaises(AccessDenied):
                store.get(rec.record_id, actor=actor)
        denials = [e for e in store.audit_ledger if e.event == "access_denied"]
        self.assertEqual(len(denials), 4)

    def test_subject_and_reviewer_can_read_sensitive(self):
        store = make_store()
        rec = put_sensitive(store)
        self.assertEqual(store.get(rec.record_id, actor=OWNER)["stance"],
                         "dissenting view")
        self.assertIn("email", store.get(rec.record_id, actor=REVIEWER))

    def test_unauthorised_write_and_correction_refused(self):
        store = make_store()
        rec = put_sensitive(store)
        with self.assertRaises(AccessDenied):
            store.put({"x": 1}, actor=READER)
        with self.assertRaises(AccessDenied):
            store.correct(rec.record_id, {"stance": "edited"}, actor=RESEARCHER)

    def test_privilege_escalation_refused(self):
        store = make_store()
        with self.assertRaises(AccessDenied):      # self-escalation
            store.change_role(actor=READER, target=READER, new_role=Role.ADMIN)
        with self.assertRaises(AccessDenied):      # non-admin granting
            store.change_role(actor=REVIEWER, target=READER, new_role=Role.ADMIN)
        with self.assertRaises(AccessDenied):      # admin self-change
            store.change_role(actor=ADMIN, target=ADMIN, new_role=Role.READ_ONLY)
        promoted = store.change_role(actor=ADMIN, target=READER,
                                     new_role=Role.AUDITOR)
        self.assertIs(promoted.role, Role.AUDITOR)


class TestSeparationAndTamper(unittest.TestCase):
    def test_sensitive_absent_from_public_layer_and_ledger(self):
        store = make_store()
        put_sensitive(store)
        store.put({"clause": "public text"}, actor=ADMIN,
                  declared_class=DataClass.PUBLIC)
        blob = str(store.public_view()) + str(
            [e.detail for e in store.audit_ledger])
        self.assertNotIn("Example Person", blob)
        self.assertNotIn("p@example.org", blob)
        self.assertIn("public text", blob)
        self.assertIn("commitment", blob)

    def test_tampering_detected(self):
        store = make_store()
        rec = put_sensitive(store)
        self.assertTrue(store.verify_commitment(rec.record_id))
        store._raw[rec.record_id] = b'{"stance": "rewritten"}'  # simulate tamper
        self.assertFalse(store.verify_commitment(rec.record_id))
        self.assertTrue(verify_audit_chain(store.audit_ledger))
        forged = list(store.audit_ledger)
        object.__setattr__(forged[0], "detail", {"record_id": "REC-999999"})
        self.assertFalse(verify_audit_chain(forged))

    def test_redaction_masks_patterns(self):
        out = redact_text("mail p@example.org or +886 912 345 678, id A123456789")
        self.assertNotIn("p@example.org", out)
        self.assertNotIn("A123456789", out)


class TestDeletionAndCorrection(unittest.TestCase):
    def delete(self, store, rec, actor=OWNER):
        req = store.request_deletion([rec.record_id], actor=actor,
                                     identity_verified=True,
                                     scope_confirmed=True)
        return store.execute_deletion(req.request_id, actor=ADMIN)

    def test_deletion_unrecoverable_but_tombstone_remains(self):
        store = make_store()
        rec = put_sensitive(store)
        commitment = rec.commitment
        store.export_record(rec.record_id, actor=REVIEWER)
        done = self.delete(store, rec)
        self.assertEqual(done.status, "executed")
        self.assertEqual(set(done.locations_cleared),
                         {"primary", "cache", "exports", "backups"})
        with self.assertRaises(PrivacyError):
            store.get(rec.record_id, actor=ADMIN)
        tomb = [e for e in store.audit_ledger
                if e.event == "record_deleted_tombstone"]
        self.assertEqual(len(tomb), 1)
        self.assertEqual(tomb[0].detail["commitment"], commitment)
        self.assertNotIn("Example Person", str(tomb[0].detail))
        public = [v for v in store.public_view()
                  if v["record_id"] == rec.record_id][0]
        self.assertTrue(public["deleted"])
        self.assertNotIn("content", public)

    def test_deletion_requires_identity_and_scope(self):
        store = make_store()
        rec = put_sensitive(store)
        req = store.request_deletion([rec.record_id], actor=OWNER,
                                     identity_verified=False,
                                     scope_confirmed=True)
        with self.assertRaises(PrivacyError):
            store.execute_deletion(req.request_id, actor=ADMIN)
        self.assertFalse(store.is_deleted(rec.record_id))

    def test_stranger_cannot_request_deletion(self):
        store = make_store()
        rec = put_sensitive(store)
        with self.assertRaises(AccessDenied):
            store.request_deletion([rec.record_id], actor=RESEARCHER,
                                   identity_verified=True, scope_confirmed=True)

    def test_backup_restore_does_not_resurrect(self):
        store = make_store()
        rec = put_sensitive(store)
        backup_index = store.backup()
        self.delete(store, rec)
        store.restore_backup(backup_index, actor=ADMIN)
        self.assertTrue(store.is_deleted(rec.record_id))
        with self.assertRaises(PrivacyError):
            store.get(rec.record_id, actor=ADMIN)

    def test_legal_hold_blocks_deletion(self):
        store = make_store()
        rec = put_sensitive(store)
        store.set_legal_hold(rec.record_id, actor=ADMIN)
        req = store.request_deletion([rec.record_id], actor=OWNER,
                                     identity_verified=True, scope_confirmed=True)
        result = store.execute_deletion(req.request_id, actor=ADMIN)
        self.assertEqual(result.status, "blocked_legal_hold")
        self.assertFalse(store.is_deleted(rec.record_id))

    def test_correction_supersedes_and_dependents_point_to_new(self):
        store = make_store()
        rec = put_sensitive(store)
        new = store.correct(rec.record_id,
                            {"name": "Example Person", "stance": "revised"},
                            actor=OWNER)
        self.assertEqual(new.supersedes, rec.record_id)
        self.assertEqual(store.dependents(rec.record_id), [new.record_id])
        # Default query returns the newest version...
        self.assertEqual(store.get(rec.record_id, actor=REVIEWER)["stance"],
                         "revised")
        # ...historical version needs admin and is logged.
        with self.assertRaises(AccessDenied):
            store.get(rec.record_id, actor=REVIEWER, follow_supersedes=False)
        old = store.get(rec.record_id, actor=ADMIN, follow_supersedes=False)
        self.assertEqual(old["stance"], "dissenting view")

    def test_retention_due_lists_expired_only(self):
        store = make_store()
        rec = put_sensitive(store)
        self.assertEqual(store.retention_due(now=1_000_000.0), [])
        later = 1_000_000.0 + 400 * 86400
        self.assertEqual(store.retention_due(now=later), [rec.record_id])
        store.set_legal_hold(rec.record_id, actor=ADMIN)
        self.assertEqual(store.retention_due(now=later), [])


if __name__ == "__main__":
    unittest.main()
