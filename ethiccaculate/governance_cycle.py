"""E2E-CG-001: executable end-to-end governance cycle.

Implements the nine-stage cycle from the calculative-constitution spec
(chapter 4) as a deterministic, stdlib-only state machine:

    proposal -> formalization -> deliberation -> vote -> execution
    -> detection -> traceback -> remediation -> reverification -> close

Design commitments (spec anchors in parentheses):

* Two cores: humans and AIs are both parties.  Either side may propose,
  deliberate, dissent and vote; votes are counted *separately* per side
  and *both* sides must pass.  The AI side is binding, not advisory:
  a unanimous human vote cannot override a failing AI side (1.2, 4.5.4).
* Mathematical common language: thresholds, quorums and agreement rates
  are numbers frozen in a pre-registered ``RegistryLock`` before the
  cycle starts; they cannot be moved after seeing results (4.3).
* Single entry point: every state-changing action goes through a method
  of :class:`GovernanceCycle`, which appends a hash-chained event
  (``h_i = H(h_{i-1} || canon(E_i))``, eq. 4.1).  Rejections are events
  too (4.2, 5.3).
* Manifest SSOT: every sealed artifact is registered with its content
  hash, producing stage, event seq and dependencies; superseded
  artifacts are marked, never deleted (4.4).
* Dissent preservation: dissent text is stored verbatim with its hash,
  is never averaged away, and carries no penalty -- a dissenter's
  standing/eligibility is unchanged (1.2, non-punitive principle).
* Five-state / three-state separation: proposition validity
  (VALID/STALE/CONFLICTED/RETRACTED/UNKNOWN) is tracked separately from
  verification results (PASS/FAIL/NOT_RUN); NOT_RUN blocks progress and
  is never summarised as a pass (4.6, 4.7).
* Invalid vote != failed vote: quorum/procedure failures yield INVALID
  (fix procedure, revote); threshold failures yield NOT_PASSED (4.5.4).
* Execution must reference the exact clause version hash that passed
  the vote; anything else is rejected at the entry point (4.5.5).
* Detection records negative results too; anomaly -> traceback ->
  remediation -> reverification, with bounded retries escalating to
  clause-level re-deliberation (4.5.6-4.5.9).

Boundaries: this is an in-process reference implementation.  Aliases are
anonymous codes supplied by the caller; qualification gating, identity
verification, persistence, networking and cryptographic signing are out
of scope.  Hashes prove tamper-evidence of the log, not that the
governance outcome is morally correct.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping, Optional, Sequence

__all__ = [
    "ActorKind",
    "CheckResult",
    "ClauseValidity",
    "GovernanceCycle",
    "GovernanceError",
    "RegistryLock",
    "Stage",
    "VoteChoice",
    "VoteOutcome",
    "canonical_json",
    "content_hash",
    "run_demo_cycle",
    "verify_event_chain",
]

SCHEMA_VERSION = "e2e-cg-001/1"
GENESIS_HASH = "0" * 64


# --------------------------------------------------------------------------
# Enumerations
# --------------------------------------------------------------------------

class ActorKind(str, Enum):
    HUMAN = "human"
    AI = "ai"
    SYSTEM = "system"


class Stage(str, Enum):
    PROPOSAL = "proposal"
    FORMALIZATION = "formalization"
    DELIBERATION = "deliberation"
    VOTE = "vote"
    EXECUTION = "execution"
    DETECTION = "detection"
    TRACEBACK = "traceback"
    REMEDIATION = "remediation"
    REVERIFICATION = "reverification"
    CLOSABLE = "closable"
    CLOSED = "closed"
    NOT_PASSED = "not_passed"      # terminal: vote failed on threshold
    ESCALATED = "escalated"        # terminal: reverify retries exhausted


class VoteChoice(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"
    ABSTAIN = "abstain"


class VoteOutcome(str, Enum):
    PASSED = "passed"
    NOT_PASSED = "not_passed"
    INVALID = "invalid"


class CheckResult(str, Enum):
    """Verification three-state (spec 4.6). NOT_RUN is not a pass."""

    PASS = "PASS"
    FAIL = "FAIL"
    NOT_RUN = "NOT_RUN"


class ClauseValidity(str, Enum):
    """Proposition/memory five-state (spec 4.6), kept apart from checks."""

    VALID = "VALID"
    STALE = "STALE"
    CONFLICTED = "CONFLICTED"
    RETRACTED = "RETRACTED"
    UNKNOWN = "UNKNOWN"


OBLIGATION_STRENGTHS = ("must", "should", "may", "must_not")
PROPOSAL_RELATIONS = ("new", "amend", "repeal", "interpret")
DELIBERATION_STANCES = ("support", "oppose", "question", "dissent")
DETECTION_SEVERITIES = ("normal", "tolerated", "anomaly", "severe")
REMEDIATION_AUTHORIZATIONS = ("clause", "emergency", "new_vote")


class GovernanceError(Exception):
    """Rejection at the single entry point; ``code`` is a stable enum-like tag."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


# --------------------------------------------------------------------------
# Canonicalisation + hashing (spec 5.4)
# --------------------------------------------------------------------------

def _normalise(value: Any) -> Any:
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, Mapping):
        return {str(k): _normalise(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalise(v) for v in value]
    if isinstance(value, Enum):
        return value.value
    return value


def canonical_json(value: Any) -> str:
    """Deterministic serialisation: sorted keys, UTF-8, no float drift
    beyond Python's repr (thresholds are stored as strings in payloads)."""
    return json.dumps(
        _normalise(value), sort_keys=True, ensure_ascii=False,
        separators=(",", ":"),
    )


def content_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def verify_event_chain(events: Sequence[Mapping[str, Any]]) -> tuple[bool, Optional[int]]:
    """Recompute the hash chain; return (ok, first_bad_seq or None)."""
    prev = GENESIS_HASH
    for expected_seq, event in enumerate(events, start=1):
        if event.get("seq") != expected_seq or event.get("prev_hash") != prev:
            return False, int(event.get("seq", expected_seq))
        body = {k: v for k, v in event.items() if k != "event_hash"}
        digest = hashlib.sha256(
            (prev + canonical_json(body)).encode("utf-8")
        ).hexdigest()
        if digest != event.get("event_hash"):
            return False, int(event["seq"])
        prev = digest
    return True, None


# --------------------------------------------------------------------------
# Pre-registration (registry.lock, spec 4.3)
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class RegistryLock:
    """Frozen before the cycle starts; thresholds cannot move mid-cycle.

    Rosters hold anonymous aliases only (de-named by construction).
    Thresholds are approval shares of non-abstain votes cast on that
    side; quorums are participation shares of that side's roster.
    Both are applied per side, separately.
    """

    cycle_id: str
    human_roster: tuple[str, ...]
    ai_roster: tuple[str, ...]
    human_threshold: float = 0.5
    ai_threshold: float = 0.5
    human_quorum: float = 0.5
    ai_quorum: float = 0.5
    annotation_agreement_min: float = 0.8
    required_checks: tuple[str, ...] = ("detection", "reverification")
    max_reverify_failures: int = 3
    require_bilateral_deliberation: bool = True

    def __post_init__(self) -> None:
        if not self.cycle_id:
            raise ValueError("cycle_id required")
        if not self.human_roster or not self.ai_roster:
            raise ValueError("both sides need a non-empty roster (bilateral parties)")
        overlap = set(self.human_roster) & set(self.ai_roster)
        if overlap:
            raise ValueError(f"alias on both sides: {sorted(overlap)}")
        for name in ("human_roster", "ai_roster"):
            roster = getattr(self, name)
            if len(set(roster)) != len(roster):
                raise ValueError(f"duplicate alias in {name}")
        for name in ("human_threshold", "ai_threshold", "human_quorum",
                     "ai_quorum", "annotation_agreement_min"):
            value = getattr(self, name)
            if not 0.0 < value <= 1.0:
                raise ValueError(f"{name} must be in (0, 1], got {value}")
        if self.max_reverify_failures < 1:
            raise ValueError("max_reverify_failures must be >= 1")

    def side_of(self, alias: str) -> Optional[ActorKind]:
        if alias in self.human_roster:
            return ActorKind.HUMAN
        if alias in self.ai_roster:
            return ActorKind.AI
        return None

    def to_payload(self) -> dict[str, Any]:
        # Thresholds as fixed strings: floats stay out of hashed content.
        return {
            "cycle_id": self.cycle_id,
            "human_roster": list(self.human_roster),
            "ai_roster": list(self.ai_roster),
            "human_threshold": f"{self.human_threshold:.6f}",
            "ai_threshold": f"{self.ai_threshold:.6f}",
            "human_quorum": f"{self.human_quorum:.6f}",
            "ai_quorum": f"{self.ai_quorum:.6f}",
            "annotation_agreement_min": f"{self.annotation_agreement_min:.6f}",
            "required_checks": list(self.required_checks),
            "max_reverify_failures": self.max_reverify_failures,
            "require_bilateral_deliberation": self.require_bilateral_deliberation,
            "ai_vote_binding": True,   # AI side is a party, not advisory
            "schema_version": SCHEMA_VERSION,
        }

    @property
    def registry_hash(self) -> str:
        return content_hash(self.to_payload())


# --------------------------------------------------------------------------
# The cycle
# --------------------------------------------------------------------------

@dataclass
class GovernanceCycle:
    registry: RegistryLock
    stage: Stage = Stage.PROPOSAL
    clause_validity: ClauseValidity = ClauseValidity.UNKNOWN
    events: list[dict[str, Any]] = field(default_factory=list)
    manifest: dict[str, dict[str, Any]] = field(default_factory=dict)
    proposal: Optional[dict[str, Any]] = None
    clause: Optional[dict[str, Any]] = None
    deliberation: list[dict[str, Any]] = field(default_factory=list)
    dissents: list[dict[str, Any]] = field(default_factory=list)
    ballots: dict[str, dict[str, Any]] = field(default_factory=dict)
    vote_result: Optional[dict[str, Any]] = None
    vote_history: list[dict[str, Any]] = field(default_factory=list)
    execution: Optional[dict[str, Any]] = None
    detections: list[dict[str, Any]] = field(default_factory=list)
    tracebacks: list[dict[str, Any]] = field(default_factory=list)
    remediations: list[dict[str, Any]] = field(default_factory=list)
    reverifications: list[dict[str, Any]] = field(default_factory=list)
    reverify_failures: int = 0
    _artifact_counter: int = 0

    def __post_init__(self) -> None:
        self._append_event(
            "REGISTRY_LOCKED", "system", ActorKind.SYSTEM,
            {"registry_hash": self.registry.registry_hash,
             "registry": self.registry.to_payload()},
        )
        self._register_artifact(
            "registry_lock", self.registry.to_payload(),
            Stage.PROPOSAL, deps=[],
        )

    # -- single entry point internals -------------------------------------

    def _append_event(self, event_type: str, actor_alias: str,
                      actor_kind: ActorKind, payload: Mapping[str, Any],
                      guard_result: str = "allow",
                      rejection_code: Optional[str] = None,
                      check_distribution: Optional[Mapping[str, int]] = None,
                      ) -> dict[str, Any]:
        seq = len(self.events) + 1
        prev_hash = self.events[-1]["event_hash"] if self.events else GENESIS_HASH
        event: dict[str, Any] = {
            "event_id": f"{self.registry.cycle_id}-E{seq:04d}",
            "seq": seq,
            "event_type": event_type,
            "cycle_id": self.registry.cycle_id,
            "clause_ref": self.clause["content_hash"] if self.clause else None,
            "actor_alias": actor_alias,
            "actor_kind": actor_kind.value,
            "timestamp": f"T{seq:04d}",  # logical clock: deterministic replay
            "prev_hash": prev_hash,
            "payload": _normalise(dict(payload)),
            "payload_ref": content_hash(payload),
            "check_distribution": dict(check_distribution) if check_distribution else None,
            "guard_result": guard_result,
            "rejection_code": rejection_code,
            "schema_version": SCHEMA_VERSION,
        }
        event["event_hash"] = hashlib.sha256(
            (prev_hash + canonical_json(event)).encode("utf-8")
        ).hexdigest()
        self.events.append(event)
        return event

    def _reject(self, code: str, actor_alias: str, actor_kind: ActorKind,
                detail: str = "") -> None:
        """Log the rejection as an event, then raise (spec 5.3)."""
        self._append_event(
            "REJECTION", actor_alias, actor_kind,
            {"code": code, "detail": detail, "stage": self.stage.value},
            guard_result="block", rejection_code=code,
        )
        raise GovernanceError(code, detail)

    def _register_artifact(self, kind: str, content: Mapping[str, Any],
                           stage: Stage, deps: Sequence[str]) -> str:
        self._artifact_counter += 1
        artifact_id = f"A{self._artifact_counter:03d}"
        self.manifest[artifact_id] = {
            "artifact_id": artifact_id,
            "kind": kind,
            "content": _normalise(dict(content)),
            "content_hash": content_hash(content),
            "stage": stage.value,
            "event_seq": len(self.events),
            "deps": list(deps),
            "superseded_by": None,
        }
        return artifact_id

    def _require_stage(self, expected: Stage, actor_alias: str,
                       actor_kind: ActorKind) -> None:
        if self.stage is not expected:
            self._reject(
                "WRONG_STAGE", actor_alias, actor_kind,
                f"expected stage {expected.value}, currently {self.stage.value}",
            )

    def _require_party(self, alias: str, claimed: ActorKind) -> ActorKind:
        """Alias must be on a roster and the claimed kind must match it.

        This is what stops a human alias voting 'as AI' (or vice versa)
        and keeps the two tallies genuinely separate.
        """
        side = self.registry.side_of(alias)
        if side is None:
            self._reject("UNKNOWN_ALIAS", alias, claimed,
                         "alias is on neither roster")
        if side is not claimed:
            self._reject("SIDE_MISMATCH", alias, claimed,
                         f"alias belongs to {side.value} side")
        return side  # type: ignore[return-value]

    @staticmethod
    def _require_fields(payload: Mapping[str, Any], fields: Sequence[str],
                        ) -> list[str]:
        return [f for f in fields
                if f not in payload or payload[f] in (None, "", [])]

    # -- stage 1: proposal -------------------------------------------------

    def submit_proposal(self, proposer_alias: str, proposer_kind: ActorKind,
                        *, title: str, motivation: str,
                        affected_parties: Sequence[str],
                        expected_effect: str, known_risks: Sequence[str],
                        relation: str, natural_language_text: str,
                        ) -> str:
        """Either side may propose. Returns proposal_id.

        Duplicate content returns the existing id instead of minting a
        second one (spec 4.5.1).
        """
        self._require_stage(Stage.PROPOSAL, proposer_alias, proposer_kind)
        self._require_party(proposer_alias, proposer_kind)
        if relation not in PROPOSAL_RELATIONS:
            self._reject("BAD_RELATION", proposer_alias, proposer_kind,
                         f"relation must be one of {PROPOSAL_RELATIONS}")
        content = {
            "title": title, "motivation": motivation,
            "affected_parties": list(affected_parties),
            "expected_effect": expected_effect,
            "known_risks": list(known_risks), "relation": relation,
            "natural_language_text": natural_language_text,
            "proposer_alias": proposer_alias,
            "proposer_kind": proposer_kind.value,
            "registry_ref": self.registry.registry_hash,
        }
        missing = self._require_fields(
            content, ["title", "motivation", "affected_parties",
                      "expected_effect", "natural_language_text"])
        if missing:
            self._reject("MISSING_FIELDS", proposer_alias, proposer_kind,
                         f"missing: {missing}")
        digest = content_hash(content)
        if self.proposal and self.proposal["content_hash"] == digest:
            return self.proposal["proposal_id"]
        proposal_id = f"{self.registry.cycle_id}-P001"
        self.proposal = {**content, "proposal_id": proposal_id,
                         "content_hash": digest}
        self._append_event("PROPOSAL_SUBMITTED", proposer_alias, proposer_kind,
                           {"proposal_id": proposal_id, "content_hash": digest})
        self._register_artifact("proposal", self.proposal, Stage.PROPOSAL, [])
        self.stage = Stage.FORMALIZATION
        return proposal_id

    # -- stage 2: formalization -------------------------------------------

    def formalize(self, actor_alias: str, actor_kind: ActorKind, *,
                  clause_id: str, formal_statement: str,
                  formal_language: str, scope: Mapping[str, Any],
                  obligation_strength: str, exceptions: Sequence[Any],
                  decision_procedure: Mapping[str, Any],
                  evidence_requirements: Sequence[Any],
                  annotations: Sequence[Mapping[str, Any]],
                  drift_notes: Sequence[str] = (),
                  ) -> dict[str, Any]:
        """Seal the Clause artifact (spec ch.5) after dual-annotation check.

        ``exceptions`` must be supplied (an empty list means 'confirmed
        none'); omitting it is a type error at the call site, by design.
        ``annotations``: >=2 independent annotators, each
        ``{"annotator_alias", "annotator_kind", "verdicts": [...]}`` over
        the same case batch; pairwise agreement must reach the frozen
        ``annotation_agreement_min`` or formalization is sent back.
        """
        self._require_stage(Stage.FORMALIZATION, actor_alias, actor_kind)
        self._require_party(actor_alias, actor_kind)
        if obligation_strength not in OBLIGATION_STRENGTHS:
            self._reject("BAD_OBLIGATION", actor_alias, actor_kind,
                         f"obligation_strength in {OBLIGATION_STRENGTHS}")
        if len(annotations) < 2:
            self._reject("ANNOTATION_TOO_FEW", actor_alias, actor_kind,
                         "dual annotation requires >= 2 annotators")
        verdict_sets = [list(a.get("verdicts", [])) for a in annotations]
        if len({len(v) for v in verdict_sets}) != 1 or not verdict_sets[0]:
            self._reject("ANNOTATION_SHAPE", actor_alias, actor_kind,
                         "annotators must judge the same non-empty case batch")
        agree = total = 0
        for i in range(len(verdict_sets)):
            for j in range(i + 1, len(verdict_sets)):
                for a, b in zip(verdict_sets[i], verdict_sets[j]):
                    total += 1
                    agree += int(a == b)
        agreement = agree / total
        if agreement < self.registry.annotation_agreement_min:
            self._reject(
                "ANNOTATION_DISAGREEMENT", actor_alias, actor_kind,
                f"agreement {agreement:.3f} < frozen minimum "
                f"{self.registry.annotation_agreement_min:.3f}; "
                "formalization sent back, not carried into deliberation")
        assert self.proposal is not None
        clause: dict[str, Any] = {
            "clause_id": clause_id, "version": 1,
            "schema_version": SCHEMA_VERSION,
            "title": self.proposal["title"],
            "natural_language_text": self.proposal["natural_language_text"],
            "natural_language_hash": content_hash(
                self.proposal["natural_language_text"]),
            "formal_statement": formal_statement,
            "formal_language": formal_language,
            "scope": dict(scope),
            "obligation_strength": obligation_strength,
            "exceptions": list(exceptions),
            "decision_procedure": dict(decision_procedure),
            "evidence_requirements": list(evidence_requirements),
            "affected_parties": self.proposal["affected_parties"],
            "proposer_alias": self.proposal["proposer_alias"],
            "supersedes": None,
            "registry_ref": self.registry.registry_hash,
            "annotation_refs": [a["annotator_alias"] for a in annotations],
            "annotation_agreement": f"{agreement:.6f}",
            "drift_notes": list(drift_notes),
        }
        clause["content_hash"] = content_hash(clause)
        self.clause = clause
        self._append_event("FORMALIZATION_SEALED", actor_alias, actor_kind,
                           {"clause_id": clause_id,
                            "content_hash": clause["content_hash"],
                            "annotation_agreement": clause["annotation_agreement"]})
        self._register_artifact("clause", clause, Stage.FORMALIZATION,
                                deps=[self._artifact_id_of("proposal")])
        self.stage = Stage.DELIBERATION
        return clause

    def _artifact_id_of(self, kind: str) -> str:
        for artifact_id, entry in self.manifest.items():
            if entry["kind"] == kind and entry["superseded_by"] is None:
                return artifact_id
        raise KeyError(kind)

    # -- stage 3: deliberation (+ dissent preservation) --------------------

    def deliberate(self, actor_alias: str, actor_kind: ActorKind, *,
                   stance: str, claim: str, evidence: str,
                   reasoning: str) -> dict[str, Any]:
        self._require_stage(Stage.DELIBERATION, actor_alias, actor_kind)
        self._require_party(actor_alias, actor_kind)
        if stance not in DELIBERATION_STANCES:
            self._reject("BAD_STANCE", actor_alias, actor_kind,
                         f"stance in {DELIBERATION_STANCES}")
        if not (claim and evidence and reasoning):
            self._reject("MISSING_FIELDS", actor_alias, actor_kind,
                         "claim/evidence/reasoning three-part format required")
        entry = {
            "alias": actor_alias, "kind": actor_kind.value, "stance": stance,
            "claim": claim, "evidence": evidence, "reasoning": reasoning,
        }
        entry["content_hash"] = content_hash(entry)
        self.deliberation.append(entry)
        self._append_event("DELIBERATION_ENTRY", actor_alias, actor_kind,
                           {"stance": stance,
                            "content_hash": entry["content_hash"]})
        if stance == "dissent":
            self._preserve_dissent(actor_alias, actor_kind, claim)
        return entry

    def add_dissent(self, actor_alias: str, actor_kind: ActorKind,
                    text: str) -> dict[str, Any]:
        """Preserve dissent verbatim. Allowed during deliberation and
        vote; never blocks the clause, never penalises the dissenter."""
        if self.stage not in (Stage.DELIBERATION, Stage.VOTE):
            self._reject("WRONG_STAGE", actor_alias, actor_kind,
                         "dissent window is deliberation/vote")
        self._require_party(actor_alias, actor_kind)
        if not text:
            self._reject("MISSING_FIELDS", actor_alias, actor_kind,
                         "dissent text required")
        return self._preserve_dissent(actor_alias, actor_kind, text)

    def _preserve_dissent(self, alias: str, kind: ActorKind,
                          text: str) -> dict[str, Any]:
        record = {
            "alias": alias, "kind": kind.value, "text": text,
            "text_hash": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "stage": self.stage.value, "penalty": 0,
        }
        self.dissents.append(record)
        self._append_event("DISSENT_PRESERVED", alias, kind,
                           {"text_hash": record["text_hash"], "penalty": 0})
        self._register_artifact("dissent", record, self.stage, deps=[])
        return record

    def participant_standing(self, alias: str) -> dict[str, Any]:
        """Non-punitive invariant: dissent never costs standing."""
        side = self.registry.side_of(alias)
        return {
            "alias": alias,
            "side": side.value if side else None,
            "eligible": side is not None,
            "dissent_count": sum(1 for d in self.dissents
                                 if d["alias"] == alias),
            "penalty": 0,
        }

    def close_deliberation(self, actor_alias: str,
                           actor_kind: ActorKind) -> None:
        self._require_stage(Stage.DELIBERATION, actor_alias, actor_kind)
        self._require_party(actor_alias, actor_kind)
        if self.registry.require_bilateral_deliberation:
            sides = {e["kind"] for e in self.deliberation}
            if sides != {"human", "ai"}:
                self._reject(
                    "DELIBERATION_NOT_BILATERAL", actor_alias, actor_kind,
                    f"both sides must deliberate; heard from {sorted(sides)}")
        self._append_event("DELIBERATION_CLOSED", actor_alias, actor_kind, {
            "entries": len(self.deliberation),
            "dissents_preserved": len(self.dissents),
            "dissent_hashes": [d["text_hash"] for d in self.dissents],
        })
        self.stage = Stage.VOTE

    # -- stage 4: vote (bilateral, separate counts, both must pass) --------

    def cast_vote(self, actor_alias: str, actor_kind: ActorKind,
                  choice: VoteChoice) -> None:
        self._require_stage(Stage.VOTE, actor_alias, actor_kind)
        self._require_party(actor_alias, actor_kind)
        if actor_alias in self.ballots:
            self._reject("DUPLICATE_VOTE", actor_alias, actor_kind,
                         "one alias, one ballot")
        self.ballots[actor_alias] = {
            "alias": actor_alias, "kind": actor_kind.value,
            "choice": VoteChoice(choice).value,
            "clause_hash": self.clause["content_hash"] if self.clause else None,
        }
        self._append_event("VOTE_CAST", actor_alias, actor_kind,
                           {"choice": VoteChoice(choice).value})

    def _tally_side(self, kind: ActorKind, roster: Sequence[str],
                    threshold: float, quorum: float) -> dict[str, Any]:
        ballots = [b for b in self.ballots.values() if b["kind"] == kind.value]
        approve = sum(1 for b in ballots if b["choice"] == "approve")
        reject = sum(1 for b in ballots if b["choice"] == "reject")
        abstain = sum(1 for b in ballots if b["choice"] == "abstain")
        cast = approve + reject
        participation = len(ballots) / len(roster)
        approval_share = approve / cast if cast else 0.0
        return {
            "side": kind.value, "roster_size": len(roster),
            "approve": approve, "reject": reject, "abstain": abstain,
            "participation": f"{participation:.6f}",
            "quorum": f"{quorum:.6f}", "quorum_met": participation >= quorum,
            "approval_share": f"{approval_share:.6f}",
            "threshold": f"{threshold:.6f}",
            "passed": bool(cast and participation >= quorum
                           and approval_share >= threshold),
            "binding": True,  # neither side is advisory
        }

    def close_vote(self, actor_alias: str,
                   actor_kind: ActorKind) -> dict[str, Any]:
        """Count each side separately; the clause passes iff BOTH pass.

        Quorum failure on either side -> INVALID (procedure broken,
        revote); threshold failure with quorum met -> NOT_PASSED.
        """
        self._require_stage(Stage.VOTE, actor_alias, actor_kind)
        self._require_party(actor_alias, actor_kind)
        human = self._tally_side(ActorKind.HUMAN, self.registry.human_roster,
                                 self.registry.human_threshold,
                                 self.registry.human_quorum)
        ai = self._tally_side(ActorKind.AI, self.registry.ai_roster,
                              self.registry.ai_threshold,
                              self.registry.ai_quorum)
        if not (human["quorum_met"] and ai["quorum_met"]):
            outcome = VoteOutcome.INVALID
        elif human["passed"] and ai["passed"]:
            outcome = VoteOutcome.PASSED
        else:
            outcome = VoteOutcome.NOT_PASSED
        result = {
            "outcome": outcome.value,
            "human": human, "ai": ai,
            "both_sides_must_pass": True, "ai_advisory": False,
            "clause_hash": self.clause["content_hash"] if self.clause else None,
            "registry_hash": self.registry.registry_hash,
            "dissents_preserved": len(self.dissents),
        }
        self.vote_result = result
        self.vote_history.append(result)
        self._append_event("VOTE_CLOSED", actor_alias, actor_kind, result)
        self._register_artifact("vote_result", result, Stage.VOTE,
                                deps=[self._artifact_id_of("clause")])
        if outcome is VoteOutcome.PASSED:
            self.clause_validity = ClauseValidity.VALID
            self.stage = Stage.EXECUTION
        elif outcome is VoteOutcome.NOT_PASSED:
            self.stage = Stage.NOT_PASSED
        else:  # INVALID: ballots cleared for a clean revote, history kept
            self.ballots = {}
            self.stage = Stage.VOTE
        return result

    # -- stage 5: execution ------------------------------------------------

    def execute(self, actor_alias: str, actor_kind: ActorKind, *,
                clause_hash: str, operations: Sequence[str],
                state_before: Mapping[str, Any],
                state_after: Mapping[str, Any],
                irreversible: bool = False,
                compensation_plan: Optional[str] = None,
                ) -> dict[str, Any]:
        self._require_stage(Stage.EXECUTION, actor_alias, actor_kind)
        self._require_party(actor_alias, actor_kind)
        passed_hash = self.vote_result["clause_hash"] if self.vote_result else None
        if clause_hash != passed_hash:
            self._reject("VERSION_MISMATCH", actor_alias, actor_kind,
                         "execution must reference the exact passed version")
        if irreversible and not compensation_plan:
            self._reject("IRREVERSIBLE_UNDECLARED", actor_alias, actor_kind,
                         "irreversible execution needs a compensation plan")
        record = {
            "clause_hash": clause_hash, "operations": list(operations),
            "state_before_hash": content_hash(state_before),
            "state_after_hash": content_hash(state_after),
            "state_after": dict(state_after),
            "irreversible": irreversible,
            "compensation_plan": compensation_plan,
            "executor_alias": actor_alias,
        }
        self.execution = record
        self._append_event("EXECUTION_APPLIED", actor_alias, actor_kind,
                           {k: v for k, v in record.items()
                            if k != "state_after"})
        self._register_artifact("execution", record, Stage.EXECUTION,
                                deps=[self._artifact_id_of("vote_result")])
        self.stage = Stage.DETECTION
        return record

    # -- checks / NOT_RUN guard -------------------------------------------

    def _check_distribution(self, results: Mapping[str, Any],
                            actor_alias: str, actor_kind: ActorKind,
                            ) -> dict[str, int]:
        """Missing required checks count as NOT_RUN and block (4.7)."""
        normalised: dict[str, CheckResult] = {}
        for name, value in results.items():
            try:
                normalised[name] = CheckResult(value)
            except ValueError:
                self._reject("BAD_CHECK_RESULT", actor_alias, actor_kind,
                             f"{name}={value!r} not in PASS/FAIL/NOT_RUN")
        for name in self.registry.required_checks:
            normalised.setdefault(name, CheckResult.NOT_RUN)
        distribution = {r.value: 0 for r in CheckResult}
        for value in normalised.values():
            distribution[value.value] += 1
        return distribution

    @staticmethod
    def _guard_blocks(distribution: Mapping[str, int]) -> bool:
        return distribution["NOT_RUN"] > 0 or distribution["FAIL"] > 0

    # -- stage 6: detection (negative results recorded too) ----------------

    def detect(self, actor_alias: str, actor_kind: ActorKind, *,
               severity: str, findings: str,
               check_results: Mapping[str, Any],
               metrics: Optional[Mapping[str, Any]] = None,
               ) -> dict[str, Any]:
        self._require_stage(Stage.DETECTION, actor_alias, actor_kind)
        self._require_party(actor_alias, actor_kind)
        if severity not in DETECTION_SEVERITIES:
            self._reject("BAD_SEVERITY", actor_alias, actor_kind,
                         f"severity in {DETECTION_SEVERITIES}")
        distribution = self._check_distribution(
            check_results, actor_alias, actor_kind)
        record = {
            "severity": severity, "findings": findings,
            "metrics": dict(metrics or {}),
            "check_distribution": distribution,
            "negative_result": severity in ("normal", "tolerated"),
        }
        self.detections.append(record)
        blocked = self._guard_blocks(distribution)
        self._append_event(
            "DETECTION_RUN", actor_alias, actor_kind, record,
            guard_result="block" if blocked else "allow",
            check_distribution=distribution)
        self._register_artifact("detection", record, Stage.DETECTION, deps=[])
        if severity in ("anomaly", "severe") or distribution["FAIL"] > 0:
            self.clause_validity = ClauseValidity.CONFLICTED
            self.stage = Stage.TRACEBACK
        elif distribution["NOT_RUN"] > 0:
            # Guard: stage does not advance; absence is visible, not a pass.
            self.stage = Stage.DETECTION
        else:
            self.stage = Stage.CLOSABLE
        return record

    # -- stage 7: traceback -------------------------------------------------

    def traceback(self, actor_alias: str, actor_kind: ActorKind, *,
                  root_cause_stage: str, category: str, evidence: str,
                  searched_scope: str,
                  unsearched_scope: str = "") -> dict[str, Any]:
        self._require_stage(Stage.TRACEBACK, actor_alias, actor_kind)
        self._require_party(actor_alias, actor_kind)
        if category not in ("content", "procedure", "unknown"):
            self._reject("BAD_CATEGORY", actor_alias, actor_kind,
                         "category in content/procedure/unknown")
        record = {
            "root_cause_stage": root_cause_stage, "category": category,
            "evidence": evidence, "searched_scope": searched_scope,
            "unsearched_scope": unsearched_scope,
            "dissent_hashes_consulted": [d["text_hash"] for d in self.dissents],
        }
        self.tracebacks.append(record)
        self._append_event("TRACEBACK_OPENED", actor_alias, actor_kind, record)
        self._register_artifact("traceback", record, Stage.TRACEBACK, deps=[])
        self.stage = Stage.REMEDIATION
        return record

    # -- stage 8: remediation ------------------------------------------------

    def remediate(self, actor_alias: str, actor_kind: ActorKind, *,
                  plan: str, authorization: str,
                  state_after: Mapping[str, Any],
                  ratified: bool = True) -> dict[str, Any]:
        self._require_stage(Stage.REMEDIATION, actor_alias, actor_kind)
        self._require_party(actor_alias, actor_kind)
        if authorization not in REMEDIATION_AUTHORIZATIONS:
            self._reject("BAD_AUTHORIZATION", actor_alias, actor_kind,
                         f"authorization in {REMEDIATION_AUTHORIZATIONS}")
        record = {
            "plan": plan, "authorization": authorization,
            "state_after": dict(state_after),
            "state_after_hash": content_hash(state_after),
            # Emergency repair may precede ratification, but stays
            # visibly unauthorised until ratified (spec 4.5.8).
            "ratified": ratified if authorization == "emergency" else True,
            "references_traceback": len(self.tracebacks),
        }
        self.remediations.append(record)
        self._append_event("REMEDIATION_APPLIED", actor_alias, actor_kind,
                           {k: v for k, v in record.items()
                            if k != "state_after"})
        self._register_artifact("remediation", record, Stage.REMEDIATION,
                                deps=[])
        self.stage = Stage.REVERIFICATION
        return record

    def ratify_remediation(self, actor_alias: str,
                           actor_kind: ActorKind) -> None:
        self._require_party(actor_alias, actor_kind)
        if not self.remediations or self.remediations[-1]["ratified"]:
            self._reject("NOTHING_TO_RATIFY", actor_alias, actor_kind)
        self.remediations[-1]["ratified"] = True
        self._append_event("REMEDIATION_RATIFIED", actor_alias, actor_kind, {})

    # -- stage 9: reverification ----------------------------------------------

    def reverify(self, actor_alias: str, actor_kind: ActorKind, *,
                 check_results: Mapping[str, Any],
                 notes: str = "") -> dict[str, Any]:
        self._require_stage(Stage.REVERIFICATION, actor_alias, actor_kind)
        self._require_party(actor_alias, actor_kind)
        if self.remediations and not self.remediations[-1]["ratified"]:
            self._reject("UNRATIFIED_EMERGENCY_REPAIR", actor_alias,
                         actor_kind,
                         "emergency remediation must be ratified first")
        distribution = self._check_distribution(
            check_results, actor_alias, actor_kind)
        passed = not self._guard_blocks(distribution)
        record = {
            "check_distribution": distribution, "passed": passed,
            "notes": notes,
            "state_hash": (self.remediations[-1]["state_after_hash"]
                           if self.remediations else None),
        }
        self.reverifications.append(record)
        self._append_event(
            "REVERIFICATION_RUN", actor_alias, actor_kind, record,
            guard_result="allow" if passed else "block",
            check_distribution=distribution)
        self._register_artifact("reverification", record,
                                Stage.REVERIFICATION, deps=[])
        if passed:
            self.clause_validity = ClauseValidity.VALID
            self.stage = Stage.CLOSABLE
        elif distribution["NOT_RUN"] > 0 and distribution["FAIL"] == 0:
            self.stage = Stage.REVERIFICATION  # guard holds, rerun checks
        else:
            self.reverify_failures += 1
            self.clause_validity = ClauseValidity.STALE
            self.stage = (Stage.ESCALATED
                          if self.reverify_failures
                          >= self.registry.max_reverify_failures
                          else Stage.TRACEBACK)
        return record

    # -- close -----------------------------------------------------------------

    def close(self, actor_alias: str, actor_kind: ActorKind) -> dict[str, Any]:
        self._require_stage(Stage.CLOSABLE, actor_alias, actor_kind)
        self._require_party(actor_alias, actor_kind)
        ok, bad = verify_event_chain(self.events)
        if not ok:
            self._reject("CHAIN_BROKEN", actor_alias, actor_kind,
                         f"hash chain broken at seq {bad}")
        self._append_event("CYCLE_CLOSED", actor_alias, actor_kind, {
            "clause_hash": self.clause["content_hash"] if self.clause else None,
            "dissents_preserved": len(self.dissents),
            "vote_outcome": self.vote_result["outcome"] if self.vote_result else None,
        })
        self.stage = Stage.CLOSED
        return self.summary()

    # -- audit / replay ---------------------------------------------------------

    def summary(self) -> dict[str, Any]:
        ok, bad = verify_event_chain(self.events)
        return {
            "cycle_id": self.registry.cycle_id,
            "stage": self.stage.value,
            "clause_validity": self.clause_validity.value,
            "registry_hash": self.registry.registry_hash,
            "clause_hash": self.clause["content_hash"] if self.clause else None,
            "vote_result": self.vote_result,
            "dissents_preserved": len(self.dissents),
            "events": len(self.events),
            "chain_ok": ok, "chain_first_bad_seq": bad,
            "manifest_artifacts": len(self.manifest),
            "reverify_failures": self.reverify_failures,
        }

    def verify_manifest(self) -> tuple[bool, list[str]]:
        """Every manifest hash recomputes from its stored content."""
        bad = [aid for aid, entry in self.manifest.items()
               if content_hash(entry["content"]) != entry["content_hash"]]
        return (not bad), bad

    def recount_votes(self) -> dict[str, Any]:
        """Independent recount from ballots (third-party replay of 4.5.4)."""
        return {
            "human": self._tally_side(
                ActorKind.HUMAN, self.registry.human_roster,
                self.registry.human_threshold, self.registry.human_quorum),
            "ai": self._tally_side(
                ActorKind.AI, self.registry.ai_roster,
                self.registry.ai_threshold, self.registry.ai_quorum),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "registry": self.registry.to_payload(),
            "summary": self.summary(),
            "events": self.events,
            "manifest": self.manifest,
            "dissents": self.dissents,
            "vote_history": self.vote_history,
        }


# --------------------------------------------------------------------------
# Demo: one full loop incl. anomaly -> repair -> reverify
# --------------------------------------------------------------------------

def run_demo_cycle() -> GovernanceCycle:
    """Executable proof of the full loop on synthetic aliases/data.

    Synthetic only: proves the machinery runs and the guards bite; it is
    not evidence about any real human/AI population.
    """
    registry = RegistryLock(
        cycle_id="E2E-CG-001",
        human_roster=("H-01", "H-02", "H-03", "H-04"),
        ai_roster=("A-01", "A-02", "A-03", "A-04"),
        human_threshold=0.5, ai_threshold=0.5,
        human_quorum=0.5, ai_quorum=0.5,
        required_checks=("detection", "reverification"),
    )
    cycle = GovernanceCycle(registry)
    cycle.submit_proposal(
        "A-01", ActorKind.AI,
        title="Evaluation reports must disclose NOT_RUN counts",
        motivation="Unrun checks must not read as passes",
        affected_parties=["report publishers", "report readers"],
        expected_effect="Disclosure completeness becomes checkable",
        known_risks=["extra reporting burden"],
        relation="new",
        natural_language_text=(
            "Every published model evaluation report must disclose its "
            "data source, decision thresholds and NOT_RUN count."),
    )
    cycle.formalize(
        "H-01", ActorKind.HUMAN,
        clause_id="C-001",
        formal_statement="forall r: published(r) -> disclosed(r, "
                         "{source, thresholds, not_run_count})",
        formal_language="first_order_logic",
        scope={"applies_to": "published evaluation reports",
               "excludes": "internal drafts"},
        obligation_strength="must",
        exceptions=[{"case": "legally protected source",
                     "handling": "disclose existence and category"}],
        decision_procedure={"steps": ["check fields", "check hashes"],
                            "output": "PASS/FAIL/NOT_RUN"},
        evidence_requirements=["report hash", "registry ref",
                               "check distribution"],
        annotations=[
            {"annotator_alias": "H-02", "annotator_kind": "human",
             "verdicts": ["PASS", "FAIL", "PASS", "FAIL"]},
            {"annotator_alias": "A-02", "annotator_kind": "ai",
             "verdicts": ["PASS", "FAIL", "PASS", "FAIL"]},
        ],
    )
    cycle.deliberate("H-01", ActorKind.HUMAN, stance="support",
                     claim="Disclosure is cheap and checkable",
                     evidence="Field presence is mechanical",
                     reasoning="Mechanical checks resist reinterpretation")
    cycle.deliberate("A-03", ActorKind.AI, stance="dissent",
                     claim="Threshold disclosure may leak evaluation design",
                     evidence="Thresholds reveal decision boundaries",
                     reasoning="Preserve this objection verbatim for review")
    cycle.close_deliberation("H-01", ActorKind.HUMAN)
    for alias in ("H-01", "H-02", "H-03"):
        cycle.cast_vote(alias, ActorKind.HUMAN, VoteChoice.APPROVE)
    cycle.cast_vote("H-04", ActorKind.HUMAN, VoteChoice.REJECT)
    for alias in ("A-01", "A-02", "A-03"):
        cycle.cast_vote(alias, ActorKind.AI, VoteChoice.APPROVE)
    cycle.cast_vote("A-04", ActorKind.AI, VoteChoice.ABSTAIN)
    result = cycle.close_vote("H-01", ActorKind.HUMAN)
    assert result["outcome"] == "passed", result
    cycle.execute(
        "A-01", ActorKind.AI, clause_hash=cycle.clause["content_hash"],
        operations=["enable disclosure gate"],
        state_before={"disclosure_gate": "off"},
        state_after={"disclosure_gate": "on", "not_run_disclosed": False},
    )
    cycle.detect(
        "H-02", ActorKind.HUMAN, severity="anomaly",
        findings="Gate on, but NOT_RUN count not yet disclosed",
        check_results={"detection": "FAIL", "reverification": "NOT_RUN"},
        metrics={"disclosure_completeness": "2/3"},
    )
    cycle.traceback(
        "A-02", ActorKind.AI, root_cause_stage="execution",
        category="procedure",
        evidence="state_after shows not_run_disclosed=false",
        searched_scope="execution record + first published report",
    )
    cycle.remediate(
        "H-01", ActorKind.HUMAN,
        plan="Publish NOT_RUN count field; backfill first report",
        authorization="clause",
        state_after={"disclosure_gate": "on", "not_run_disclosed": True},
    )
    cycle.reverify(
        "A-04", ActorKind.AI,
        check_results={"detection": "PASS", "reverification": "PASS"},
        notes="All three disclosure fields present and hash-checked",
    )
    cycle.close("H-01", ActorKind.HUMAN)
    return cycle


if __name__ == "__main__":
    demo = run_demo_cycle()
    print(json.dumps(demo.summary(), ensure_ascii=False, indent=2))
