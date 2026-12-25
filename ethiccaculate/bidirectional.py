"""Bidirectional verification -- minimal prototype.

Implements a small, stdlib-only slice of the bidirectional
verification engine in section 5.2 of the Calculative Constitution
v0.4 whitepaper, plus the information-loss accounting of section 4.6:

* forward trace: replay derivation steps in order, checking that each
  step's inputs are available (source inputs or earlier outputs) and
  that its rule version is current when a current-version set is given;
* reverse trace: walk from a conclusion back through the steps that
  produced it to the source inputs, reporting gaps and cycles;
* projection information loss: for ``y = W x``, report the numerical
  rank of ``W``, a reconstruction ``x_hat``, the error
  ``||x - x_hat||_2``, and whether the projection is irreversible;
* B-C-G scalarisation demo: ``f = B + C + G - 1`` (spec eq. 10) maps
  distinct vectors to the same scalar; collisions in a sample are
  detected and grouped;
* counterexample search: run an invariant over a finite candidate set
  and report violations.

Honest boundaries: this is a prototype, not a proof.  Traces check the
*recorded* step graph, not whether the steps themselves are sound;
rank is a numerical estimate that depends on the tolerance; a zero
reconstruction error for one ``x`` does not make a rank-deficient
projection reversible; finding no counterexample in a finite set
proves nothing about inputs outside the set.  Following chapter 8,
an empty check reports ``"not_executed"`` and never counts as a pass.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from math import isfinite, sqrt
from typing import Callable, Iterable, Sequence, TypeVar

T = TypeVar("T")

Vector = tuple[float, ...]
Matrix = tuple[Vector, ...]


# ---------------------------------------------------------------------------
# Forward / reverse trace (spec 5.2)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TraceStep:
    """One recorded derivation step: ``inputs`` -> ``output``.

    ``rule_version`` records which version of the rule produced the
    output; ``evidence`` lists evidence ids the step relied on (kept
    for the record; this prototype does not verify entailment).
    """

    step_id: str
    output: str
    inputs: tuple[str, ...] = ()
    rule_version: str = ""
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class ForwardTraceResult:
    status: str  # "pass" | "fail" | "not_executed"
    checked_steps: int
    produced: tuple[str, ...]
    failures: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return self.status == "pass"


@dataclass(frozen=True)
class ReverseTraceResult:
    status: str  # "pass" | "fail" | "not_executed"
    conclusion: str
    reached_steps: tuple[str, ...]
    source_inputs_used: tuple[str, ...]
    gaps: tuple[str, ...]
    failures: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return self.status == "pass"


@dataclass(frozen=True)
class BidirectionalResult:
    status: str  # "pass" | "fail" | "not_executed"
    forward: ForwardTraceResult
    reverse: ReverseTraceResult
    failures: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return self.status == "pass"


def forward_trace(
    steps: Sequence[TraceStep],
    source_inputs: Iterable[str],
    *,
    current_rule_versions: Iterable[str] | None = None,
) -> ForwardTraceResult:
    """Replay ``steps`` in order from ``source_inputs``.

    A step fails if any input is neither a source input nor produced
    by an earlier step, if its ``step_id`` repeats, or -- when
    ``current_rule_versions`` is given -- if its rule version is not
    in that set (spec 5.2: rule version must be current).  Failures
    are collected, not raised, so one bad step does not hide others;
    a failed step's output is still recorded as produced so downstream
    failures stay attributable to their own step.  No steps at all is
    ``"not_executed"``, not a pass (chapter 8).
    """
    if not steps:
        return ForwardTraceResult(
            status="not_executed",
            checked_steps=0,
            produced=(),
            failures=("no steps supplied; forward trace not executed",),
        )
    current = (
        None if current_rule_versions is None else set(current_rule_versions)
    )
    available = set(source_inputs)
    seen_ids: set[str] = set()
    produced: list[str] = []
    failures: list[str] = []
    for step in steps:
        if step.step_id in seen_ids:
            failures.append(f"duplicate step_id {step.step_id!r}")
        seen_ids.add(step.step_id)
        missing = [name for name in step.inputs if name not in available]
        if missing:
            failures.append(
                f"step {step.step_id!r}: inputs not available: "
                + ", ".join(repr(name) for name in missing)
            )
        if current is not None and step.rule_version not in current:
            failures.append(
                f"step {step.step_id!r}: rule_version "
                f"{step.rule_version!r} is not current"
            )
        available.add(step.output)
        produced.append(step.output)
    return ForwardTraceResult(
        status="fail" if failures else "pass",
        checked_steps=len(steps),
        produced=tuple(produced),
        failures=tuple(failures),
    )


def reverse_trace(
    steps: Sequence[TraceStep],
    conclusion: str,
    source_inputs: Iterable[str],
) -> ReverseTraceResult:
    """Trace ``conclusion`` back to ``source_inputs`` through ``steps``.

    Walks producer edges from the conclusion; every leaf reached must
    be a declared source input, otherwise it is reported as a gap
    (spec 5.2: chain complete, or the gap is shown).  Cycles and a
    conclusion that nothing produced and that is not itself a source
    input are failures.  No steps at all is ``"not_executed"``.
    """
    if not steps:
        return ReverseTraceResult(
            status="not_executed",
            conclusion=conclusion,
            reached_steps=(),
            source_inputs_used=(),
            gaps=(conclusion,),
            failures=("no steps supplied; reverse trace not executed",),
        )
    sources = set(source_inputs)
    producer: dict[str, TraceStep] = {}
    failures: list[str] = []
    for step in steps:
        if step.output in producer:
            failures.append(
                f"output {step.output!r} produced by more than one step "
                f"({producer[step.output].step_id!r}, {step.step_id!r})"
            )
        producer.setdefault(step.output, step)

    reached: list[str] = []
    used_sources: list[str] = []
    gaps: list[str] = []
    visited: set[str] = set()
    stack: list[tuple[str, tuple[str, ...]]] = [(conclusion, ())]
    while stack:
        name, path = stack.pop()
        if name in path:
            failures.append(
                "cycle in derivation graph: "
                + " -> ".join((*path, name))
            )
            continue
        if name in visited:
            continue
        visited.add(name)
        step = producer.get(name)
        if step is None:
            if name in sources:
                used_sources.append(name)
            else:
                gaps.append(name)
            continue
        reached.append(step.step_id)
        for parent in step.inputs:
            stack.append((parent, (*path, name)))
    if gaps:
        failures.append(
            "conclusion does not trace back to source inputs; gaps: "
            + ", ".join(repr(gap) for gap in gaps)
        )
    return ReverseTraceResult(
        status="fail" if failures else "pass",
        conclusion=conclusion,
        reached_steps=tuple(reached),
        source_inputs_used=tuple(sorted(used_sources)),
        gaps=tuple(gaps),
        failures=tuple(failures),
    )


def verify_bidirectional(
    steps: Sequence[TraceStep],
    source_inputs: Iterable[str],
    conclusion: str,
    *,
    current_rule_versions: Iterable[str] | None = None,
) -> BidirectionalResult:
    """Run forward and reverse traces; both must pass (spec 5.2).

    The two directions meet at the evidence: forward replay shows the
    conclusion *can* be produced from the sources in order, reverse
    trace shows the conclusion *only* rests on those sources.  Either
    direction failing, or not executing, keeps the whole check from
    passing.
    """
    sources = tuple(source_inputs)
    forward = forward_trace(
        steps, sources, current_rule_versions=current_rule_versions
    )
    reverse = reverse_trace(steps, conclusion, sources)
    failures = tuple(
        [f"forward: {failure}" for failure in forward.failures]
        + [f"reverse: {failure}" for failure in reverse.failures]
    )
    if "not_executed" in (forward.status, reverse.status):
        status = "not_executed"
    elif forward.passed and reverse.passed:
        status = "pass"
    else:
        status = "fail"
    return BidirectionalResult(
        status=status, forward=forward, reverse=reverse, failures=failures
    )


# ---------------------------------------------------------------------------
# Projection information loss (spec 4.6, eq. 9)
# ---------------------------------------------------------------------------


def _validate_matrix(matrix: Sequence[Sequence[float]]) -> Matrix:
    rows = tuple(tuple(float(value) for value in row) for row in matrix)
    if not rows or not rows[0]:
        raise ValueError("matrix must have at least one row and one column")
    width = len(rows[0])
    if any(len(row) != width for row in rows):
        raise ValueError("matrix rows must all have the same length")
    if any(not isfinite(value) for row in rows for value in row):
        raise ValueError("matrix entries must be finite")
    return rows


def _validate_vector(vector: Sequence[float], length: int, name: str) -> Vector:
    values = tuple(float(value) for value in vector)
    if len(values) != length:
        raise ValueError(f"{name} must have length {length}, got {len(values)}")
    if any(not isfinite(value) for value in values):
        raise ValueError(f"{name} entries must be finite")
    return values


def matrix_rank(matrix: Sequence[Sequence[float]], *, tol: float = 1e-9) -> int:
    """Numerical rank estimate via Gaussian elimination with pivoting.

    This is an estimate, not an exact rank: entries at or below
    ``tol`` in magnitude are treated as zero, so a matrix that is
    merely *nearly* rank-deficient can be reported either way
    depending on ``tol``.  Callers who care must state their ``tol``.
    """
    rows = [list(row) for row in _validate_matrix(matrix)]
    n_rows, n_cols = len(rows), len(rows[0])
    rank = 0
    for col in range(n_cols):
        pivot = max(range(rank, n_rows), key=lambda r: abs(rows[r][col]),
                    default=None)
        if pivot is None or abs(rows[pivot][col]) <= tol:
            continue
        rows[rank], rows[pivot] = rows[pivot], rows[rank]
        pivot_value = rows[rank][col]
        for r in range(n_rows):
            if r != rank and rows[r][col] != 0.0:
                factor = rows[r][col] / pivot_value
                rows[r] = [
                    value - factor * pivot_entry
                    for value, pivot_entry in zip(rows[r], rows[rank])
                ]
        rank += 1
        if rank == n_rows:
            break
    return rank


def _particular_solution(
    matrix: Matrix, rhs: Vector, *, tol: float
) -> Vector:
    """One solution of ``matrix @ x = rhs`` (free variables set to 0).

    Assumes the system is consistent, which holds for the use here
    (``rhs`` is a projection of some ``x``).  When the matrix is
    rank-deficient the solution is not unique; returning one
    particular preimage is exactly how the information loss shows up
    as reconstruction error.
    """
    n_rows, n_cols = len(matrix), len(matrix[0])
    rows = [list(matrix[r]) + [rhs[r]] for r in range(n_rows)]
    pivot_cols: list[int] = []
    rank = 0
    for col in range(n_cols):
        pivot = max(range(rank, n_rows), key=lambda r: abs(rows[r][col]),
                    default=None)
        if pivot is None or abs(rows[pivot][col]) <= tol:
            continue
        rows[rank], rows[pivot] = rows[pivot], rows[rank]
        pivot_value = rows[rank][col]
        rows[rank] = [value / pivot_value for value in rows[rank]]
        for r in range(n_rows):
            if r != rank and rows[r][col] != 0.0:
                factor = rows[r][col]
                rows[r] = [
                    value - factor * pivot_entry
                    for value, pivot_entry in zip(rows[r], rows[rank])
                ]
        pivot_cols.append(col)
        rank += 1
        if rank == n_rows:
            break
    solution = [0.0] * n_cols
    for row_index, col in enumerate(pivot_cols):
        solution[col] = rows[row_index][n_cols]
    return tuple(solution)


@dataclass(frozen=True)
class ProjectionLoss:
    """Information-loss report for one projection ``y = W x``.

    ``irreversible`` is a property of ``W`` (rank below the input
    dimension: distinct inputs share an output, and no later
    transform can recover what was dropped).  ``reconstruction_error``
    is a property of this particular ``x``; it can be zero even for an
    irreversible projection when ``x`` happens to lie in the row
    space, so the two fields must be read together.
    """

    input_dim: int
    output_dim: int
    rank: int
    nullity: int
    projected: Vector
    reconstruction: Vector
    reconstruction_error: float
    relative_error: float
    irreversible: bool
    lossy_for_this_input: bool


def projection_information_loss(
    matrix: Sequence[Sequence[float]],
    vector: Sequence[float],
    *,
    tol: float = 1e-9,
) -> ProjectionLoss:
    """Project ``vector`` through ``matrix`` and measure what is lost.

    Reports rank/nullity of the matrix, the projection, one
    reconstruction (a particular preimage, free variables zero), and
    ``||x - x_hat||_2`` (spec eq. 9).  ``relative_error`` divides by
    ``||x||_2`` and is 0.0 when ``x`` is the zero vector.
    """
    w = _validate_matrix(matrix)
    x = _validate_vector(vector, len(w[0]), "vector")
    projected = tuple(
        sum(entry * value for entry, value in zip(row, x)) for row in w
    )
    reconstruction = _particular_solution(w, projected, tol=tol)
    error = sqrt(
        sum((value - rebuilt) ** 2 for value, rebuilt in zip(x, reconstruction))
    )
    norm = sqrt(sum(value * value for value in x))
    rank = matrix_rank(w, tol=tol)
    return ProjectionLoss(
        input_dim=len(x),
        output_dim=len(w),
        rank=rank,
        nullity=len(x) - rank,
        projected=projected,
        reconstruction=reconstruction,
        reconstruction_error=error,
        relative_error=error / norm if norm > 0.0 else 0.0,
        irreversible=rank < len(x),
        lossy_for_this_input=error > tol,
    )


# ---------------------------------------------------------------------------
# B-C-G scalarisation loss demo (spec 4.6, eq. 10)
# ---------------------------------------------------------------------------


def bcg_scalar(b: float, c: float, g: float) -> float:
    """Pure scalarisation ``f = B + C + G - 1`` (spec eq. 10)."""
    values = (float(b), float(c), float(g))
    if any(not isfinite(value) for value in values):
        raise ValueError("B, C, G must be finite")
    return values[0] + values[1] + values[2] - 1.0


@dataclass(frozen=True)
class BcgCollisionGroup:
    """Distinct (B, C, G) vectors that scalarise to the same value."""

    scalar: float
    members: tuple[tuple[float, float, float], ...]


@dataclass(frozen=True)
class BcgScalarizationLoss:
    """Collision report for a sample of (B, C, G) vectors.

    ``many_to_one_in_principle`` is always true for a map from
    R^3 to R of this form; a sample with no observed collision does
    not make the scalarisation reversible, it only means this sample
    did not exhibit the loss.
    """

    n_samples: int
    n_distinct_vectors: int
    n_distinct_scalars: int
    collision_groups: tuple[BcgCollisionGroup, ...]
    many_to_one_in_principle: bool = True

    @property
    def has_collisions(self) -> bool:
        return bool(self.collision_groups)


def detect_bcg_collisions(
    samples: Iterable[Sequence[float]], *, tol: float = 1e-9
) -> BcgScalarizationLoss:
    """Group distinct (B, C, G) vectors by their scalar ``B + C + G - 1``.

    Two vectors collide when they differ (beyond ``tol`` in some
    component) but their scalars agree within ``tol``: after
    scalarisation they are indistinguishable, which is the
    information loss spec 4.6 warns against.  Exact duplicate vectors
    are de-duplicated first and never count as a collision.
    """
    vectors: list[tuple[float, float, float]] = []
    n_samples = 0
    for sample in samples:
        n_samples += 1
        values = tuple(float(value) for value in sample)
        if len(values) != 3:
            raise ValueError(
                f"each sample must be a (B, C, G) triple, got {sample!r}"
            )
        if any(not isfinite(value) for value in values):
            raise ValueError("B, C, G must be finite")
        if not any(
            all(abs(a - b) <= tol for a, b in zip(values, known))
            for known in vectors
        ):
            vectors.append(values)  # type: ignore[arg-type]

    by_scalar: list[BcgCollisionGroup] = []
    distinct_scalars: list[float] = []
    for vector in vectors:
        scalar = bcg_scalar(*vector)
        for index, known in enumerate(distinct_scalars):
            if abs(scalar - known) <= tol:
                group = by_scalar[index]
                by_scalar[index] = BcgCollisionGroup(
                    scalar=group.scalar, members=(*group.members, vector)
                )
                break
        else:
            distinct_scalars.append(scalar)
            by_scalar.append(BcgCollisionGroup(scalar=scalar, members=(vector,)))
    collisions = tuple(group for group in by_scalar if len(group.members) > 1)
    return BcgScalarizationLoss(
        n_samples=n_samples,
        n_distinct_vectors=len(vectors),
        n_distinct_scalars=len(distinct_scalars),
        collision_groups=collisions,
    )


def bcg_scalarization_demo() -> BcgScalarizationLoss:
    """Smallest demonstration: (1, 0, 0) and (0, 1, 0) both map to 0.

    Two different states -- all B versus all C -- become the same
    scalar, and nothing downstream can tell them apart again.
    """
    return detect_bcg_collisions([(1.0, 0.0, 0.0), (0.0, 1.0, 0.0),
                                  (0.0, 0.0, 1.0)])


# ---------------------------------------------------------------------------
# Counterexample search (spec 5.2)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CounterexampleSearchResult:
    """Outcome of searching a finite candidate set for invariant breaks.

    ``status`` is ``"fail"`` when a counterexample (or an invariant
    error) was found, ``"pass"`` when every candidate was checked and
    held, ``"not_executed"`` when there were no candidates, and
    ``"inconclusive"`` when ``limit`` stopped the search early.  A
    ``"pass"`` covers only the candidates actually checked; it is
    evidence about that set, not a proof of the invariant.
    """

    status: str
    checked: int
    counterexamples: tuple[object, ...]
    errors: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return self.status == "pass"


def search_counterexamples(
    invariant: Callable[[T], bool],
    candidates: Iterable[T],
    *,
    limit: int | None = None,
    stop_at_first: bool = False,
) -> CounterexampleSearchResult:
    """Check ``invariant`` over ``candidates`` and collect violations.

    ``invariant(candidate)`` returning false marks a counterexample;
    raising an exception also counts as a violation (recorded in
    ``errors``) rather than crashing the search -- a checker that dies
    on the interesting input is worse than one that reports it.
    """
    if limit is not None and limit < 0:
        raise ValueError("limit must be non-negative or None")
    checked = 0
    counterexamples: list[object] = []
    errors: list[str] = []
    truncated = False
    for candidate in candidates:
        if limit is not None and checked >= limit:
            truncated = True
            break
        checked += 1
        try:
            holds = invariant(candidate)
        except Exception as exc:  # noqa: BLE001 - reported, not hidden
            counterexamples.append(candidate)
            errors.append(f"{candidate!r}: {type(exc).__name__}: {exc}")
        else:
            if not holds:
                counterexamples.append(candidate)
        if stop_at_first and counterexamples:
            break
    if checked == 0 and not counterexamples:
        status = "not_executed"
    elif counterexamples:
        status = "fail"
    elif truncated:
        status = "inconclusive"
    else:
        status = "pass"
    return CounterexampleSearchResult(
        status=status,
        checked=checked,
        counterexamples=tuple(counterexamples),
        errors=tuple(errors),
    )


def grid_candidates(axes: Sequence[Sequence[T]]) -> Iterable[tuple[T, ...]]:
    """Cartesian product of per-axis values, for grid counterexample search."""
    return product(*axes)
