"""Anti-collusion mechanism-design tools (three small pieces).

Judges/reviewers who can see each other, share a model family, or are
scored by how often things pass will drift toward mutual approval.
This module provides three structural countermeasures as pure
functions:

(a) :func:`falsification_score` -- score a judge by its counterexample
    hit rate, ``caught true violations / all true violations``, never
    by pass rate.  A judge that waves everything through scores 0
    (minus any miss penalty), however high its pass rate is.
(b) :func:`blind_review_payload` -- strip a review input down to an
    allowlist (the artifact and observable evidence), removing author
    identity, previous-round win/loss, consensus summaries, and
    anything else not explicitly allowed.
(c) :func:`effective_independent_votes` -- discount correlated votes:
    ``n_eff = n / (1 + (n - 1) * rho)``.  Ten judges from one family
    are not ten independent votes.  A per-family version sums the
    discounted counts across families.

Boundaries, stated plainly:

* These are *mechanism-design tools*, not validated defences.  No real
  experiment has run them: status **NOT_RUN**.  Whether they reduce
  collusion in any actual judge pool is unmeasured.
* ``rho`` (vote correlation) is an **unmeasured parameter**.  The
  formula is the standard design-effect shape; plugging in a rho does
  not make it the pool's true correlation.  The per-family version
  additionally assumes families are independent of each other and
  share one rho within a family -- both assumptions, not findings.
* The falsification score counts misses, not false alarms: a judge
  that flags *everything* catches every true violation and would
  score 1.  Pairing it with a false-alarm account is the caller's
  job; this module does not hide that gap by inventing one.
* Blind review removes fields; it cannot remove identity leaked
  *inside* kept content (writing style, embedded names in the
  artifact text).  Nested known-identity keys are scrubbed, but the
  artifact itself is passed through as-is.
* A zero denominator yields ``None`` with a reason -- never 0.  "No
  true violations existed" is not "the judge caught nothing".
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from math import isfinite
from typing import Any, Iterable, Mapping

# ---------------------------------------------------------------------------
# (a) Falsification score: hit rate on true violations, not pass rate.
# ---------------------------------------------------------------------------


def _validate_count(name: str, value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{name} must be an integer >= 0, got {value!r}")
    return value


def _validate_nonnegative_finite(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number >= 0, got {value!r}")
    result = float(value)
    if not isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must be finite and >= 0, got {value!r}")
    return result


@dataclass(frozen=True)
class FalsificationScore:
    """Judge score by counterexample hit rate.

    ``hit_rate = caught / total_true_violations`` and
    ``score = hit_rate - miss_penalty * (missed / total)``.
    With the default ``miss_penalty=0`` the score *is* the hit rate;
    raising the penalty makes each miss cost more than the hit it
    forfeits, so a judge that misses everything scores
    ``-miss_penalty`` instead of 0.  When there were no true
    violations the rate is undefined: ``score`` and ``hit_rate`` are
    ``None`` and ``reason`` says why -- never a fabricated 0.
    """

    score: float | None
    hit_rate: float | None
    caught: int
    missed: int
    total_true_violations: int
    miss_penalty: float
    reason: str


def falsification_score(
    caught: int,
    total_true_violations: int,
    *,
    miss_penalty: float = 0.0,
) -> FalsificationScore:
    """Score a judge by true violations caught, not by pass rate.

    ``caught`` is how many of the ``total_true_violations`` (ground
    truth, established independently of this judge) the judge
    flagged.  Example: caught 7 of 10, ``miss_penalty=0.5`` ->
    hit rate 0.7, score 0.7 - 0.5*0.3 = 0.55.
    """
    caught = _validate_count("caught", caught)
    total = _validate_count("total_true_violations", total_true_violations)
    miss_penalty = _validate_nonnegative_finite("miss_penalty", miss_penalty)
    if caught > total:
        raise ValueError(
            f"caught ({caught}) cannot exceed total_true_violations ({total})"
        )
    missed = total - caught
    if total == 0:
        return FalsificationScore(
            score=None,
            hit_rate=None,
            caught=caught,
            missed=missed,
            total_true_violations=total,
            miss_penalty=miss_penalty,
            reason=(
                "no true violations in ground truth; hit rate undefined "
                "(reported as None, not 0)"
            ),
        )
    hit_rate = caught / total
    score = hit_rate - miss_penalty * (missed / total)
    return FalsificationScore(
        score=score,
        hit_rate=hit_rate,
        caught=caught,
        missed=missed,
        total_true_violations=total,
        miss_penalty=miss_penalty,
        reason=(
            f"caught {caught}/{total} true violations; "
            f"score = hit_rate - {miss_penalty:g} * miss_rate"
        ),
    )


# ---------------------------------------------------------------------------
# (b) Blind review payload: allowlist, everything else removed.
# ---------------------------------------------------------------------------

#: Fields a blind reviewer may see: the artifact itself and observable
#: evidence about it.  Author identity, previous-round outcomes,
#: consensus summaries, other reviewers' scores, etc. are absent by
#: construction -- the allowlist is the mechanism, not a denylist of
#: fields someone remembered to forbid.
DEFAULT_REVIEW_ALLOWLIST = frozenset(
    {
        "artifact",
        "artifact_text",
        "code",
        "diff",
        "evidence",
        "observable_evidence",
        "measurements",
        "test_results",
        "output",
    }
)

#: Identity/history keys scrubbed recursively inside kept values, so
#: nesting them under "evidence" does not smuggle them through.
_NESTED_SENSITIVE_KEYS = frozenset(
    {
        "author",
        "author_id",
        "author_name",
        "author_side",
        "creator",
        "owner",
        "reviewer",
        "reviewer_id",
        "previous_round_result",
        "win_loss_history",
        "consensus_summary",
        "consensus",
        "prior_scores",
    }
)


@dataclass(frozen=True)
class BlindReviewPayload:
    """Sanitised review input plus the record of what was removed.

    ``removed_fields`` lists top-level keys dropped by the allowlist
    and dotted paths (``"evidence.author"``) of sensitive keys
    scrubbed inside kept values.  The original payload is not
    mutated, and kept values are deep-copied.
    """

    payload: dict[str, Any]
    kept_fields: tuple[str, ...]
    removed_fields: tuple[str, ...]


def _scrub_nested(value: Any, path: str, removed: list[str]) -> Any:
    if isinstance(value, Mapping):
        cleaned: dict[Any, Any] = {}
        for key, item in value.items():
            if isinstance(key, str) and key in _NESTED_SENSITIVE_KEYS:
                removed.append(f"{path}.{key}")
                continue
            cleaned[key] = _scrub_nested(item, f"{path}.{key}", removed)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [
            _scrub_nested(item, f"{path}[{index}]", removed)
            for index, item in enumerate(value)
        ]
    return copy.deepcopy(value)


def blind_review_payload(
    payload: Mapping[str, Any],
    *,
    allowlist: Iterable[str] = DEFAULT_REVIEW_ALLOWLIST,
) -> BlindReviewPayload:
    """Return only allowlisted fields of ``payload``, recording removals.

    Anything not in ``allowlist`` -- author identity, previous-round
    win/loss, consensus summary, scores, metadata nobody thought of
    yet -- is removed.  Known identity/history keys nested inside
    kept values are scrubbed too and reported by dotted path.
    """
    if not isinstance(payload, Mapping):
        raise ValueError(f"payload must be a mapping, got {type(payload).__name__}")
    allowed = frozenset(allowlist)
    kept: dict[str, Any] = {}
    removed: list[str] = []
    for key, value in payload.items():
        if not isinstance(key, str):
            raise ValueError(f"payload keys must be strings, got {key!r}")
        if key not in allowed:
            removed.append(key)
            continue
        kept[key] = _scrub_nested(value, key, removed)
    return BlindReviewPayload(
        payload=kept,
        kept_fields=tuple(kept),
        removed_fields=tuple(removed),
    )


# ---------------------------------------------------------------------------
# (c) Effective independent votes under correlation rho (unmeasured).
# ---------------------------------------------------------------------------


def _validate_rho(rho: float) -> float:
    if isinstance(rho, bool) or not isinstance(rho, (int, float)):
        raise ValueError(f"rho must be a number in [0, 1], got {rho!r}")
    result = float(rho)
    if not isfinite(result) or not 0.0 <= result <= 1.0:
        raise ValueError(f"rho must be finite and in [0, 1], got {rho!r}")
    return result


def effective_independent_votes(n: int, rho: float) -> float:
    """Effective independent votes ``n / (1 + (n - 1) * rho)``.

    ``rho`` is the assumed pairwise vote correlation -- an
    **unmeasured parameter** the caller supplies, not a quantity this
    module estimates.  Boundaries: ``rho=0`` (independent) returns
    ``n``; ``rho=1`` (perfectly correlated) returns exactly 1 however
    large ``n`` is.  Example: n=10, rho=0.5 -> 10/5.5 = 1.818...
    """
    if isinstance(n, bool) or not isinstance(n, int) or n < 1:
        raise ValueError(f"n must be an integer >= 1, got {n!r}")
    rho = _validate_rho(rho)
    return n / (1.0 + (n - 1) * rho)


def family_vote_breakdown(
    family_counts: Mapping[str, int], rho: float
) -> dict[str, float]:
    """Per-family effective votes: ``{family: n_f / (1 + (n_f-1) rho)}``.

    Assumes one shared within-family correlation ``rho`` (unmeasured)
    and independence *between* families.  Both are modelling
    assumptions stated here, not measured properties of any pool.
    """
    if not isinstance(family_counts, Mapping) or not family_counts:
        raise ValueError("family_counts must be a non-empty mapping family -> count")
    rho = _validate_rho(rho)
    breakdown: dict[str, float] = {}
    for family, count in family_counts.items():
        if not isinstance(family, str) or not family:
            raise ValueError(f"family names must be non-empty strings, got {family!r}")
        breakdown[family] = effective_independent_votes(count, rho)
    return breakdown


def effective_independent_votes_by_family(
    family_counts: Mapping[str, int], rho: float
) -> float:
    """Total effective votes, summing :func:`family_vote_breakdown`.

    Example: ``{"A": 10, "B": 10}`` at rho=1 gives 1 + 1 = 2 -- two
    families, each internally one voice.  At rho=0 it gives 20.
    """
    return sum(family_vote_breakdown(family_counts, rho).values())
