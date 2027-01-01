"""Shared-budget ledger for common resources (execution layer only).

One common resource -- compute, energy, attention, review time, any
quantity both sides draw from the same pool -- with a single cap:

    x_H + x_A <= B

where ``x_H`` is the human side's approved usage, ``x_A`` the AI
side's, and ``B`` the total budget.  Requests arrive one at a time via
:meth:`SharedBudget.allocate`.  While total requests fit under ``B``
everything is approved in full.  Once they do not, approval is
recomputed *lexicographically by priority*: higher-priority requests
are kept first, lower-priority ones are trimmed first, and a new
high-priority request may therefore preempt (trim) an earlier
low-priority approval.  Every trim leaves a ledger entry recording
side, requested, approved, trimmed amount, and reason, so no cut is
silent.

Priority semantics (defined here, nowhere else): ``priority`` is a
finite number; **larger means more protected**.  Ties are broken by
arrival order -- earlier requests are protected before later ones of
equal priority.  Priority is an input the caller supplies; this module
does not decide what deserves priority, and comparing priorities
across unrelated purposes is the caller's responsibility.

Worked example (pinned by tests)::

    budget = SharedBudget("compute-hours", 100)
    budget.allocate("human", 62, priority=1)   # approved 62
    budget.allocate("ai", 38, priority=1)      # approved 38; 62+38 = 100 = B, full
    budget.allocate("ai", 1, priority=1)       # approved 0, trimmed 1: budget full,
                                               # equal priority, later arrival loses
    budget.allocate("human", 10, priority=5)   # approved 10; preempts the later
                                               # priority-1 approval: ai 38 -> 28

Boundaries, stated plainly:

* This is an *execution-layer resource cap*, nothing more.  It is
  deliberately separate from any demand/needs accounting: whether the
  two sides' demands are orthogonal (non-competing) is an **unmeasured
  design premise** of the wider project, and this module neither
  assumes it, tests it, nor records it.  All this ledger knows is
  that approved usage must not exceed ``B``.
* It does not measure actual consumption.  It approves requests; if a
  side actually uses more than approved, only an external meter can
  catch that.
* No release/refund operation: approvals stand for the life of the
  ledger object.  A caller that needs time windows should create one
  ledger per window.
* Amounts are plain floats in whatever unit ``resource`` names; unit
  conversion is the caller's job.  Negative or non-finite inputs raise
  ``ValueError`` rather than being silently clamped.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite

SIDES = ("human", "ai")


def _validate_amount(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number >= 0, got {value!r}")
    result = float(value)
    if not isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must be finite and >= 0, got {value!r}")
    return result


def _validate_priority(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"priority must be a finite number, got {value!r}")
    result = float(value)
    if not isfinite(result):
        raise ValueError(f"priority must be finite, got {value!r}")
    return result


@dataclass(frozen=True)
class LedgerEntry:
    """One recorded trim.  Entries are append-only and never edited.

    ``requested`` is what the allocation originally asked for,
    ``approved`` what it holds after this trim, ``trimmed`` the amount
    cut by this entry (``previous approved - approved``).  An entry is
    written for every allocation whose approved amount goes down,
    including preemptions of earlier approvals.
    """

    sequence: int
    side: str
    priority: float
    requested: float
    approved: float
    trimmed: float
    reason: str


@dataclass(frozen=True)
class AllocationResult:
    """Outcome of one :meth:`SharedBudget.allocate` call.

    ``status`` is ``"approved"`` (in full), ``"trimmed"`` (partially),
    or ``"denied"`` (requested > 0, approved 0).  ``ledger_entries``
    holds every trim this call caused, including preemptions of other
    allocations -- the caller sees the full cost of its request.
    """

    side: str
    requested: float
    approved: float
    trimmed: float
    priority: float
    status: str
    reason: str
    ledger_entries: tuple[LedgerEntry, ...]


@dataclass(frozen=True)
class BudgetUsage:
    """Current approved usage per side against the cap ``total``.

    Invariant: ``human + ai + remaining == total`` and
    ``human + ai <= total`` (up to float rounding).
    """

    resource: str
    total: float
    human: float
    ai: float
    used: float
    remaining: float


@dataclass
class _Allocation:
    sequence: int
    side: str
    requested: float
    priority: float
    approved: float = 0.0


@dataclass
class SharedBudget:
    """Ledger enforcing ``x_H + x_A <= B`` for one common resource."""

    resource: str
    total: float
    _allocations: list[_Allocation] = field(default_factory=list, repr=False)
    _ledger: list[LedgerEntry] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.resource, str) or not self.resource.strip():
            raise ValueError(f"resource must be a non-empty string, got {self.resource!r}")
        self.total = _validate_amount("total", self.total)

    @property
    def ledger(self) -> tuple[LedgerEntry, ...]:
        """All trim entries so far, in the order they happened."""
        return tuple(self._ledger)

    def usage(self) -> BudgetUsage:
        """Approved usage per side and what remains under the cap."""
        human = sum(a.approved for a in self._allocations if a.side == "human")
        ai = sum(a.approved for a in self._allocations if a.side == "ai")
        used = human + ai
        return BudgetUsage(
            resource=self.resource,
            total=self.total,
            human=human,
            ai=ai,
            used=used,
            remaining=max(0.0, self.total - used),
        )

    def allocate(self, side: str, amount: float, priority: float) -> AllocationResult:
        """Request ``amount`` of the resource for ``side`` at ``priority``.

        Larger ``priority`` is protected first; equal priority keeps
        arrival order.  If total requests exceed the budget, approvals
        are recomputed lexicographically and every resulting trim --
        of this request or of preempted earlier ones -- is recorded
        in the ledger and returned in the result.
        """
        if side not in SIDES:
            raise ValueError(f"side must be one of {SIDES}, got {side!r}")
        amount = _validate_amount("amount", amount)
        priority = _validate_priority(priority)

        new = _Allocation(
            sequence=len(self._allocations),
            side=side,
            requested=amount,
            priority=priority,
        )
        self._allocations.append(new)

        # Lexicographic re-approval: highest priority first, earlier
        # arrival wins ties; fill until the budget runs out.
        ordered = sorted(
            self._allocations, key=lambda a: (-a.priority, a.sequence)
        )
        remaining = self.total
        new_approved: dict[int, float] = {}
        for alloc in ordered:
            granted = min(alloc.requested, remaining)
            new_approved[alloc.sequence] = granted
            remaining -= granted

        entries: list[LedgerEntry] = []
        for alloc in self._allocations:
            granted = new_approved[alloc.sequence]
            if granted < alloc.approved:
                # An earlier approval was preempted by this request.
                entry = LedgerEntry(
                    sequence=alloc.sequence,
                    side=alloc.side,
                    priority=alloc.priority,
                    requested=alloc.requested,
                    approved=granted,
                    trimmed=alloc.approved - granted,
                    reason=(
                        "preempted by higher-priority request; "
                        "lexicographic trim cuts lower priority first "
                        f"(resource {self.resource!r}, budget {self.total:g})"
                    ),
                )
                entries.append(entry)
            elif alloc is new and granted < alloc.requested:
                entry = LedgerEntry(
                    sequence=alloc.sequence,
                    side=alloc.side,
                    priority=alloc.priority,
                    requested=alloc.requested,
                    approved=granted,
                    trimmed=alloc.requested - granted,
                    reason=(
                        "budget exhausted by higher-or-equal priority "
                        "requests; lexicographic trim cuts lower "
                        "priority first, later arrival loses ties "
                        f"(resource {self.resource!r}, budget {self.total:g})"
                    ),
                )
                entries.append(entry)
            alloc.approved = granted
        self._ledger.extend(entries)

        trimmed = amount - new.approved
        if trimmed == 0.0:
            status, reason = "approved", "within budget; approved in full"
        elif new.approved == 0.0:
            status = "denied"
            reason = "budget full at this priority; nothing approved"
        else:
            status = "trimmed"
            reason = "budget partially available at this priority; trimmed to fit"
        return AllocationResult(
            side=side,
            requested=amount,
            approved=new.approved,
            trimmed=trimmed,
            priority=priority,
            status=status,
            reason=reason,
            ledger_entries=tuple(entries),
        )
