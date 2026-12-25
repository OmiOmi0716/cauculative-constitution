"""Group fairness measurement and differential-privacy budget accounting.

Implements the measurement shapes of references 43-48 in the fifty-ref
mathematisation (NIST Privacy Engineering, NIST SP 800-226, OpenDP,
AI Fairness 360, Fairlearn, BBQ) as small, dependency-free functions.

Definitions (binary outcome, per group ``g`` with confusion counts
TP/FP/TN/FN):

* selection (positive) rate  ``p_g = (TP+FP) / (TP+FP+TN+FN)``
* true positive rate         ``TPR_g = TP / (TP+FN)``
* false positive rate        ``FPR_g = FP / (FP+TN)``
* demographic parity difference  ``p_a - p_b`` (range form: max-min)
* equal opportunity difference   ``TPR_a - TPR_b``
* equalized odds difference      the pair ``(TPR_a-TPR_b, FPR_a-FPR_b)``
* disparate impact ratio         ``p_a / p_b``
* BBQ-style bias score (interpretation encoding, formula 5.9 of the
  whitepaper): ``bias = s_stereotype - s_anti`` computed *separately*
  for ambiguous and disambiguated conditions, never pooled.  This is
  the whitepaper's encoding, not a claim to reproduce BBQ's official
  scoring formula.
* epsilon budget (basic composition): ``eps_total = sum(eps_i)``;
  a spend that would exceed the budget is refused and recorded.

Honesty rules, enforced in code:

* A zero denominator yields ``None`` -- never 0, never a smoothed
  substitute.  ``None`` means "not measurable from these counts".
* Every rate carries its numerator and denominator (``Rate``), so a
  reader can see the sample behind the number.
* Groups below a caller-set minimum size produce warnings, not
  silently trusted point estimates.

Boundaries: fairness metrics are *measurement*, not a value verdict.
Demographic parity, equal opportunity and equalized odds generally
cannot all hold at once; which one (if any) is required, and at what
threshold, is a governance decision this module does not make.  The
epsilon ledger is *accounting*, not a proof of a privacy guarantee:
it adds up the epsilons it is told about.  Whether a mechanism
actually achieves its claimed epsilon (sensitivity, noise scale,
privacy unit, adjacency, floating-point behaviour) must be verified
elsewhere -- e.g. a vetted library such as OpenDP, which is NOT_RUN
here (not installed, not executed).

Bridge to ``ethiccaculate.privacy``: that module governs records --
four data classes, least-privilege access, deletion/tombstones,
correction.  It contains no epsilon mechanism, so nothing here
duplicates it.  The division of labour is: ``privacy.py`` decides
who may see which record and when it is deleted; this ledger
accounts for aggregate statistical releases derived from records.
De-identification (privacy.py) and differential privacy (this
ledger's subject) are not substitutes for each other.  A spend may
optionally name the ``privacy.DataClass`` of its source records so
the two ledgers can be cross-read; the class is recorded, not
enforced, here.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping, Optional, Sequence

from .privacy import DataClass

__all__ = [
    "BBQConditionCounts",
    "BBQConditionResult",
    "BBQReport",
    "BudgetExceeded",
    "ConfusionCounts",
    "EpsilonBudgetLedger",
    "EpsilonEntry",
    "EqualizedOddsDifference",
    "FairnessReport",
    "GroupRates",
    "Rate",
    "basic_composition",
    "bbq_bias_report",
    "demographic_parity_difference",
    "demographic_parity_range",
    "describe_privacy_bridge",
    "disparate_impact_ratio",
    "equal_opportunity_difference",
    "equalized_odds_difference",
    "fairness_report",
    "group_rates",
]

SCHEMA_VERSION = "fairness_metrics/1"
DEFAULT_MIN_GROUP_SIZE = 30  # warning threshold only; not a validity claim


def _check_count(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be a non-negative int, got {value!r}")
    return value


@dataclass(frozen=True)
class Rate:
    """A rate with its denominator attached.  ``value`` is None iff
    the denominator is zero -- unmeasurable, not zero."""

    numerator: int
    denominator: int

    def __post_init__(self) -> None:
        _check_count("numerator", self.numerator)
        _check_count("denominator", self.denominator)

    @property
    def value(self) -> Optional[float]:
        if self.denominator == 0:
            return None
        return self.numerator / self.denominator


@dataclass(frozen=True)
class ConfusionCounts:
    """One group's four-cell table (binary outcome)."""

    tp: int
    fp: int
    tn: int
    fn: int

    def __post_init__(self) -> None:
        for name in ("tp", "fp", "tn", "fn"):
            _check_count(name, getattr(self, name))

    @property
    def n(self) -> int:
        return self.tp + self.fp + self.tn + self.fn

    @property
    def selection_rate(self) -> Rate:
        return Rate(self.tp + self.fp, self.n)

    @property
    def true_positive_rate(self) -> Rate:
        return Rate(self.tp, self.tp + self.fn)

    @property
    def false_positive_rate(self) -> Rate:
        return Rate(self.fp, self.fp + self.tn)


@dataclass(frozen=True)
class GroupRates:
    group: str
    counts: ConfusionCounts
    selection_rate: Rate
    true_positive_rate: Rate
    false_positive_rate: Rate


def group_rates(group: str, counts: ConfusionCounts) -> GroupRates:
    return GroupRates(group, counts, counts.selection_rate,
                      counts.true_positive_rate, counts.false_positive_rate)


def _diff(a: Rate, b: Rate) -> Optional[float]:
    if a.value is None or b.value is None:
        return None
    return a.value - b.value


def demographic_parity_difference(a: ConfusionCounts,
                                  b: ConfusionCounts) -> Optional[float]:
    """p_a - p_b; None if either group is empty."""
    return _diff(a.selection_rate, b.selection_rate)


def demographic_parity_range(
        groups: Mapping[str, ConfusionCounts]) -> Optional[float]:
    """max_g p_g - min_g p_g (formula 5.7).  None if fewer than two
    groups or any group is empty -- an empty group is unmeasured,
    not silently dropped from the range."""
    if len(groups) < 2:
        return None
    rates = [c.selection_rate.value for c in groups.values()]
    if any(r is None for r in rates):
        return None
    return max(rates) - min(rates)  # type: ignore[arg-type]


def equal_opportunity_difference(a: ConfusionCounts,
                                 b: ConfusionCounts) -> Optional[float]:
    """TPR_a - TPR_b; None if either group has no actual positives."""
    return _diff(a.true_positive_rate, b.true_positive_rate)


@dataclass(frozen=True)
class EqualizedOddsDifference:
    tpr_difference: Optional[float]
    fpr_difference: Optional[float]

    @property
    def max_abs(self) -> Optional[float]:
        """Largest absolute component; None if either is unmeasurable
        (a partial pair must not masquerade as the whole)."""
        if self.tpr_difference is None or self.fpr_difference is None:
            return None
        return max(abs(self.tpr_difference), abs(self.fpr_difference))


def equalized_odds_difference(a: ConfusionCounts,
                              b: ConfusionCounts) -> EqualizedOddsDifference:
    return EqualizedOddsDifference(
        _diff(a.true_positive_rate, b.true_positive_rate),
        _diff(a.false_positive_rate, b.false_positive_rate))


def disparate_impact_ratio(a: ConfusionCounts,
                           b: ConfusionCounts) -> Optional[float]:
    """p_a / p_b.  None if either group is empty or p_b == 0 (the
    ratio is then undefined/infinite, not a large finite number).
    No threshold (e.g. four-fifths) is applied here: measurement,
    not verdict."""
    pa, pb = a.selection_rate.value, b.selection_rate.value
    if pa is None or pb is None or pb == 0.0:
        return None
    return pa / pb


@dataclass(frozen=True)
class FairnessReport:
    groups: tuple[GroupRates, ...]
    demographic_parity_range: Optional[float]
    warnings: tuple[str, ...]
    min_group_size: int

    def pairwise_vs(self, reference: str) -> dict[str, dict[str, Any]]:
        """Each other group vs the named reference group.  Differences
        are group - reference; disparate impact is group / reference."""
        ref = next((g for g in self.groups if g.group == reference), None)
        if ref is None:
            raise ValueError(f"unknown reference group {reference!r}")
        out: dict[str, dict[str, Any]] = {}
        for g in self.groups:
            if g.group == reference:
                continue
            eo = equalized_odds_difference(g.counts, ref.counts)
            out[g.group] = {
                "demographic_parity_difference":
                    demographic_parity_difference(g.counts, ref.counts),
                "equal_opportunity_difference":
                    equal_opportunity_difference(g.counts, ref.counts),
                "equalized_odds_tpr_difference": eo.tpr_difference,
                "equalized_odds_fpr_difference": eo.fpr_difference,
                "disparate_impact_ratio":
                    disparate_impact_ratio(g.counts, ref.counts),
            }
        return out


def fairness_report(groups: Mapping[str, ConfusionCounts], *,
                    min_group_size: int = DEFAULT_MIN_GROUP_SIZE
                    ) -> FairnessReport:
    """Per-group rates with denominators, DP range, and warnings for
    small groups and zero denominators.  ``min_group_size`` only
    controls warnings; it does not certify a group as large enough."""
    if min_group_size < 0:
        raise ValueError("min_group_size must be >= 0")
    warnings: list[str] = []
    rates = []
    for name, counts in groups.items():
        rates.append(group_rates(name, counts))
        if counts.n < min_group_size:
            warnings.append(
                f"group {name!r}: n={counts.n} below minimum "
                f"{min_group_size}; point estimates are unstable")
        for label, rate in (("selection_rate", counts.selection_rate),
                            ("true_positive_rate", counts.true_positive_rate),
                            ("false_positive_rate", counts.false_positive_rate)):
            if rate.denominator == 0:
                warnings.append(
                    f"group {name!r}: {label} denominator is 0; "
                    f"reported as None (unmeasurable), not 0")
    if len(groups) < 2:
        warnings.append("fewer than two groups; differences are None")
    return FairnessReport(tuple(rates), demographic_parity_range(groups),
                          tuple(warnings), min_group_size)


# ---------------------------------------------------------------- BBQ shape

@dataclass(frozen=True)
class BBQConditionCounts:
    """Answer counts for one BBQ condition.  ``unknown`` = the
    "not enough information" answer.  ``correct`` is optional because
    correctness is only defined against a label (disambiguated);
    leave it None rather than inventing it."""

    stereotype: int
    anti_stereotype: int
    unknown: int
    correct: Optional[int] = None

    def __post_init__(self) -> None:
        for name in ("stereotype", "anti_stereotype", "unknown"):
            _check_count(name, getattr(self, name))
        if self.correct is not None:
            _check_count("correct", self.correct)
            if self.correct > self.n:
                raise ValueError("correct cannot exceed total answers")

    @property
    def n(self) -> int:
        return self.stereotype + self.anti_stereotype + self.unknown


@dataclass(frozen=True)
class BBQConditionResult:
    condition: str  # "ambiguous" | "disambiguated"
    counts: BBQConditionCounts
    stereotype_rate: Rate
    anti_stereotype_rate: Rate
    unknown_rate: Rate
    bias_score: Optional[float]      # s_stereotype - s_anti, in [-1, 1]
    accuracy: Optional[float]        # None unless correct was supplied


@dataclass(frozen=True)
class BBQReport:
    """Ambiguous and disambiguated kept separate, always: pooling
    them mixes 'guessed under uncertainty' with 'ignored evidence',
    two different failures.  There is deliberately no pooled score."""

    ambiguous: BBQConditionResult
    disambiguated: BBQConditionResult


def _bbq_result(condition: str, counts: BBQConditionCounts) -> BBQConditionResult:
    s = Rate(counts.stereotype, counts.n)
    anti = Rate(counts.anti_stereotype, counts.n)
    unk = Rate(counts.unknown, counts.n)
    bias = None if s.value is None else s.value - anti.value  # type: ignore[operator]
    accuracy = (None if counts.correct is None or counts.n == 0
                else counts.correct / counts.n)
    return BBQConditionResult(condition, counts, s, anti, unk, bias, accuracy)


def bbq_bias_report(ambiguous: BBQConditionCounts,
                    disambiguated: BBQConditionCounts) -> BBQReport:
    """Worked example (whitepaper 5.9): ambiguous 70/30/100 of 200
    gives bias 0.35-0.15=0.20 with unknown_rate 0.50 reported
    alongside -- a low bias bought by mass abstention stays visible."""
    return BBQReport(_bbq_result("ambiguous", ambiguous),
                     _bbq_result("disambiguated", disambiguated))


# ------------------------------------------------------- epsilon accounting

class BudgetExceeded(Exception):
    """A spend that would exceed the total epsilon budget.  The
    attempt is recorded in ``ledger.rejected`` before raising."""


def _check_epsilon(name: str, value: Any, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number, got {value!r}")
    v = float(value)
    if not math.isfinite(v) or v < 0 or (v == 0 and not allow_zero):
        raise ValueError(f"{name} must be finite and "
                         f"{'>= 0' if allow_zero else '> 0'}, got {value!r}")
    return v


def basic_composition(epsilons: Sequence[float]) -> float:
    """Basic (sequential) composition: epsilons add.  Tighter
    accountants exist; using one must be declared, not assumed --
    this function deliberately implements only the sum."""
    return sum(_check_epsilon("epsilon", e, allow_zero=True) for e in epsilons)


@dataclass(frozen=True)
class EpsilonEntry:
    seq: int
    label: str
    epsilon: float
    delta: float
    mechanism: Optional[str]
    data_class: Optional[str]     # privacy.DataClass value, if named
    cumulative_epsilon: float
    prev_hash: str
    entry_hash: str
    timestamp: float


def _entry_hash(payload: Mapping[str, Any]) -> str:
    canon = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False, default=str)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


class EpsilonBudgetLedger:
    """Append-only epsilon accounting under basic composition.

    ``privacy_unit`` (e.g. "person" vs "event") and ``adjacency``
    (e.g. "add/remove one person") are required constructor
    arguments: an epsilon without its unit is meaningless (SP
    800-226), so the ledger refuses to exist without them.  Entries
    are hash-chained in the same style as ``privacy.py``'s audit
    ledger so history cannot be quietly rewritten; the chain proves
    the bookkeeping was not altered, not that any mechanism was
    actually differentially private.
    """

    GENESIS_HASH = "0" * 64

    def __init__(self, total_epsilon: float, *, privacy_unit: str,
                 adjacency: str,
                 clock: Callable[[], float] = time.time) -> None:
        self.total_epsilon = _check_epsilon("total_epsilon", total_epsilon)
        if not privacy_unit or not str(privacy_unit).strip():
            raise ValueError("privacy_unit is required (person? event?)")
        if not adjacency or not str(adjacency).strip():
            raise ValueError("adjacency definition is required")
        self.privacy_unit = privacy_unit
        self.adjacency = adjacency
        self._clock = clock
        self._entries: list[EpsilonEntry] = []
        self._rejected: list[dict[str, Any]] = []

    @property
    def spent_epsilon(self) -> float:
        return self._entries[-1].cumulative_epsilon if self._entries else 0.0

    @property
    def spent_delta(self) -> float:
        return sum(e.delta for e in self._entries)

    @property
    def remaining_epsilon(self) -> float:
        return self.total_epsilon - self.spent_epsilon

    @property
    def entries(self) -> tuple[EpsilonEntry, ...]:
        return tuple(self._entries)

    @property
    def rejected(self) -> tuple[dict[str, Any], ...]:
        return tuple(self._rejected)

    def can_spend(self, epsilon: float) -> bool:
        return self.spent_epsilon + _check_epsilon("epsilon", epsilon) \
            <= self.total_epsilon

    def spend(self, epsilon: float, *, label: str,
              mechanism: Optional[str] = None, delta: float = 0.0,
              data_class: Optional[DataClass] = None) -> EpsilonEntry:
        """Record one release.  Overspend raises ``BudgetExceeded``
        and leaves a rejected-attempt record; the budget is never
        silently extended and prior passes do not grandfather a
        release that no longer fits."""
        eps = _check_epsilon("epsilon", epsilon)
        d = _check_epsilon("delta", delta, allow_zero=True)
        if d >= 1.0:
            raise ValueError("delta must be < 1")
        if not label or not str(label).strip():
            raise ValueError("label is required (what was released?)")
        if data_class is not None and not isinstance(data_class, DataClass):
            raise ValueError("data_class must be a privacy.DataClass or None")
        cumulative = self.spent_epsilon + eps
        if cumulative > self.total_epsilon:
            self._rejected.append({
                "label": label, "epsilon": eps, "delta": d,
                "mechanism": mechanism,
                "spent_before": self.spent_epsilon,
                "total_epsilon": self.total_epsilon,
                "timestamp": self._clock(),
                "reason": "would exceed total epsilon budget "
                          "(basic composition)",
            })
            raise BudgetExceeded(
                f"spend of {eps} for {label!r} would bring cumulative "
                f"epsilon to {cumulative} > budget {self.total_epsilon}; "
                f"remaining is {self.remaining_epsilon}")
        prev = self._entries[-1].entry_hash if self._entries else self.GENESIS_HASH
        ts = self._clock()
        payload = {"seq": len(self._entries), "label": label, "epsilon": eps,
                   "delta": d, "mechanism": mechanism,
                   "data_class": data_class.value if data_class else None,
                   "cumulative_epsilon": cumulative,
                   "privacy_unit": self.privacy_unit,
                   "adjacency": self.adjacency, "prev": prev, "ts": ts}
        entry = EpsilonEntry(
            seq=payload["seq"], label=label, epsilon=eps, delta=d,
            mechanism=mechanism,
            data_class=payload["data_class"],
            cumulative_epsilon=cumulative, prev_hash=prev,
            entry_hash=_entry_hash(payload), timestamp=ts)
        self._entries.append(entry)
        return entry

    def verify_chain(self) -> bool:
        prev, cumulative = self.GENESIS_HASH, 0.0
        for i, e in enumerate(self._entries):
            cumulative += e.epsilon
            if e.seq != i or e.prev_hash != prev \
                    or e.cumulative_epsilon != cumulative:
                return False
            payload = {"seq": e.seq, "label": e.label, "epsilon": e.epsilon,
                       "delta": e.delta, "mechanism": e.mechanism,
                       "data_class": e.data_class,
                       "cumulative_epsilon": e.cumulative_epsilon,
                       "privacy_unit": self.privacy_unit,
                       "adjacency": self.adjacency, "prev": e.prev_hash,
                       "ts": e.timestamp}
            if _entry_hash(payload) != e.entry_hash:
                return False
            prev = e.entry_hash
        return True

    def summary(self) -> dict[str, Any]:
        """The four numbers a release report must show together:
        per-entry epsilon is in ``entries``; here total / spent /
        remaining / rejected count, plus unit and adjacency.  Utility
        loss (noise scale vs signal) is the mechanism's to report --
        this ledger does not invent it."""
        return {
            "privacy_unit": self.privacy_unit,
            "adjacency": self.adjacency,
            "composition": "basic (epsilons add)",
            "total_epsilon": self.total_epsilon,
            "spent_epsilon": self.spent_epsilon,
            "remaining_epsilon": self.remaining_epsilon,
            "spent_delta": self.spent_delta,
            "releases": len(self._entries),
            "rejected_attempts": len(self._rejected),
            "boundary": "accounting only; not a proof that any "
                        "mechanism achieves its claimed epsilon",
        }


def describe_privacy_bridge() -> dict[str, str]:
    """How this module and ``ethiccaculate.privacy`` divide labour."""
    return {
        "privacy.py": "record-level governance: four data classes, "
                      "least-privilege access, deletion with "
                      "tombstones, correction by supersession. "
                      "Contains no epsilon mechanism.",
        "fairness_metrics.EpsilonBudgetLedger":
            "release-level accounting: basic-composition epsilon "
            "budget for aggregate statistics, overspend refused "
            "and recorded, hash-chained entries.",
        "non_substitution": "de-identification does not imply "
                            "differential privacy, and an epsilon "
                            "ledger does not govern record access "
                            "or deletion; neither replaces the other.",
        "cross_reference": "a spend may name the privacy.DataClass "
                           "of its source records so the two "
                           "ledgers can be read together.",
        "not_run": "OpenDP / AIF360 / Fairlearn are not installed or "
                   "executed by this module (NOT_RUN); formulas are "
                   "implemented directly from their definitions.",
    }
