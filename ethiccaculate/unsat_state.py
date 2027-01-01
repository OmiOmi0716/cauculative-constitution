"""UNSAT / ABSTAIN as first-class outcomes for constraint sets.

A constraint set over finite discrete variables has three honest
outcomes, and this module returns all three as data instead of
forcing a "best effort" answer:

* ``SAT`` -- an assignment satisfying every hard constraint and every
  soft constraint that was kept.  Soft constraints that had to be
  dropped are listed in ``dropped_soft``; the assignment is *not*
  claimed to satisfy them.
* ``UNSAT`` -- the hard constraints conflict.  The result carries a
  ``conflict_set`` (ids of an irreducible subset of hard constraints
  that is already unsatisfiable) and ``assignment=None``.  It never
  emits a plausible-looking assignment for an unsatisfiable set.
* ``ABSTAIN`` -- the solver refuses to converge because information
  is insufficient: a constraint references a variable with no domain,
  a domain is empty (cannot distinguish "no value exists" from "the
  domain was not supplied"), a predicate raised instead of answering,
  or the search-node budget ran out.  ``reason`` says which.

Levels are lexicographic: hard constraints are never trimmed, for any
soft gain.  Soft constraints are kept greedily in the order given --
earlier soft constraints are protected before later ones -- and each
dropped one is recorded.  (Greedy-in-order is the defined semantics;
it is not a maximum-weight optimisation.)

Each constraint is one of two forms:

* allowed-set: ``allowed={"x": {1, 2}, "y": {"a"}}`` -- satisfied iff
  every listed variable takes a value in its allowed set;
* predicate: ``predicate=lambda a: a["x"] < a["y"]`` with
  ``variables=("x", "y")`` naming what it reads, so it can be checked
  as soon as those are assigned.  Without ``variables`` the predicate
  is only checked on complete assignments and receives the full
  assignment dict; with ``variables`` it may receive a partial dict
  containing at least those variables.

Worked example (pinned by tests): domains ``x in {1, 2}``; hard
``A: x in {1}``, hard ``B: x in {2}``, hard ``C: y in {"a"}``.
No assignment satisfies A and B together, so the outcome is UNSAT
with ``conflict_set=("A", "B")`` -- C is satisfiable and is *not*
blamed -- and no assignment.

Boundaries, stated plainly:

* This is a small backtracking solver for finite discrete variables,
  **not a general SAT solver**: no clause learning, no propagation
  beyond checking a constraint once its variables are assigned, worst
  case exponential in the number of variables.  It is sized for
  governance-scale constraint sets (tens of variables, small domains);
  the ``max_nodes`` budget converts "too big to decide here" into an
  explicit ABSTAIN instead of a hang or a guess.
* ``conflict_set`` is minimal *by inclusion* (removing any member
  makes the rest satisfiable), computed by deletion.  It is not
  guaranteed minimum-cardinality, and other irreducible conflict sets
  may exist.
* Domains and predicates are taken as given.  A wrong domain yields a
  confidently wrong SAT/UNSAT; validating inputs against the world is
  the caller's job.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Collection, Mapping, Sequence

HARD = "hard"
SOFT = "soft"
LEVELS = (HARD, SOFT)

SAT = "SAT"
UNSAT = "UNSAT"
ABSTAIN = "ABSTAIN"

DEFAULT_MAX_NODES = 100_000


@dataclass(frozen=True)
class Constraint:
    """One named constraint: ``level`` is ``"hard"`` or ``"soft"``.

    Exactly one of ``allowed`` (variable -> allowed values) or
    ``predicate`` (callable on an assignment dict) must be given.
    ``variables`` names what a predicate reads; leave empty to have
    the predicate checked only on complete assignments.
    """

    id: str
    level: str
    allowed: Mapping[str, Collection[Any]] | None = None
    predicate: Callable[[Mapping[str, Any]], bool] | None = None
    variables: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id:
            raise ValueError(f"constraint id must be a non-empty string, got {self.id!r}")
        if self.level not in LEVELS:
            raise ValueError(f"level must be one of {LEVELS}, got {self.level!r}")
        if (self.allowed is None) == (self.predicate is None):
            raise ValueError(
                f"constraint {self.id!r}: give exactly one of allowed / predicate"
            )
        if self.allowed is not None:
            normalised = {
                var: tuple(values) for var, values in self.allowed.items()
            }
            object.__setattr__(self, "allowed", normalised)
        object.__setattr__(self, "variables", tuple(self.variables))

    @property
    def referenced_variables(self) -> tuple[str, ...]:
        """Variables this constraint reads (empty = only decidable when full)."""
        if self.allowed is not None:
            return tuple(self.allowed)
        return self.variables

    def is_satisfied_by(self, assignment: Mapping[str, Any]) -> bool:
        """Check against an assignment containing the referenced variables."""
        if self.allowed is not None:
            return all(
                assignment[var] in values for var, values in self.allowed.items()
            )
        assert self.predicate is not None
        return bool(self.predicate(dict(assignment)))


@dataclass(frozen=True)
class SolveResult:
    """Outcome of :func:`solve`.  Exactly one shape per status:

    * SAT: ``assignment`` set, ``conflict_set`` empty,
      ``dropped_soft`` lists any soft constraints not satisfied.
    * UNSAT: ``assignment`` is None, ``conflict_set`` names an
      irreducible set of conflicting hard constraints.
    * ABSTAIN: ``assignment`` is None, ``conflict_set`` empty,
      ``reason`` states what information was missing.
    """

    status: str
    assignment: dict[str, Any] | None
    conflict_set: tuple[str, ...]
    dropped_soft: tuple[str, ...]
    reason: str
    nodes_explored: int


class _Abstain(Exception):
    """Internal: information insufficient; carries the public reason."""


class _Search:
    """Backtracking over finite domains with a node budget."""

    def __init__(
        self,
        domains: Mapping[str, tuple[Any, ...]],
        max_nodes: int,
    ) -> None:
        self.domains = domains
        self.variables = tuple(domains)
        self.max_nodes = max_nodes
        self.nodes = 0

    def find(self, constraints: Sequence[Constraint]) -> dict[str, Any] | None:
        """First satisfying assignment (domain order), or None if none."""
        return self._extend({}, constraints)

    def _extend(
        self,
        assignment: dict[str, Any],
        constraints: Sequence[Constraint],
    ) -> dict[str, Any] | None:
        self.nodes += 1
        if self.nodes > self.max_nodes:
            raise _Abstain(
                f"search budget of {self.max_nodes} nodes exhausted; "
                "refusing to guess SAT or UNSAT"
            )
        if len(assignment) == len(self.variables):
            # Complete: also decide constraints with no declared variables.
            for constraint in constraints:
                if not constraint.referenced_variables:
                    if not self._holds(constraint, assignment):
                        return None
            return dict(assignment)
        variable = self.variables[len(assignment)]
        for value in self.domains[variable]:
            assignment[variable] = value
            if self._consistent(assignment, constraints):
                result = self._extend(assignment, constraints)
                if result is not None:
                    return result
            del assignment[variable]
        return None

    def _consistent(
        self,
        assignment: Mapping[str, Any],
        constraints: Sequence[Constraint],
    ) -> bool:
        for constraint in constraints:
            referenced = constraint.referenced_variables
            if referenced and all(var in assignment for var in referenced):
                if not self._holds(constraint, assignment):
                    return False
        return True

    def _holds(
        self, constraint: Constraint, assignment: Mapping[str, Any]
    ) -> bool:
        try:
            return constraint.is_satisfied_by(assignment)
        except Exception as exc:  # predicate could not answer
            raise _Abstain(
                f"predicate of constraint {constraint.id!r} raised "
                f"{type(exc).__name__}: {exc}; cannot decide, abstaining"
            ) from exc


def _normalise_domains(
    domains: Mapping[str, Sequence[Any]],
) -> dict[str, tuple[Any, ...]]:
    normalised: dict[str, tuple[Any, ...]] = {}
    for variable, values in domains.items():
        if not isinstance(variable, str) or not variable:
            raise ValueError(f"domain names must be non-empty strings, got {variable!r}")
        if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
            raise ValueError(
                f"domain of {variable!r} must be a sequence of values, "
                f"got {type(values).__name__}"
            )
        deduped: list[Any] = []
        for value in values:
            if value not in deduped:
                deduped.append(value)
        normalised[variable] = tuple(deduped)
    return normalised


def solve(
    constraints: Sequence[Constraint],
    domains: Mapping[str, Sequence[Any]],
    *,
    max_nodes: int = DEFAULT_MAX_NODES,
) -> SolveResult:
    """Decide a constraint set: SAT / UNSAT / ABSTAIN, as documented above.

    ``domains`` maps each variable to its finite sequence of candidate
    values (order is the search order; results are deterministic).
    Hard constraints are never trimmed; soft constraints are kept
    greedily in given order and drops are recorded.
    """
    if isinstance(max_nodes, bool) or not isinstance(max_nodes, int) or max_nodes < 1:
        raise ValueError(f"max_nodes must be an integer >= 1, got {max_nodes!r}")
    constraints = tuple(constraints)
    ids = [c.id for c in constraints]
    if len(set(ids)) != len(ids):
        raise ValueError(f"constraint ids must be unique, got {ids}")
    normalised = _normalise_domains(domains)
    search = _Search(normalised, max_nodes)

    def abstain(reason: str) -> SolveResult:
        return SolveResult(
            status=ABSTAIN,
            assignment=None,
            conflict_set=(),
            dropped_soft=(),
            reason=reason,
            nodes_explored=search.nodes,
        )

    # Information-sufficiency checks come first: refuse to converge on
    # missing domains rather than reporting a spurious UNSAT.
    for variable, values in normalised.items():
        if not values:
            return abstain(
                f"domain of {variable!r} is empty; cannot distinguish "
                "'no value exists' from 'domain not supplied'"
            )
    for constraint in constraints:
        for variable in constraint.referenced_variables:
            if variable not in normalised:
                return abstain(
                    f"constraint {constraint.id!r} references variable "
                    f"{variable!r} with no domain supplied"
                )

    hard = [c for c in constraints if c.level == HARD]
    soft = [c for c in constraints if c.level == SOFT]

    try:
        hard_assignment = search.find(hard)
        if hard_assignment is None:
            conflict = _minimal_conflict(search, hard)
            return SolveResult(
                status=UNSAT,
                assignment=None,
                conflict_set=tuple(c.id for c in conflict),
                dropped_soft=(),
                reason=(
                    "hard constraints conflict; no assignment satisfies "
                    f"{[c.id for c in conflict]} together, and hard "
                    "constraints are never trimmed"
                ),
                nodes_explored=search.nodes,
            )

        # Hard set is satisfiable.  Keep soft constraints greedily in
        # given order (lexicographic: earlier soft protected first).
        kept: list[Constraint] = []
        dropped: list[str] = []
        assignment = hard_assignment
        for constraint in soft:
            trial = search.find(hard + kept + [constraint])
            if trial is None:
                dropped.append(constraint.id)
            else:
                kept.append(constraint)
                assignment = trial
    except _Abstain as exc:
        return abstain(str(exc))

    if dropped:
        reason = (
            "satisfies all hard constraints and kept soft constraints "
            f"{[c.id for c in kept]}; dropped soft {dropped} "
            "(recorded, not claimed satisfied)"
        )
    else:
        reason = "satisfies all hard and soft constraints"
    return SolveResult(
        status=SAT,
        assignment=assignment,
        conflict_set=(),
        dropped_soft=tuple(dropped),
        reason=reason,
        nodes_explored=search.nodes,
    )


def _minimal_conflict(
    search: _Search, hard: Sequence[Constraint]
) -> list[Constraint]:
    """Deletion-based irreducible UNSAT subset of the hard constraints.

    Precondition: ``hard`` itself is unsatisfiable.  Each member of
    the result is load-bearing: removing it makes the rest
    satisfiable.  Minimal by inclusion, not minimum cardinality.
    """
    conflict = list(hard)
    for constraint in hard:
        trial = [c for c in conflict if c is not constraint]
        if trial and search.find(trial) is None:
            conflict = trial
    return conflict
