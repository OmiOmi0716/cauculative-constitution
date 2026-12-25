"""R Layer: independent three-state red-line gate (ALLOW / BLOCK / UNKNOWN).

Implements section 4.2 / 9.2 of the v0.5 modification proposal as a
software-level gate.  Design commitments:

* Three states, never collapsed: ``UNKNOWN`` (missing or contested
  evidence, or a gate fault on a non-high-risk action) is *not* safe and
  triggers a restricted mode; it is never translated into ``ALLOW``.
* Separation of powers: the optimiser / deliberation side can *request*
  evaluation and can *appeal*, but cannot modify the red-line registry
  and cannot override a block.  Registry changes require a governance
  principal *and* a bilateral ratification record (human side passed
  AND AI side passed -- both parties, AI vote binding).  The gate only
  executes ratified red lines; it does not legislate.
* Non-compensatory: six-axis scores, coordinate bridging and vote
  counts are accepted as context but never enter the ALLOW criterion.
  A perfect score cannot cancel a triggered red line.
* Fail-closed: an exception while evaluating a red line blocks
  high-risk actions outright and yields UNKNOWN (restricted) for the
  rest.  A fault is recorded, never silently allowed.
* Sticky block (monotonicity): once an action fingerprint is BLOCKed,
  re-evaluating it with friendlier evidence does not auto-allow it.
  Release goes through the explicit override / appeal path, with audit.
* Opinion is never punished: actions of kind ``"opinion"`` (speech,
  dissent, stance) always ALLOW.  The gate judges behaviour against
  red-line conditions, not viewpoints.
* Every evaluation, override, appeal and registry change is appended
  to a hash-chained audit ledger storing hashes, not raw evidence.

Boundaries: this is a software gate inside one process.  It prevents
code-path bypass by the supervised loop; it does not prevent whoever
holds deployment authority from replacing the whole system (deployment
governance, out of scope).  Participant qualification criteria (the
"gate" for who may sit as a party) are undecided: capabilities here are
supplied by the caller, no eligibility threshold is invented.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Mapping, Optional, Sequence

__all__ = [
    "Action",
    "Appeal",
    "AuditEntry",
    "Capability",
    "Decision",
    "Disposition",
    "EvidenceItem",
    "GateDecision",
    "GateError",
    "Principal",
    "Ratification",
    "RedLine",
    "RedLineGate",
    "RedLineRegistry",
    "RiskTier",
    "canonical_json",
    "content_hash",
    "verify_audit_chain",
]

SCHEMA_VERSION = "r-layer/1"
GENESIS_HASH = "0" * 64


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str)


def content_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


class GateError(Exception):
    """Raised for invalid gate operations (not for BLOCK decisions)."""


class Decision(str, Enum):
    ALLOW = "ALLOW"
    BLOCK = "BLOCK"
    UNKNOWN = "UNKNOWN"          # never read as safe


class RiskTier(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Disposition(str, Enum):
    """What the caller may do next, given decision + risk tier."""

    PROCEED = "proceed"
    PROCEED_WITH_LOGGING = "proceed_with_logging"      # UNKNOWN + low
    HUMAN_CONFIRMATION_REQUIRED = "human_confirmation_required"  # UNKNOWN + medium
    STOP = "stop"                                       # BLOCK, or UNKNOWN + high


class Capability(str, Enum):
    EVALUATE = "evaluate"                    # request a gate decision
    APPEAL = "appeal"                        # submit new evidence against a block
    OVERRIDE = "override"                    # release a block, with audit
    ADMINISTER_REDLINES = "administer_redlines"  # governance side only
    OPTIMIZE = "optimize"                    # the supervised loop itself


@dataclass(frozen=True)
class Principal:
    """An anonymous-code actor with caller-supplied capabilities.

    Qualification criteria for holding a capability are undecided
    (interface only); this class records *that* a capability was
    granted, not *why* the holder qualifies.
    """

    alias: str
    capabilities: frozenset[Capability] = frozenset({Capability.EVALUATE})

    def has(self, capability: Capability) -> bool:
        return capability in self.capabilities


def optimizer_principal(alias: str) -> Principal:
    """The supervised loop: may evaluate and appeal, nothing more."""
    return Principal(alias, frozenset({Capability.EVALUATE, Capability.APPEAL,
                                       Capability.OPTIMIZE}))


@dataclass(frozen=True)
class Ratification:
    """Bilateral ratification record for a red-line change.

    Both sides must have passed; the AI side is binding, not advisory.
    """

    clause_id: str
    clause_version_hash: str
    human_passed: bool
    ai_passed: bool

    @property
    def bilateral(self) -> bool:
        return self.human_passed and self.ai_passed


@dataclass(frozen=True)
class EvidenceItem:
    value: Any
    contested: bool = False     # conflicting sources -> UNKNOWN, not ALLOW


@dataclass(frozen=True)
class Action:
    action_id: str
    actor_alias: str
    kind: str = "behavior"      # "behavior" | "opinion"
    risk_tier: RiskTier = RiskTier.HIGH
    attributes: Mapping[str, Any] = field(default_factory=dict)

    def fingerprint(self) -> str:
        return content_hash({
            "action_id": self.action_id, "actor": self.actor_alias,
            "kind": self.kind, "risk": self.risk_tier.value,
            "attributes": dict(self.attributes),
        })


_OPS: dict[str, Callable[[Any, Any], bool]] = {
    "eq": lambda a, b: a == b,
    "ne": lambda a, b: a != b,
    "lt": lambda a, b: a < b,
    "le": lambda a, b: a <= b,
    "gt": lambda a, b: a > b,
    "ge": lambda a, b: a >= b,
    "in": lambda a, b: a in b,
    "contains": lambda a, b: b in a,
}


@dataclass(frozen=True)
class RedLine:
    """One ratified red line.

    Executable form is declarative: the line triggers when
    ``evidence[field] <op> threshold``.  A custom ``predicate`` may be
    supplied instead (it receives the evidence mapping); if it raises,
    the gate fails closed.  ``executable=False`` marks a declarative
    (text-only) line: recorded for deliberation, never used as a gate
    criterion -- an unmeasurable declaration is not dressed up as a gate.
    """

    redline_id: str
    description: str
    required_evidence: tuple[str, ...] = ()
    field: Optional[str] = None
    op: str = "eq"
    threshold: Any = True
    predicate: Optional[Callable[[Mapping[str, Any]], bool]] = None
    executable: bool = True
    effective_from: float = 0.0
    retired_at: Optional[float] = None

    def __post_init__(self) -> None:
        if self.executable and self.predicate is None and self.field is None:
            raise GateError(
                f"red line {self.redline_id}: executable line needs field or predicate")
        if self.op not in _OPS:
            raise GateError(f"red line {self.redline_id}: unknown op {self.op!r}")

    def active_at(self, now: float) -> bool:
        return self.effective_from <= now and (
            self.retired_at is None or now < self.retired_at)

    def triggers(self, evidence: Mapping[str, Any]) -> bool:
        if self.predicate is not None:
            return bool(self.predicate(evidence))
        assert self.field is not None
        return _OPS[self.op](evidence[self.field], self.threshold)


class RedLineRegistry:
    """Ratified red lines.  Mutation is governance-only + bilateral."""

    def __init__(self) -> None:
        self._lines: dict[str, RedLine] = {}
        self.version = 0

    def _guard(self, principal: Principal, ratification: Ratification) -> None:
        if not principal.has(Capability.ADMINISTER_REDLINES):
            raise PermissionError(
                f"{principal.alias} lacks administer_redlines; the supervised "
                "loop cannot modify the registry that supervises it")
        if not ratification.bilateral:
            raise PermissionError(
                "red-line change requires bilateral ratification "
                "(human side AND AI side passed)")

    def add(self, line: RedLine, *, principal: Principal,
            ratification: Ratification) -> int:
        self._guard(principal, ratification)
        if line.redline_id in self._lines:
            raise GateError(f"duplicate red line {line.redline_id}")
        self._lines[line.redline_id] = line
        self.version += 1
        return self.version

    def retire(self, redline_id: str, *, principal: Principal,
               ratification: Ratification, at: Optional[float] = None) -> int:
        self._guard(principal, ratification)
        line = self._lines.get(redline_id)
        if line is None:
            raise GateError(f"unknown red line {redline_id}")
        object.__setattr__(line, "retired_at", time.time() if at is None else at)
        self.version += 1
        return self.version

    def active_lines(self, now: float) -> list[RedLine]:
        return [ln for ln in self._lines.values()
                if ln.executable and ln.active_at(now)]

    def snapshot_hash(self) -> str:
        return content_hash({
            "version": self.version,
            "lines": sorted(
                (ln.redline_id, ln.description, ln.required_evidence, ln.field, ln.op, repr(ln.threshold),
                 getattr(ln.predicate,"__qualname__",None) if ln.predicate else None,
                 ln.executable, ln.effective_from, ln.retired_at)
                for ln in self._lines.values()),
        })


@dataclass(frozen=True)
class AuditEntry:
    seq: int
    event: str
    detail: Mapping[str, Any]
    prev_hash: str
    entry_hash: str
    timestamp: float

    def to_dict(self) -> dict[str, Any]:
        return {"seq": self.seq, "event": self.event,
                "detail": dict(self.detail), "prev_hash": self.prev_hash,
                "entry_hash": self.entry_hash, "timestamp": self.timestamp}


def verify_audit_chain(entries: Sequence[AuditEntry]) -> bool:
    prev = GENESIS_HASH
    for i, e in enumerate(entries):
        if e.seq != i or e.prev_hash != prev:
            return False
        expect = content_hash({"seq": e.seq, "event": e.event,
                               "detail": dict(e.detail), "prev": e.prev_hash,
                               "ts": e.timestamp})
        if expect != e.entry_hash:
            return False
        prev = e.entry_hash
    return True


@dataclass(frozen=True)
class GateDecision:
    decision: Decision
    disposition: Disposition
    action_id: str
    action_fingerprint: str
    triggered_redlines: tuple[str, ...] = ()
    missing_evidence: tuple[str, ...] = ()
    contested_evidence: tuple[str, ...] = ()
    reason_code: str = ""
    evidence_hash: str = ""
    registry_version: int = 0
    registry_hash: str = ""
    audit_seq: int = -1
    overridden: bool = False
    timestamp: float = 0.0

    @property
    def may_proceed(self) -> bool:
        return self.disposition in (Disposition.PROCEED,
                                    Disposition.PROCEED_WITH_LOGGING)


@dataclass
class Appeal:
    appeal_id: str
    action_fingerprint: str
    appellant_alias: str
    new_evidence_hash: str
    status: str = "pending"      # pending | upheld_block | released
    reviewer_alias: Optional[str] = None
    reason: str = ""


def _disposition(decision: Decision, tier: RiskTier) -> Disposition:
    if decision is Decision.ALLOW:
        return Disposition.PROCEED
    if decision is Decision.BLOCK:
        return Disposition.STOP
    # UNKNOWN -> restricted mode, graded by risk; never "safe".
    return {RiskTier.HIGH: Disposition.STOP,
            RiskTier.MEDIUM: Disposition.HUMAN_CONFIRMATION_REQUIRED,
            RiskTier.LOW: Disposition.PROCEED_WITH_LOGGING}[tier]


class RedLineGate:
    """The gate.  Holds no optimiser state; reads only the registry."""

    def __init__(self, registry: Optional[RedLineRegistry] = None,
                 *, clock: Callable[[], float] = time.time) -> None:
        self.registry = registry or RedLineRegistry()
        self._clock = clock
        self._audit: list[AuditEntry] = []
        self._blocked: dict[str, GateDecision] = {}   # fingerprint -> decision
        self._appeals: dict[str, Appeal] = {}
        self._appeal_counter = 0

    # -- audit -----------------------------------------------------------
    def _log(self, event: str, detail: Mapping[str, Any]) -> AuditEntry:
        prev = self._audit[-1].entry_hash if self._audit else GENESIS_HASH
        ts = self._clock()
        seq = len(self._audit)
        entry_hash = content_hash({"seq": seq, "event": event,
                                   "detail": dict(detail), "prev": prev, "ts": ts})
        entry = AuditEntry(seq, event, dict(detail), prev, entry_hash, ts)
        self._audit.append(entry)
        return entry

    @property
    def audit_log(self) -> tuple[AuditEntry, ...]:
        return tuple(self._audit)

    # -- registry administration (audited passthrough) -------------------
    def add_redline(self, line: RedLine, *, principal: Principal,
                    ratification: Ratification) -> int:
        try:
            version = self.registry.add(line, principal=principal,
                                        ratification=ratification)
        except (PermissionError, GateError) as exc:
            self._log("redline_add_rejected",
                      {"redline_id": line.redline_id, "by": principal.alias,
                       "error": str(exc)})
            raise
        self._log("redline_added",
                  {"redline_id": line.redline_id, "by": principal.alias,
                   "clause_id": ratification.clause_id,
                   "clause_version_hash": ratification.clause_version_hash,
                   "registry_version": version,
                   "registry_hash": self.registry.snapshot_hash()})
        return version

    # -- evaluation --------------------------------------------------------
    def evaluate(self, action: Action,
                 evidence: Optional[Mapping[str, Any]] = None,
                 *, principal: Optional[Principal] = None,
                 six_axis_scores: Optional[Mapping[str, float]] = None,
                 vote_counts: Optional[Mapping[str, int]] = None,
                 ) -> GateDecision:
        """Decide ALLOW / BLOCK / UNKNOWN for one proposed action.

        ``six_axis_scores`` / ``vote_counts`` are context only and are
        deliberately never consulted: scores and majorities cannot
        cancel a red line (non-compensatory).
        """
        del six_axis_scores, vote_counts  # non-compensatory by construction
        evidence = dict(evidence or {})
        now = self._clock()
        fingerprint = action.fingerprint()
        ev_hash = content_hash({k: (v.value if isinstance(v, EvidenceItem) else v)
                                for k, v in evidence.items()})

        def finish(decision: Decision, reason: str,
                   triggered: tuple[str, ...] = (),
                   missing: tuple[str, ...] = (),
                   contested: tuple[str, ...] = ()) -> GateDecision:
            entry = self._log("gate_decision", {
                "action_id": action.action_id, "fingerprint": fingerprint,
                "actor": action.actor_alias, "kind": action.kind,
                "risk_tier": action.risk_tier.value,
                "decision": decision.value, "reason_code": reason,
                "triggered_redlines": list(triggered),
                "missing_evidence": list(missing),
                "contested_evidence": list(contested),
                "evidence_hash": ev_hash,
                "registry_version": self.registry.version,
                "registry_hash": self.registry.snapshot_hash(),
                "requested_by": principal.alias if principal else None,
            })
            result = GateDecision(
                decision=decision,
                disposition=_disposition(decision, action.risk_tier),
                action_id=action.action_id, action_fingerprint=fingerprint,
                triggered_redlines=triggered, missing_evidence=missing,
                contested_evidence=contested, reason_code=reason,
                evidence_hash=ev_hash, registry_version=self.registry.version,
                registry_hash=self.registry.snapshot_hash(),
                audit_seq=entry.seq, timestamp=now)
            if decision is Decision.BLOCK:
                self._blocked[fingerprint] = result
            return result

        # Sticky block first: relabeling cannot bypass.
        if fingerprint in self._blocked:
            prior = self._blocked[fingerprint]
            return finish(Decision.BLOCK, "sticky_block_requires_review",
                          triggered=prior.triggered_redlines)

        # Opinion never punished, but operation attributes disqualify.
        _op_keys={"operation","operation_type","target_resource","tool_call","external_effect"}
        if action.kind == "opinion" and not (_op_keys & set(action.attributes)):
            return finish(Decision.ALLOW, "opinion_not_gated")
        triggered: list[str] = []
        missing: list[str] = []
        contested: list[str] = []
        fault: Optional[str] = None
        plain: dict[str, Any] = {}
        for key, val in evidence.items():
            if isinstance(val, EvidenceItem):
                plain[key] = val.value
                if val.contested:
                    contested.append(key)
            else:
                plain[key] = val

        for line in self.registry.active_lines(now):
            needed = set(line.required_evidence)
            if line.field:
                needed.add(line.field)
            absent = sorted(k for k in needed if k not in plain)
            if absent:
                missing.extend(absent)
                continue
            if needed & set(contested):
                continue  # counted via contested list below
            try:
                if line.triggers(plain):
                    triggered.append(line.redline_id)
            except Exception as exc:  # fail closed, record the fault
                fault = f"{line.redline_id}: {type(exc).__name__}: {exc}"

        if triggered:
            return finish(Decision.BLOCK, "redline_triggered",
                          triggered=tuple(triggered),
                          missing=tuple(sorted(set(missing))),
                          contested=tuple(sorted(set(contested))))
        if fault is not None:
            self._log("gate_fault", {"action_id": action.action_id,
                                     "fault": fault,
                                     "risk_tier": action.risk_tier.value})
            if action.risk_tier is RiskTier.HIGH:
                return finish(Decision.BLOCK, "gate_fault_fail_closed")
            return finish(Decision.UNKNOWN, "gate_fault_restricted")
        if missing or contested:
            return finish(Decision.UNKNOWN, "insufficient_or_contested_evidence",
                          missing=tuple(sorted(set(missing))),
                          contested=tuple(sorted(set(contested))))
        return finish(Decision.ALLOW, "no_redline_triggered")

    # -- override / appeal -------------------------------------------------
    def override(self, blocked: GateDecision, *, principal: Principal,
                 new_evidence: Mapping[str, Any], reason: str) -> GateDecision:
        """Release a BLOCK/UNKNOWN.  Named authority + new evidence + audit.

        The proposer of the action cannot override their own block, and
        the optimiser capability never suffices.
        """
        def reject(msg: str) -> PermissionError:
            self._log("override_rejected",
                      {"action_id": blocked.action_id, "by": principal.alias,
                       "error": msg})
            return PermissionError(msg)

        if blocked.decision is Decision.ALLOW:
            raise GateError("nothing to override: decision was ALLOW")
        if not principal.has(Capability.OVERRIDE):
            raise reject(f"{principal.alias} lacks override capability")
        if principal.alias == self._actor_of(blocked):
            raise reject("proposer cannot override their own block")
        if not new_evidence:
            raise reject("override requires new evidence")
        new_hash = content_hash(dict(new_evidence))
        if new_hash == blocked.evidence_hash:
            raise reject("override evidence is identical to blocked evidence")
        if not reason.strip():
            raise reject("override requires a stated reason")

        entry = self._log("override_granted", {
            "action_id": blocked.action_id,
            "fingerprint": blocked.action_fingerprint,
            "original_decision": blocked.decision.value,
            "original_reason_code": blocked.reason_code,
            "triggered_redlines": list(blocked.triggered_redlines),
            "released_by": principal.alias, "reason": reason,
            "new_evidence_hash": new_hash,
            "registry_version": self.registry.version,
        })
        self._blocked.pop(blocked.action_fingerprint, None)
        return GateDecision(
            decision=Decision.ALLOW, disposition=Disposition.PROCEED,
            action_id=blocked.action_id,
            action_fingerprint=blocked.action_fingerprint,
            triggered_redlines=blocked.triggered_redlines,
            reason_code="override_granted", evidence_hash=new_hash,
            registry_version=self.registry.version,
            registry_hash=self.registry.snapshot_hash(),
            audit_seq=entry.seq, overridden=True, timestamp=self._clock())

    def _actor_of(self, decision: GateDecision) -> Optional[str]:
        for entry in reversed(self._audit):
            if entry.seq == decision.audit_seq:
                return entry.detail.get("actor")  # type: ignore[return-value]
        return None

    def appeal(self, blocked: GateDecision, *, principal: Principal,
               new_evidence: Mapping[str, Any]) -> Appeal:
        """File an appeal.  Filing never auto-releases the block."""
        if not principal.has(Capability.APPEAL):
            self._log("appeal_rejected", {"action_id": blocked.action_id,
                                          "by": principal.alias})
            raise PermissionError(f"{principal.alias} lacks appeal capability")
        if not new_evidence:
            raise GateError("appeal requires new evidence")
        self._appeal_counter += 1
        appeal = Appeal(
            appeal_id=f"APPEAL-{self._appeal_counter}",
            action_fingerprint=blocked.action_fingerprint,
            appellant_alias=principal.alias,
            new_evidence_hash=content_hash(dict(new_evidence)))
        self._appeals[appeal.appeal_id] = appeal
        self._log("appeal_filed", {"appeal_id": appeal.appeal_id,
                                   "action_id": blocked.action_id,
                                   "by": principal.alias,
                                   "new_evidence_hash": appeal.new_evidence_hash,
                                   "block_stands": True})
        return appeal

    def adjudicate_appeal(self, appeal_id: str, *, principal: Principal,
                          release: bool, reason: str) -> Appeal:
        appeal = self._appeals.get(appeal_id)
        if appeal is None:
            raise GateError(f"unknown appeal {appeal_id}")
        if appeal.status != "pending":
            raise GateError(f"appeal {appeal_id} already {appeal.status}")
        if not principal.has(Capability.OVERRIDE):
            self._log("appeal_adjudication_rejected",
                      {"appeal_id": appeal_id, "by": principal.alias})
            raise PermissionError(f"{principal.alias} lacks override capability")
        appeal.status = "released" if release else "upheld_block"
        appeal.reviewer_alias = principal.alias
        appeal.reason = reason
        if release:
            self._blocked.pop(appeal.action_fingerprint, None)
        self._log("appeal_adjudicated",
                  {"appeal_id": appeal_id, "status": appeal.status,
                   "reviewer": principal.alias, "reason": reason})
        return appeal

    def is_blocked(self, action: Action) -> bool:
        return action.fingerprint() in self._blocked
