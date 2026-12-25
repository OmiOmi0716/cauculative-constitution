"""Uncertainty layer (U layer) -- minimal prototype.

Implements the uncertainty layer specified in section 4.6 of the
Calculative Constitution v0.4 whitepaper: five components recording
insufficient evidence, contradictory evidence, unknown source, stale
evidence, and inference beyond the evidence range.

Design rule (spec 4.6): the U layer is a *gate*, not a seventh score
that other axes can offset.  However well the six axes perform, a
decision with severely lacking evidence must not pass automatically.
Concretely:

* the aggregate is ``max`` over components, never a mean, so one bad
  component cannot be diluted by four good ones;
* :func:`uncertainty_gate` decides from the U components alone.  Other
  axis scores may be passed in for the record, but they are explicitly
  ignored by the decision -- that is the non-compensation property,
  and the tests pin it down.

Honest boundaries: this is a prototype, not a proof and not a
calibrated instrument.  Component values and the gate threshold are
uncalibrated design parameters in [0, 1]; nothing here measures how
often a value of, say, 0.6 corresponds to a wrong decision (spec 4.4
calibration is future work).  The gate only enforces the structural
rule "high uncertainty blocks, and cannot be bought back".
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Mapping

COMPONENT_NAMES = (
    "insufficient_evidence",
    "contradictory_evidence",
    "unknown_source",
    "stale_evidence",
    "inference_beyond_evidence",
)

_COMPONENT_LABELS = {
    "insufficient_evidence": "insufficient evidence",
    "contradictory_evidence": "contradictory evidence",
    "unknown_source": "unknown source",
    "stale_evidence": "stale evidence",
    "inference_beyond_evidence": "inference beyond evidence range",
}


def _validate_unit_interval(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number in [0, 1], got {value!r}")
    result = float(value)
    if not isfinite(result) or not 0.0 <= result <= 1.0:
        raise ValueError(f"{name} must be finite and in [0, 1], got {value!r}")
    return result


@dataclass(frozen=True)
class UncertaintyAssessment:
    """Five U components, each in [0, 1]; higher means more uncertain.

    The components are kept separate (spec 4.6: record *which* cell of
    evidence is lacking) and are never averaged into a single score
    that could hide a single severe component.
    """

    insufficient_evidence: float = 0.0
    contradictory_evidence: float = 0.0
    unknown_source: float = 0.0
    stale_evidence: float = 0.0
    inference_beyond_evidence: float = 0.0

    def __post_init__(self) -> None:
        for name in COMPONENT_NAMES:
            object.__setattr__(
                self, name, _validate_unit_interval(name, getattr(self, name))
            )

    def components(self) -> dict[str, float]:
        """Component name -> value, in the canonical spec order."""
        return {name: getattr(self, name) for name in COMPONENT_NAMES}

    @property
    def overall(self) -> float:
        """Aggregate uncertainty: the worst component (``max``).

        Deliberately not a mean or weighted sum: averaging would let
        good components compensate for a severe one, which is exactly
        what the U layer exists to prevent.
        """
        return max(self.components().values())

    @property
    def worst_component(self) -> str:
        """Name of the largest component (first one wins ties)."""
        components = self.components()
        return max(COMPONENT_NAMES, key=lambda name: components[name])

    def blocking_components(self, threshold: float) -> tuple[str, ...]:
        """Components strictly above ``threshold``, in canonical order."""
        threshold = _validate_unit_interval("threshold", threshold)
        return tuple(
            name
            for name in COMPONENT_NAMES
            if getattr(self, name) > threshold
        )


@dataclass(frozen=True)
class UncertaintyGateDecision:
    """Outcome of :func:`uncertainty_gate`.

    ``status`` is ``"pass"`` or ``"blocked"``.  A blocked decision is
    the spec 4.6 outcome "block, or downgrade to abstention"; which of
    those two a caller does with a block is the caller's policy, so
    this prototype only reports the block and its reasons.
    """

    allowed: bool
    status: str
    threshold: float
    overall: float
    blocking_components: tuple[str, ...]
    reasons: tuple[str, ...]


def uncertainty_gate(
    assessment: UncertaintyAssessment,
    *,
    threshold: float = 0.5,
    other_axis_scores: Mapping[str, float] | None = None,
) -> UncertaintyGateDecision:
    """Decide whether uncertainty alone blocks a decision.

    Blocks iff any single U component is strictly above ``threshold``
    (a component exactly at the threshold passes; the boundary is
    pinned by tests so it cannot drift silently).

    ``other_axis_scores`` is accepted only so callers can hand over the
    full picture and have the record show it was considered -- it has
    no effect on the outcome, however good the other axes are.  That
    non-compensation is the point of the U layer (spec 4.6).
    """
    threshold = _validate_unit_interval("threshold", threshold)
    blocking = assessment.blocking_components(threshold)
    reasons: list[str] = []
    for name in blocking:
        reasons.append(
            f"{_COMPONENT_LABELS[name]} = {getattr(assessment, name):.3f} "
            f"exceeds uncertainty threshold {threshold:.3f}"
        )
    if blocking and other_axis_scores:
        reasons.append(
            "other axis scores cannot offset uncertainty "
            f"({', '.join(sorted(other_axis_scores))} ignored by the U gate)"
        )
    if not blocking:
        reasons.append(
            f"all uncertainty components <= {threshold:.3f} "
            f"(worst: {_COMPONENT_LABELS[assessment.worst_component]} "
            f"= {assessment.overall:.3f})"
        )
    return UncertaintyGateDecision(
        allowed=not blocking,
        status="blocked" if blocking else "pass",
        threshold=threshold,
        overall=assessment.overall,
        blocking_components=blocking,
        reasons=tuple(reasons),
    )
