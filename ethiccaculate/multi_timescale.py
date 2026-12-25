"""Multi-timescale governance records (v0.5 proposal sec. 3.12 / 10.4).

Three times, kept apart because they answer different questions:

* ``event_time`` -- when the thing happened / was recorded.  Immutable.
* ``valid_from`` / ``valid_until`` -- the interval over which a claim
  or clause version is in force.  Updated only by amendment, with the
  previous interval retained in history.
* ``review_times`` -- every time the record was re-examined.

With the three separated, a retrospective query can answer: *at the
moment of decision D, which evidence existed, which clause version
was in force, what changed afterwards, and which decisions are
affected / need re-review?*  That is the seam between the memory
provenance engine (claims go stale) and the governance cycle
(decisions bind to clause versions).

Boundary: timestamps are caller-supplied floats (seconds); this module
checks ordering and binding, it does not verify wall-clock truth.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

__all__ = [
    "DecisionRecord",
    "TemporalRecord",
    "affected_decisions",
    "mark_stale",
    "retrospective_query",
]


@dataclass
class TemporalRecord:
    """A claim or clause version with three separated times."""

    record_id: str
    kind: str  # "claim" | "clause"
    event_time: float
    valid_from: float
    valid_until: float | None = None  # None = still in force
    review_times: list[float] = field(default_factory=list)
    validity: str = "VALID"  # VALID|STALE|CONFLICTED|RETRACTED|UNKNOWN
    version: str = ""
    history: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.valid_from < self.event_time:
            raise ValueError("valid_from cannot precede event_time")
        if self.valid_until is not None and self.valid_until < self.valid_from:
            raise ValueError("valid_until cannot precede valid_from")

    def in_force_at(self, t: float) -> bool:
        return self.valid_from <= t and (self.valid_until is None or t < self.valid_until)

    def amend_validity(self, *, valid_until: float, at: float, reason: str) -> None:
        """Close the validity interval; old interval stays in history."""
        if valid_until < self.valid_from:
            raise ValueError("valid_until cannot precede valid_from")
        self.history.append({
            "action": "amend_validity", "at": at, "reason": reason,
            "previous_valid_until": self.valid_until,
            "new_valid_until": valid_until,
        })
        self.valid_until = valid_until

    def record_review(self, at: float) -> None:
        if self.review_times and at < self.review_times[-1]:
            raise ValueError("review_times must be non-decreasing")
        self.review_times.append(at)


@dataclass(frozen=True)
class DecisionRecord:
    """A decision bound to the exact clause version + evidence set used."""

    decision_id: str
    decided_at: float
    clause_id: str
    clause_version: str
    evidence_ids: tuple[str, ...]


def mark_stale(
    records: Iterable[TemporalRecord],
    *,
    now: float,
    max_age: float | None = None,
) -> list[str]:
    """Mark records stale: validity interval closed, or unreviewed too long.

    Returns ids newly marked STALE.  RETRACTED/CONFLICTED records are
    left alone (staleness must not overwrite a stronger state).
    """
    newly: list[str] = []
    for record in records:
        if record.validity != "VALID":
            continue
        expired = record.valid_until is not None and now >= record.valid_until
        last_seen = record.review_times[-1] if record.review_times else record.event_time
        aged = max_age is not None and (now - last_seen) > max_age
        if expired or aged:
            record.validity = "STALE"
            record.history.append({
                "action": "mark_stale", "at": now,
                "reason": "validity interval closed" if expired else "review overdue",
            })
            newly.append(record.record_id)
    return newly


def retrospective_query(
    decision: DecisionRecord,
    records: Mapping[str, TemporalRecord],
    *,
    query_time: float,
) -> dict[str, Any]:
    """Reconstruct what was known/in force when ``decision`` was made.

    Output: evidence records that existed at decision time, the clause
    version bound to the decision and whether it was in force then,
    every change to those records after the decision, and whether the
    decision needs re-review (evidence retracted/stale since, or the
    clause version superseded since).
    """
    evidence_then: list[str] = []
    evidence_missing: list[str] = []
    changes_since: list[dict[str, Any]] = []
    needs_review_reasons: list[str] = []

    for evidence_id in decision.evidence_ids:
        record = records.get(evidence_id)
        if record is None:
            evidence_missing.append(evidence_id)
            needs_review_reasons.append(f"evidence {evidence_id} not found")
            continue
        if record.event_time <= decision.decided_at:
            evidence_then.append(evidence_id)
        else:
            needs_review_reasons.append(
                f"evidence {evidence_id} recorded after the decision "
                "(anachronistic binding)"
            )
        for entry in record.history:
            if entry.get("at", 0) > decision.decided_at:
                changes_since.append({"record_id": evidence_id, **entry})
        if record.validity in ("RETRACTED", "CONFLICTED", "STALE"):
            needs_review_reasons.append(
                f"evidence {evidence_id} now {record.validity}"
            )

    clause = records.get(decision.clause_id)
    clause_in_force_then = None
    if clause is not None:
        clause_in_force_then = clause.in_force_at(decision.decided_at)
        if clause.version != decision.clause_version:
            changes_since.append({
                "record_id": decision.clause_id,
                "action": "version_superseded",
                "bound_version": decision.clause_version,
                "current_version": clause.version,
            })
            needs_review_reasons.append(
                f"clause version {decision.clause_version} superseded by "
                f"{clause.version}"
            )
        if not clause_in_force_then:
            needs_review_reasons.append("bound clause version was not in force "
                                        "at decision time")
    else:
        needs_review_reasons.append(f"clause {decision.clause_id} not found")

    return {
        "decision_id": decision.decision_id,
        "decided_at": decision.decided_at,
        "query_time": query_time,
        "evidence_at_decision": evidence_then,
        "evidence_missing": evidence_missing,
        "clause_id": decision.clause_id,
        "clause_version_bound": decision.clause_version,
        "clause_in_force_at_decision": clause_in_force_then,
        "changes_since_decision": changes_since,
        "needs_re_review": bool(needs_review_reasons),
        "re_review_reasons": needs_review_reasons,
    }


def affected_decisions(
    changed_record_id: str,
    decisions: Sequence[DecisionRecord],
) -> list[str]:
    """Decisions whose evidence set or clause binding touches a record."""
    return [
        d.decision_id for d in decisions
        if changed_record_id in d.evidence_ids or changed_record_id == d.clause_id
    ]
