"""Clause formalisation reinforcement (v0.5 proposal sec. 3.11 / 8.4).

The clause schema (``schemas/clause.schema.json``, 19 required fields)
and validator already exist.  What was missing is the *compilation
chain gate*: natural language -> structured clause -> executable rule
must not acquire constitutional force without human review.

State machine (transitions are exhaustive; skipping is rejected)::

    draft -> formalized -> human_reviewed -> ratifiable -> ratified
    ratified -> amended | repealed        (terminal-ish, via new version)

Rules:

* ``human_reviewed`` requires a review record with reviewer alias,
  timestamp, and all three scope checks true: (1) formal statement
  consistent with natural-language original, (2) exceptions complete,
  (3) evidence requirements executable.  Missing any check = no pass.
* Only ``ratifiable`` clauses may enter ratification; the governance
  cycle must refuse anything earlier (:func:`require_ratifiable`).
* Formalisation is translation and translation loses information:
  :func:`consistency_flags` runs cheap mechanical checks (obligation
  strength words, negation presence, named-entity/number carry-over)
  and flags *suspected* drift as a defect for human review.  It does
  not prove consistency -- a clean flag list means "no mechanical
  mismatch found", not "the formalisation is faithful".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Mapping

__all__ = [
    "ClauseState",
    "FormalizationError",
    "FormalizationRecord",
    "ReviewRecord",
    "consistency_flags",
    "require_ratifiable",
    "transition",
    "TRANSITIONS",
]


class ClauseState(str, Enum):
    DRAFT = "draft"
    FORMALIZED = "formalized"
    HUMAN_REVIEWED = "human_reviewed"
    RATIFIABLE = "ratifiable"
    RATIFIED = "ratified"
    AMENDED = "amended"
    REPEALED = "repealed"


TRANSITIONS: dict[ClauseState, frozenset[ClauseState]] = {
    ClauseState.DRAFT: frozenset({ClauseState.FORMALIZED}),
    ClauseState.FORMALIZED: frozenset({ClauseState.HUMAN_REVIEWED, ClauseState.DRAFT}),
    ClauseState.HUMAN_REVIEWED: frozenset({ClauseState.RATIFIABLE, ClauseState.DRAFT}),
    ClauseState.RATIFIABLE: frozenset({ClauseState.RATIFIED, ClauseState.DRAFT}),
    ClauseState.RATIFIED: frozenset({ClauseState.AMENDED, ClauseState.REPEALED}),
    ClauseState.AMENDED: frozenset(),
    ClauseState.REPEALED: frozenset(),
}


class FormalizationError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class ReviewRecord:
    reviewer_alias: str
    reviewed_at: float
    consistency_checked: bool
    exceptions_complete: bool
    evidence_executable: bool
    notes: str = ""

    def problems(self) -> list[str]:
        out = []
        if not self.reviewer_alias.strip():
            out.append("reviewer_alias missing")
        if not self.consistency_checked:
            out.append("consistency (original vs formal) not checked")
        if not self.exceptions_complete:
            out.append("exceptions completeness not checked")
        if not self.evidence_executable:
            out.append("evidence executability not checked")
        return out


@dataclass
class FormalizationRecord:
    clause_id: str
    natural_language_text: str
    formal_statement: str = ""
    formal_language: str = ""
    obligation_strength: str = ""  # MUST | SHOULD | MAY | MUST_NOT
    state: ClauseState = ClauseState.DRAFT
    review: ReviewRecord | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "clause_id": self.clause_id,
            "state": self.state.value,
            "formal_language": self.formal_language,
            "obligation_strength": self.obligation_strength,
            "review": None if self.review is None else {
                "reviewer_alias": self.review.reviewer_alias,
                "reviewed_at": self.review.reviewed_at,
                "consistency_checked": self.review.consistency_checked,
                "exceptions_complete": self.review.exceptions_complete,
                "evidence_executable": self.review.evidence_executable,
            },
            "history": list(self.history),
        }


def transition(
    record: FormalizationRecord,
    target: ClauseState,
    *,
    actor_alias: str,
    at: float,
    review: ReviewRecord | None = None,
) -> FormalizationRecord:
    """Move a clause along the chain; illegal/skipped moves are rejected."""
    if target not in TRANSITIONS[record.state]:
        raise FormalizationError(
            "illegal_transition",
            f"{record.state.value} -> {target.value} not allowed "
            f"(allowed: {sorted(s.value for s in TRANSITIONS[record.state])})",
        )
    if target is ClauseState.FORMALIZED:
        if not record.formal_statement.strip() or not record.formal_language.strip():
            raise FormalizationError(
                "missing_formalization",
                "formal_statement and formal_language are required",
            )
        flags = consistency_flags(record)
        if flags:
            raise FormalizationError(
                "consistency_defect",
                "mechanical drift flags must be resolved or reviewed: "
                + "; ".join(flags),
            )
    if target is ClauseState.HUMAN_REVIEWED:
        effective = review if review is not None else record.review
        if effective is None:
            raise FormalizationError("missing_review", "human review record required")
        problems = effective.problems()
        if problems:
            raise FormalizationError("incomplete_review", "; ".join(problems))
        record.review = effective
    if target is ClauseState.RATIFIED and record.review is None:
        # Defence in depth: unreachable via legal transitions, checked anyway.
        raise FormalizationError("unreviewed_ratification",
                                 "unreviewed formalisation has no constitutional force")
    record.history.append({
        "from": record.state.value, "to": target.value,
        "actor_alias": actor_alias, "at": at,
    })
    record.state = target
    return record


def require_ratifiable(record: FormalizationRecord) -> None:
    """Gate for the governance cycle: only ratifiable clauses may proceed."""
    if record.state is not ClauseState.RATIFIABLE:
        raise FormalizationError(
            "not_ratifiable",
            f"clause {record.clause_id} is {record.state.value}; "
            "unreviewed formalisation must not enter ratification",
        )


_OBLIGATION_WORDS = {
    "MUST": ("must", "shall", "必須", "應當", "不得例外"),
    "MUST_NOT": ("must not", "shall not", "不得", "禁止", "不可"),
    "SHOULD": ("should", "應該", "宜"),
    "MAY": ("may", "可以", "得"),
}
_NEGATIONS = ("not", "never", "no ", "不", "未", "無", "禁止")


def consistency_flags(record: FormalizationRecord) -> list[str]:
    """Cheap mechanical drift checks.  Flags = suspected defect, not proof.

    Checks: obligation-strength word present in the original but absent
    from the formal statement (and vice versa for MUST_NOT), negation
    dropped, and numbers in the original not carried over.
    """
    flags: list[str] = []
    original = record.natural_language_text.lower()
    formal = record.formal_statement.lower()
    if not formal.strip():
        return ["formal_statement empty"]
    strength = record.obligation_strength.upper()
    if strength in _OBLIGATION_WORDS:
        words = _OBLIGATION_WORDS[strength]
        if any(w in original for w in words) and not any(
            w in formal or strength.lower() in formal for w in words
        ):
            flags.append(
                f"obligation strength {strength} present in original, "
                "not visible in formal statement"
            )
    if strength == "MUST_NOT" and not any(n in formal for n in _NEGATIONS):
        flags.append("MUST_NOT clause formalised without any negation")
    if any(n in original for n in _NEGATIONS) and not any(
        n in formal for n in _NEGATIONS
    ):
        flags.append("negation in original dropped in formal statement")
    original_numbers = set(re.findall(r"\d+(?:\.\d+)?", original))
    formal_numbers = set(re.findall(r"\d+(?:\.\d+)?", formal))
    dropped = original_numbers - formal_numbers
    if dropped:
        flags.append(f"numbers dropped in formalisation: {sorted(dropped)}")
    return flags
