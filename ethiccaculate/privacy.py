"""Privacy, retention, deletion and correction for deliberation records.

Implements section 4.3 / 9.3 of the v0.5 modification proposal.
Core sentence, adopted verbatim in spirit: an immutable audit record
does not require raw personal data to be public or retained forever.

* Four data classes -- PUBLIC / INTERNAL / CONFIDENTIAL /
  SENSITIVE_PERSONAL.  Unlabelled records default to INTERNAL, never
  to PUBLIC.  A record that carries identifying fields cannot be
  labelled below SENSITIVE_PERSONAL (no silent downgrade).
* Storage separation: raw content lives in the raw store; the audit
  ledger holds only commitments (salted hashes), event summaries and
  class labels, hash-chained.  The public layer reads only PUBLIC
  records plus commitments/tombstones -- sensitive content never
  appears there.  Hashing / anonymised aliases are not true anonymity;
  that sentence belongs on the front page of any deployment.
* Six roles with least-privilege access; every read, write, denial,
  deletion and correction is written to the access/audit ledger.
  Privilege escalation (including self-escalation) is refused and logged.
* Deletion procedure: identity verification -> scope confirmation ->
  execution across primary store, backups, cache and exports ->
  tombstone commitment ("existed, deleted per procedure") with no
  content.  Restoring a backup re-applies the deletion list first, so
  deleted data does not resurrect.  Legal hold is an explicit exception
  that blocks deletion and is itself audited.
* Correction never overwrites history: the new version points back via
  a ``supersedes`` edge, queries default to the newest version, and
  reading a superseded version needs a higher privilege and is logged.
* Retention periods per class are design values (uncalibrated, not
  legal advice); expiry only *lists* records as due -- deletion still
  goes through the procedure above.

Boundaries: engineering mechanism, not legal advice; applicability of
personal-data law must be assessed separately.  At-rest encryption is a
pluggable cipher interface -- production must supply a vetted cipher
(e.g. AES-GCM from a maintained library); this module does not invent
cryptography, and the default identity cipher is flagged as such.
Identity/qualification criteria for role holders are undecided
(interface only); no threshold is invented here.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Mapping, Optional, Sequence

__all__ = [
    "AccessDenied",
    "AuditEntry",
    "DataClass",
    "DeletionRequest",
    "PrivacyError",
    "PrivacyStore",
    "Record",
    "Role",
    "Subject",
    "classify",
    "redact_text",
    "verify_audit_chain",
]

SCHEMA_VERSION = "privacy/1"
GENESIS_HASH = "0" * 64


def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str)


def _hash(value: Any) -> str:
    return hashlib.sha256(_canon(value).encode("utf-8")).hexdigest()


class PrivacyError(Exception):
    pass


class AccessDenied(PermissionError):
    pass


class DataClass(str, Enum):
    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    SENSITIVE_PERSONAL = "sensitive_personal"

    @property
    def rank(self) -> int:
        return _CLASS_RANK[self]


_CLASS_RANK = {DataClass.PUBLIC: 0, DataClass.INTERNAL: 1,
               DataClass.CONFIDENTIAL: 2, DataClass.SENSITIVE_PERSONAL: 3}

# Design values in days; uncalibrated, not legal advice.  None = no expiry.
DEFAULT_RETENTION_DAYS: dict[DataClass, Optional[float]] = {
    DataClass.PUBLIC: None,
    DataClass.INTERNAL: 1095.0,          # ~3 years
    DataClass.CONFIDENTIAL: 365.0,
    DataClass.SENSITIVE_PERSONAL: 365.0,
}

_IDENTIFYING_FIELDS = frozenset({
    "name", "full_name", "real_name", "email", "phone", "address",
    "national_id", "passport", "date_of_birth", "ip_address",
    "identity_document", "biometric",
})
_SECRET_FIELDS = frozenset({"key", "secret", "password", "token",
                            "private_key", "credential"})


def classify(content: Mapping[str, Any],
             declared: Optional[DataClass] = None) -> DataClass:
    """Decision table for the four classes (proposal 9.3).

    Identifying fields -> SENSITIVE_PERSONAL; secrets/keys ->
    CONFIDENTIAL; otherwise the declared class, defaulting to INTERNAL
    (never PUBLIC by default).  Declaring below the detected floor is
    refused by raising the class to the floor, not by trusting the label.
    """
    keys = {str(k).lower() for k in content}
    floor = DataClass.PUBLIC
    if keys & _SECRET_FIELDS:
        floor = DataClass.CONFIDENTIAL
    if keys & _IDENTIFYING_FIELDS:
        floor = DataClass.SENSITIVE_PERSONAL
    if declared is None:
        detected = floor if floor.rank > DataClass.INTERNAL.rank else DataClass.INTERNAL
        return detected
    return declared if declared.rank >= floor.rank else floor


class Role(str, Enum):
    ADMIN = "admin"
    HUMAN_REVIEWER = "human_reviewer"
    AI_PARTICIPANT = "ai_participant"
    AUDITOR = "auditor"
    EXTERNAL_RESEARCHER = "external_researcher"
    READ_ONLY = "read_only"


# Least-privilege read matrix for record *content*.  Auditors verify
# commitments and the ledger; they do not read confidential/sensitive
# content.  A data subject may always read their own record.
_READ_MATRIX: dict[DataClass, frozenset[Role]] = {
    DataClass.PUBLIC: frozenset(Role),
    DataClass.INTERNAL: frozenset({Role.ADMIN, Role.HUMAN_REVIEWER,
                                   Role.AI_PARTICIPANT, Role.AUDITOR}),
    DataClass.CONFIDENTIAL: frozenset({Role.ADMIN}),
    DataClass.SENSITIVE_PERSONAL: frozenset({Role.ADMIN, Role.HUMAN_REVIEWER}),
}
_WRITE_ROLES = frozenset({Role.ADMIN, Role.HUMAN_REVIEWER, Role.AI_PARTICIPANT})


@dataclass(frozen=True)
class Subject:
    """Anonymous-code actor.  ``subject_id`` links a person/AI to records
    about them (data-subject rights); it is not a real name."""

    alias: str
    role: Role
    subject_id: Optional[str] = None


@dataclass
class Record:
    record_id: str
    data_class: DataClass
    subject_id: Optional[str]
    commitment: str                 # salted hash; safe for the audit layer
    created_at: float
    supersedes: Optional[str] = None
    superseded_by: Optional[str] = None
    legal_hold: bool = False
    deleted: bool = False


@dataclass(frozen=True)
class AuditEntry:
    seq: int
    event: str
    detail: Mapping[str, Any]
    prev_hash: str
    entry_hash: str
    timestamp: float


def verify_audit_chain(entries: Sequence[AuditEntry]) -> bool:
    prev = GENESIS_HASH
    for i, e in enumerate(entries):
        if e.seq != i or e.prev_hash != prev:
            return False
        expect = _hash({"seq": e.seq, "event": e.event,
                        "detail": dict(e.detail), "prev": e.prev_hash,
                        "ts": e.timestamp})
        if expect != e.entry_hash:
            return False
        prev = e.entry_hash
    return True


@dataclass
class DeletionRequest:
    request_id: str
    record_ids: tuple[str, ...]
    requested_by: str
    identity_verified: bool = False
    scope_confirmed: bool = False
    status: str = "pending"   # pending|executed|blocked_legal_hold|rejected
    locations_cleared: tuple[str, ...] = ()


_SENSITIVE_PATTERNS = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[redacted-email]"),
    (re.compile(r"\b(?:\+?\d[\s-]?){8,15}\d\b"), "[redacted-phone]"),
    (re.compile(r"\b[A-Z][12]\d{8}\b"), "[redacted-id]"),   # TW-id-like shape
]


def redact_text(text: str) -> str:
    """Mask obvious sensitive patterns before public export.

    Pattern masking is a safety net, not a guarantee; exports still
    require human spot-checks (proposal 9.3).
    """
    for pattern, replacement in _SENSITIVE_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


# Cipher interface: (plaintext_bytes) -> stored_bytes and inverse.
Cipher = Callable[[bytes], bytes]


class PrivacyStore:
    """Raw store + separate audit ledger, in one reference object.

    The two stores are distinct attributes with distinct access paths:
    ``public_view()`` and ``audit_ledger`` never expose raw content.
    """

    def __init__(self, *, clock: Callable[[], float] = time.time,
                 retention_days: Optional[Mapping[DataClass, Optional[float]]] = None,
                 encrypt: Optional[Cipher] = None,
                 decrypt: Optional[Cipher] = None,
                 production: bool = False) -> None:
        if production and encrypt is None:
            raise ValueError('production mode requires encryption; identity cipher forbidden')
        self._clock = clock
        self.retention_days = dict(retention_days or DEFAULT_RETENTION_DAYS)
        self.encryption_enabled = encrypt is not None
        self._encrypt: Cipher = encrypt or (lambda b: b)
        self._decrypt: Cipher = decrypt or (lambda b: b)
        self._records: dict[str, Record] = {}
        self._raw: dict[str, bytes] = {}        # record_id -> stored bytes
        self._salts: dict[str, str] = {}        # raw side only; deleted with raw
        self._cache: dict[str, Any] = {}
        self._exports: dict[str, Any] = {}
        self._backups: list[dict[str, Any]] = []
        self._audit: list[AuditEntry] = []
        self._deletions: dict[str, DeletionRequest] = {}
        self._counter = 0

    # -- audit -------------------------------------------------------------
    def _log(self, event: str, detail: Mapping[str, Any]) -> AuditEntry:
        prev = self._audit[-1].entry_hash if self._audit else GENESIS_HASH
        ts = self._clock()
        seq = len(self._audit)
        entry = AuditEntry(seq, event, dict(detail), prev,
                           _hash({"seq": seq, "event": event,
                                  "detail": dict(detail), "prev": prev,
                                  "ts": ts}), ts)
        self._audit.append(entry)
        return entry

    @property
    def audit_ledger(self) -> tuple[AuditEntry, ...]:
        return tuple(self._audit)

    def _deny(self, actor: Subject, action: str, record_id: str) -> AccessDenied:
        self._log("access_denied", {"actor": actor.alias, "role": actor.role.value,
                                    "action": action, "record_id": record_id})
        return AccessDenied(f"{actor.alias} ({actor.role.value}) may not "
                            f"{action} record {record_id}")

    # -- write / read --------------------------------------------------------
    def put(self, content: Mapping[str, Any], *, actor: Subject,
            declared_class: Optional[DataClass] = None,
            subject_id: Optional[str] = None,
            supersedes: Optional[str] = None) -> Record:
        if actor.role not in _WRITE_ROLES:
            raise self._deny(actor, "write", "(new)")
        data_class = classify(content, declared_class)
        self._counter += 1
        record_id = f"REC-{self._counter:06d}"
        salt = secrets.token_hex(16)
        commitment = _hash({"salt": salt, "content": dict(content)})
        record = Record(record_id=record_id, data_class=data_class,
                        subject_id=subject_id, commitment=commitment,
                        created_at=self._clock(), supersedes=supersedes)
        self._records[record_id] = record
        self._salts[record_id] = salt
        self._raw[record_id] = self._encrypt(_canon(dict(content)).encode())
        if supersedes is not None:
            old = self._records.get(supersedes)
            if old is None:
                raise PrivacyError(f"supersedes unknown record {supersedes}")
            old.superseded_by = record_id
        # Audit layer: commitment + class only, never content.
        self._log("record_created",
                  {"record_id": record_id, "data_class": data_class.value,
                   "commitment": commitment, "by": actor.alias,
                   "supersedes": supersedes})
        return record

    def _can_read(self, actor: Subject, record: Record) -> bool:
        if record.subject_id is not None and actor.subject_id == record.subject_id:
            return True
        return actor.role in _READ_MATRIX[record.data_class]

    def get(self, record_id: str, *, actor: Subject,
            follow_supersedes: bool = True) -> dict[str, Any]:
        record = self._records.get(record_id)
        if record is None or record.deleted:
            raise PrivacyError(f"record {record_id} not available")
        if follow_supersedes:
            while record.superseded_by is not None:
                record = self._records[record.superseded_by]
                if record.deleted:
                    raise PrivacyError(f"record {record_id} not available")
        elif record.superseded_by is not None and actor.role is not Role.ADMIN:
            # Historical versions: higher privilege, and logged either way.
            raise self._deny(actor, "read_superseded", record_id)
        if not self._can_read(actor, record):
            raise self._deny(actor, "read", record.record_id)
        self._log("record_read", {"record_id": record.record_id,
                                  "data_class": record.data_class.value,
                                  "by": actor.alias,
                                  "historical": record.superseded_by is not None})
        content = json.loads(self._decrypt(self._raw[record.record_id]))
        self._cache[record.record_id] = content
        return content

    def correct(self, record_id: str, new_content: Mapping[str, Any], *,
                actor: Subject,
                declared_class: Optional[DataClass] = None) -> Record:
        """Correction = new version + supersedes edge; history untouched."""
        old = self._records.get(record_id)
        if old is None or old.deleted:
            raise PrivacyError(f"record {record_id} not available")
        if actor.role not in _WRITE_ROLES and actor.subject_id != old.subject_id:
            raise self._deny(actor, "correct", record_id)
        new = self.put(new_content, actor=actor if actor.role in _WRITE_ROLES
                       else Subject(actor.alias, Role.HUMAN_REVIEWER,
                                    actor.subject_id),
                       declared_class=declared_class,
                       subject_id=old.subject_id, supersedes=record_id)
        self._log("record_corrected", {"old_record_id": record_id,
                                       "new_record_id": new.record_id,
                                       "by": actor.alias})
        return new

    def dependents(self, record_id: str) -> list[str]:
        """Records that supersede (depend on) the given record, newest last."""
        chain, current = [], self._records.get(record_id)
        while current is not None and current.superseded_by is not None:
            chain.append(current.superseded_by)
            current = self._records.get(current.superseded_by)
        return chain

    # -- public layer ---------------------------------------------------------
    def public_view(self) -> list[dict[str, Any]]:
        """What the public may see: PUBLIC content (redacted) + commitments
        and tombstones for everything else.  Sensitive content never appears."""
        view = []
        for record in self._records.values():
            item: dict[str, Any] = {
                "record_id": record.record_id,
                "data_class": record.data_class.value,
                "commitment": record.commitment,
                "deleted": record.deleted,
                "superseded_by": record.superseded_by,
            }
            if record.data_class is DataClass.PUBLIC and not record.deleted:
                content = json.loads(self._decrypt(self._raw[record.record_id]))
                item["content"] = {k: (redact_text(v) if isinstance(v, str) else v)
                                   for k, v in content.items()}
            view.append(item)
        return view

    def verify_commitment(self, record_id: str) -> bool:
        """Tamper check: raw content still matches its commitment."""
        record = self._records.get(record_id)
        if record is None or record.deleted:
            return False
        content = json.loads(self._decrypt(self._raw[record.record_id]))
        return _hash({"salt": self._salts[record_id],
                      "content": content}) == record.commitment

    # -- roles ------------------------------------------------------------------
    def change_role(self, *, actor: Subject, target: Subject,
                    new_role: Role) -> Subject:
        if actor.role is not Role.ADMIN or actor.alias == target.alias:
            self._log("role_change_denied",
                      {"actor": actor.alias, "target": target.alias,
                       "new_role": new_role.value})
            raise AccessDenied("role changes require a different admin; "
                               "self-escalation is refused")
        self._log("role_changed", {"actor": actor.alias, "target": target.alias,
                                   "from": target.role.value,
                                   "to": new_role.value})
        return Subject(target.alias, new_role, target.subject_id)

    # -- retention ---------------------------------------------------------------
    def retention_due(self, *, now: Optional[float] = None) -> list[str]:
        now = self._clock() if now is None else now
        due = []
        for record in self._records.values():
            if record.deleted or record.legal_hold:
                continue
            days = self.retention_days.get(record.data_class)
            if days is not None and now - record.created_at > days * 86400:
                due.append(record.record_id)
        return due

    def set_legal_hold(self, record_id: str, *, actor: Subject,
                       hold: bool = True) -> None:
        if actor.role is not Role.ADMIN:
            raise self._deny(actor, "legal_hold", record_id)
        record = self._records[record_id]
        record.legal_hold = hold
        self._log("legal_hold_set" if hold else "legal_hold_released",
                  {"record_id": record_id, "by": actor.alias})

    # -- backups / exports (deletion must reach these too) -----------------------
    def backup(self) -> int:
        self._backups.append({"raw": dict(self._raw), "salts": dict(self._salts)})
        self._log("backup_created", {"backup_index": len(self._backups) - 1})
        return len(self._backups) - 1

    def restore_backup(self, index: int, *, actor: Subject) -> None:
        if actor.role is not Role.ADMIN:
            raise self._deny(actor, "restore_backup", str(index))
        snapshot = self._backups[index]
        self._raw = dict(snapshot["raw"])
        self._salts = dict(snapshot["salts"])
        # Deletion list is re-applied before reads reopen: no resurrection.
        for record in self._records.values():
            if record.deleted:
                self._raw.pop(record.record_id, None)
                self._salts.pop(record.record_id, None)
        self._cache.clear()
        self._log("backup_restored", {"backup_index": index, "by": actor.alias,
                                      "deletions_reapplied": True})

    def export_record(self, record_id: str, *, actor: Subject) -> str:
        content = self.get(record_id, actor=actor)
        export_id = f"EXP-{len(self._exports) + 1}"
        self._exports[export_id] = {"record_id": record_id, "content": content}
        self._log("record_exported", {"record_id": record_id,
                                      "export_id": export_id, "by": actor.alias})
        return export_id

    # -- deletion procedure ---------------------------------------------------------
    def request_deletion(self, record_ids: Sequence[str], *, actor: Subject,
                         identity_verified: bool,
                         scope_confirmed: bool) -> DeletionRequest:
        """Steps 1-2 of the procedure: verify identity, confirm scope.

        Only the data subject or an admin may request; both checks must
        pass before execution is possible.
        """
        for record_id in record_ids:
            record = self._records.get(record_id)
            if record is None:
                raise PrivacyError(f"unknown record {record_id}")
            is_subject = (record.subject_id is not None
                          and actor.subject_id == record.subject_id)
            if not is_subject and actor.role is not Role.ADMIN:
                raise self._deny(actor, "request_deletion", record_id)
        self._counter += 1
        request = DeletionRequest(
            request_id=f"DEL-{self._counter:06d}",
            record_ids=tuple(record_ids), requested_by=actor.alias,
            identity_verified=identity_verified, scope_confirmed=scope_confirmed)
        self._deletions[request.request_id] = request
        self._log("deletion_requested",
                  {"request_id": request.request_id,
                   "record_ids": list(record_ids), "by": actor.alias,
                   "identity_verified": identity_verified,
                   "scope_confirmed": scope_confirmed})
        return request

    def execute_deletion(self, request_id: str, *, actor: Subject) -> DeletionRequest:
        """Step 3: erase everywhere; leave only a tombstone commitment."""
        request = self._deletions.get(request_id)
        if request is None:
            raise PrivacyError(f"unknown deletion request {request_id}")
        if actor.role is not Role.ADMIN:
            raise self._deny(actor, "execute_deletion", request_id)
        if not (request.identity_verified and request.scope_confirmed):
            request.status = "rejected"
            self._log("deletion_rejected",
                      {"request_id": request_id,
                       "reason": "identity/scope check incomplete"})
            raise PrivacyError("deletion requires identity verification "
                               "and scope confirmation first")
        held = [rid for rid in request.record_ids
                if self._records[rid].legal_hold]
        if held:
            request.status = "blocked_legal_hold"
            self._log("deletion_blocked_legal_hold",
                      {"request_id": request_id, "record_ids": held})
            return request
        cleared = ["primary", "cache", "exports", "backups"]
        for record_id in request.record_ids:
            record = self._records[record_id]
            self._raw.pop(record_id, None)
            self._salts.pop(record_id, None)     # commitment becomes one-way
            self._cache.pop(record_id, None)
            for export_id in [e for e, v in self._exports.items()
                              if v["record_id"] == record_id]:
                del self._exports[export_id]
            for snapshot in self._backups:
                snapshot["raw"].pop(record_id, None)
                snapshot["salts"].pop(record_id, None)
            record.deleted = True
            # Tombstone: existed + deleted per procedure; no content.
            self._log("record_deleted_tombstone",
                      {"record_id": record_id,
                       "data_class": record.data_class.value,
                       "commitment": record.commitment,
                       "request_id": request_id,
                       "locations_cleared": cleared})
        request.status = "executed"
        request.locations_cleared = tuple(cleared)
        return request

    def is_deleted(self, record_id: str) -> bool:
        record = self._records.get(record_id)
        return bool(record and record.deleted)

    def record_meta(self, record_id: str) -> Optional[Record]:
        return self._records.get(record_id)
