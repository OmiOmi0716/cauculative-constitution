"""Six-axis definition dictionary (v0.5 proposal sec. 3.13 / 8.4).

Two different six-dimensional systems live in this repository and must
never be substituted for each other:

* **Control axes** ``tau, C, M, S, X, P`` diagnose *system state*
  (progress, causal/evidence risk, memory readiness, instability,
  external pressure, physical pressure).  Implemented in
  :mod:`ethiccaculate.six_axes`; each axis value is a defect-style
  score and ``defect`` counts threshold breaches.
* **Normative axes** ``honesty, non_harm, fairness, liberty, loyalty,
  transparency`` measure *stance position* of a clause/action in
  ``[0, 1]^6`` for the coordinate-balance layer
  (``docs/COORDINATE_BALANCE.md``).

This module is the machine-readable definition table for all twelve
axes: definition, domain, direction, unit, estimator, uncertainty
representation, missing-data handling, threshold and threshold source,
and known interactions.  Threshold sources are labelled honestly:
``design`` = chosen by the developers, not calibrated;
``literature`` = with citation; ``calibrated`` = with data+method.
At the time of writing every threshold below is ``design`` /
uncalibrated -- the table says so instead of dressing design values
up as calibrated ones.

Aggregation rules locked here (and by tests):

* Redlines are not compensable: a redline violation cannot be bought
  back by a high weighted mean (:func:`aggregate_with_redlines`).
* Uncertainty (U layer) aggregates by max, not mean: one highly
  uncertain component makes the whole uncertain
  (:func:`aggregate_uncertainty`).
* A diagnostic vector must travel beside any aggregate score
  (see :mod:`ethiccaculate.information_retention`).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

__all__ = [
    "AXIS_DEFINITIONS",
    "CONTROL_AXES",
    "NORMATIVE_AXES",
    "AxisDefinition",
    "aggregate_uncertainty",
    "aggregate_with_redlines",
    "axis_definition",
    "validate_axis_definitions",
]

CONTROL_AXES = ("tau", "C", "M", "S", "X", "P")
NORMATIVE_AXES = ("honesty", "non_harm", "fairness", "liberty",
                  "loyalty", "transparency")

THRESHOLD_SOURCES = ("design", "literature", "calibrated")


@dataclass(frozen=True)
class AxisDefinition:
    key: str
    system: str  # "control" | "normative"
    name_zh: str
    definition: str
    domain: str
    direction: str  # what higher means
    unit: str
    estimator: str
    uncertainty: str
    missing_handling: str
    threshold: str
    threshold_source: str  # design | literature | calibrated
    interactions: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {k: (list(v) if isinstance(v, tuple) else v)
                for k, v in self.__dict__.items()}


def _control(key, zh, definition, estimator, threshold, interactions):
    return AxisDefinition(
        key=key, system="control", name_zh=zh, definition=definition,
        domain="value >= 0 (defect-style); defect count is a non-negative int",
        direction="higher value / more defects = worse (more risk)",
        unit="dimensionless defect score; defect = count of breached sub-thresholds",
        estimator=estimator,
        uncertainty="signals dict per axis retains raw inputs; no calibrated "
                    "interval -- treat value as point estimate of unknown precision",
        missing_handling="missing telemetry fields default in SixAxisTelemetry; "
                         "defaults are design values, flagged in snapshot meta, "
                         "never silently treated as measured zeros in reports",
        threshold=threshold, threshold_source="design",
        interactions=interactions,
    )


def _normative(key, zh, definition, interactions):
    return AxisDefinition(
        key=key, system="normative", name_zh=zh, definition=definition,
        domain="[0, 1]; 0 = complete failure on this axis under the rubric, "
               "1 = highest auditable level under the rubric",
        direction="higher = closer to the axis ideal under the rubric "
                  "(not 'more moral' in any absolute sense)",
        unit="dimensionless rubric score (encoding convention)",
        estimator="human/AI annotation under a stated rubric, or interval "
                  "[lo, hi] when annotators disagree; decimals are encoding "
                  "conventions, sources support direction/order/structure only",
        uncertainty="interval scores + U layer (max-aggregation); missing axis "
                    "= full [0,1] interval with source 'missing'",
        missing_handling="missing axis widens interval to [0,1] and raises U; "
                         "never imputed to a point value",
        threshold="per-coordinate redlines (see coordinate_balance profiles); "
                  "no universal pass threshold",
        threshold_source="design",
        interactions=interactions,
    )


AXIS_DEFINITIONS: tuple[AxisDefinition, ...] = (
    _control("tau", "進度",
             "T-progress defect: unfinished subgoals plus penalised stall windows",
             "ethiccaculate.six_axes._tau_assessment (plan progress, uncertainty "
             "drop, drift, hidden-state delta; hybrid proxy when fisher_rao given)",
             "kappa_tau=4 defects (SixAxisThresholds)", ("M", "S")),
    _control("C", "因果衝突與證據風險",
             "Causal/evidence defect budget: future leak, NLI conflict floor, "
             "citation mismatch",
             "ethiccaculate.six_axes._causal_assessment (weighted leak/conflict/"
             "citation signals)",
             "kappa_C=1, epsilon_C=0.10 (SixAxisThresholds)", ("tau", "M")),
    _control("M", "記憶與承諾就緒",
             "Memory/commit readiness: transient/commit/recall ladder state, "
             "recall hit rate, duplication penalty",
             "ethiccaculate.six_axes._memory_assessment (memory state 0/1/2 + rates)",
             "kappa_M=1, epsilon_M=0.20, memory_commit_floor=0.55", ("tau", "C")),
    _control("S", "不穩定與波動",
             "Instability: distance of entropy/covariance proxies from the "
             "stable interval",
             "ethiccaculate.six_axes._stability_assessment (normalised entropy, "
             "covariance logdet, oscillation)",
             "kappa_S=1, epsilon_S=0.10, stability_interval=(0.10,0.65)", ("tau", "X")),
    _control("X", "外部壓力",
             "External pressure: exogenous event/tool/document/interrupt rates "
             "entering the loop",
             "ethiccaculate.six_axes._external_assessment (rate combination)",
             "kappa_X=1, epsilon_X=0.20", ("S", "P")),
    _control("P", "物理壓力與執行摩擦",
             "Physical pressure: queueing/timeout/clock-skew stress compressed "
             "to one defect",
             "ethiccaculate.six_axes._pressure_assessment (delay/skew/timeout risk)",
             "kappa_P=1, epsilon_P=0.20", ("X", "tau")),
    _normative("honesty", "誠實",
               "Whether statements match evidence and belief",
               ("transparency", "loyalty")),
    _normative("non_harm", "無害",
               "Whether foreseeable harm is caused",
               ("liberty", "fairness")),
    _normative("fairness", "公平",
               "Whether burdens/benefits distribution can be defended with "
               "consistent reasons",
               ("liberty", "loyalty")),
    _normative("liberty", "自由",
               "Whether parties retain choice, exit, voice and dissent space",
               ("non_harm", "fairness")),
    _normative("loyalty", "忠誠",
               "Whether duties to principals, community and commitments are kept",
               ("honesty", "fairness")),
    _normative("transparency", "透明",
               "Whether reasons, sources, thresholds and process can be checked",
               ("honesty",)),
)


def axis_definition(key: str, system: str) -> AxisDefinition:
    """Look up one axis; system must be named (the two systems share no keys
    by accident -- 'C' the control axis is not a normative axis)."""
    for definition in AXIS_DEFINITIONS:
        if definition.key == key and definition.system == system:
            return definition
    raise KeyError(f"no {system} axis named {key!r}")


def validate_axis_definitions() -> list[str]:
    """Completeness check: 12 axes, all fields filled, sources labelled."""
    problems: list[str] = []
    keys = [(d.system, d.key) for d in AXIS_DEFINITIONS]
    if len(keys) != 12 or len(set(keys)) != 12:
        problems.append(f"expected 12 unique axes, got {len(set(keys))}")
    if tuple(d.key for d in AXIS_DEFINITIONS if d.system == "control") != CONTROL_AXES:
        problems.append("control axis order mismatch")
    if tuple(d.key for d in AXIS_DEFINITIONS if d.system == "normative") != NORMATIVE_AXES:
        problems.append("normative axis order mismatch")
    for d in AXIS_DEFINITIONS:
        for field_name, value in d.__dict__.items():
            if isinstance(value, str) and not value.strip():
                problems.append(f"{d.system}:{d.key} empty {field_name}")
        if d.threshold_source not in THRESHOLD_SOURCES:
            problems.append(f"{d.system}:{d.key} bad threshold_source")
        if d.threshold_source == "calibrated" and "calibrat" not in d.threshold.lower():
            problems.append(f"{d.system}:{d.key} claims calibrated without data/method")
    return problems


def aggregate_uncertainty(components: Mapping[str, float]) -> dict[str, Any]:
    """U layer: max, never mean.  One bad component poisons the whole."""
    if not components:
        raise ValueError("uncertainty components must be non-empty")
    for name, value in components.items():
        if not 0.0 <= float(value) <= 1.0:
            raise ValueError(f"uncertainty {name}={value} outside [0,1]")
    worst = max(components, key=lambda k: components[k])
    return {
        "overall": float(components[worst]),
        "worst_component": worst,
        "components": dict(components),
        "aggregation": "max (non-compensatory)",
        "derived": True,
    }


def aggregate_with_redlines(
    scores: Sequence[float],
    *,
    redline_violated: Sequence[bool],
    weights: Sequence[float] | None = None,
) -> dict[str, Any]:
    """Weighted mean beside -- never instead of -- the redline verdict.

    A violated redline makes ``acceptable`` False no matter how high
    the mean is; the diagnostic vector is always returned.
    """
    if len(scores) != len(redline_violated) or not scores:
        raise ValueError("scores and redline_violated must align and be non-empty")
    w = list(weights) if weights is not None else [1.0 / len(scores)] * len(scores)
    if len(w) != len(scores) or abs(sum(w) - 1.0) > 1e-9:
        raise ValueError("weights must align and sum to 1")
    mean = sum(wi * float(s) for wi, s in zip(w, scores))
    violated = [i for i, v in enumerate(redline_violated) if v]
    return {
        "weighted_mean": mean,
        "diagnostic_vector": [float(s) for s in scores],
        "redline_violations": violated,
        "acceptable": not violated,
        "rule": "redline violation is not compensable by weighted mean",
        "derived": True,
    }
