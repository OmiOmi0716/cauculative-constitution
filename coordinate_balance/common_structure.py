"""Cross-ethics common structure: common / specific / conflict layers.

(v0.5 proposal sec. 3.14 / 10.4, extending the coordinate-balance layer.)

Definitions.  Each clause is scored under every coordinate (stance
profile): an acceptance score in [0, 1] and a redline state
(passed / violated / unknown).  Given an acceptance threshold ``tau``
(a design value, stated in every report):

* **common** -- every counted coordinate accepts (score >= tau) and no
  redline is violated or unknown.  These are candidate "shared
  acceptance conditions" *within this encoding*.
* **specific** -- some coordinates accept, others do not, but no
  redline conflict: the clause belongs to particular traditions.
  Accepting/rejecting coordinates are named, never averaged away.
* **conflict** -- at least one coordinate's redline is violated while
  another coordinate accepts, or two coordinates impose mutually
  exclusive redline requirements.  A conflict is **resolvable** only
  if a concrete additional condition is supplied *and* re-scoring
  under that condition shows both sides satisfied with no new redline
  violation; otherwise it is **fundamental** (within this encoding)
  and must not be reported as solvable.  Unknown redline state blocks
  the common layer (unknown is not passed).

The conflict transition graph has clauses as nodes and edges labelled
"adding condition X resolves this conflict", for deliberation
scheduling.

Boundary: coordinates are interpretive encodings.  The three layers
are structure *in the encoding*, not a proof about ethical truth, and
not evidence that any real tradition would accept a "common" clause.
Audit-only coordinates (e.g. Machiavelli) are excluded from the
counted set by default, matching ``bridging``.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

__all__ = ["decompose_clauses", "conflict_transition_graph"]

REDLINE_STATES = ("passed", "violated", "unknown")


def _validate_clause(clause: Mapping[str, Any]) -> None:
    if "id" not in clause or "acceptance" not in clause:
        raise ValueError("clause needs 'id' and 'acceptance' {coordinate: score}")
    for coord, score in clause["acceptance"].items():
        if not 0.0 <= float(score) <= 1.0:
            raise ValueError(f"acceptance[{coord}]={score} outside [0,1]")
    for coord, state in clause.get("redlines", {}).items():
        if state not in REDLINE_STATES:
            raise ValueError(f"redlines[{coord}]={state!r} not in {REDLINE_STATES}")


def _classify(clause: Mapping[str, Any], counted: Sequence[str], tau: float) -> dict[str, Any]:
    acceptance = clause["acceptance"]
    redlines = clause.get("redlines", {})
    missing = [c for c in counted if c not in acceptance]
    if missing:
        raise ValueError(f"clause {clause['id']}: missing acceptance for {missing}")
    accepting = [c for c in counted if float(acceptance[c]) >= tau]
    rejecting = [c for c in counted if float(acceptance[c]) < tau]
    violated = [c for c in counted if redlines.get(c) == "violated"]
    unknown = [c for c in counted if redlines.get(c, "unknown") == "unknown"
               and c in redlines]
    # Coordinates with no redline entry are treated as "no redline
    # registered", distinct from an explicitly unknown state.
    base = {
        "id": clause["id"],
        "accepting": accepting,
        "rejecting": rejecting,
        "redline_violated": violated,
        "redline_unknown": unknown,
        "acceptance": {c: float(acceptance[c]) for c in counted},
    }
    if violated and accepting:
        base["layer"] = "conflict"
        base["conflict_pairs"] = [(v, a) for v in violated for a in accepting if v != a]
    elif violated:
        base["layer"] = "conflict"
        base["conflict_pairs"] = [(v, v) for v in violated]
    elif not rejecting and not unknown:
        base["layer"] = "common"
    else:
        base["layer"] = "specific"
        if unknown:
            base["blocked_from_common_by"] = unknown
    return base


def _resolvability(clause: Mapping[str, Any], counted: Sequence[str],
                   tau: float) -> dict[str, Any]:
    """A conflict is resolvable only with a condition that demonstrably works."""
    condition = clause.get("resolving_condition")
    if not condition:
        return {"resolvable": False, "kind": "fundamental",
                "reason": "no resolving condition supplied"}
    rescored = condition.get("acceptance_after")
    redlines_after = condition.get("redlines_after", {})
    if not rescored:
        return {"resolvable": False, "kind": "fundamental",
                "reason": "condition supplied without re-scored acceptance; "
                          "unverified conditions do not count as resolvable"}
    still_violated = [c for c in counted if redlines_after.get(c) == "violated"]
    still_rejecting = [c for c in counted
                       if float(rescored.get(c, 0.0)) < tau]
    if still_violated or still_rejecting:
        return {"resolvable": False, "kind": "fundamental",
                "reason": f"condition '{condition.get('description', '')}' does not "
                          f"resolve: still violated={still_violated}, "
                          f"still rejecting={still_rejecting}"}
    return {"resolvable": True, "kind": "resolvable",
            "condition": condition.get("description", ""),
            "reason": "re-scored acceptance passes all counted coordinates "
                      "with no redline violation"}


def decompose_clauses(
    clauses: Sequence[Mapping[str, Any]],
    *,
    coordinates: Sequence[str],
    audit_only: Sequence[str] = (),
    tau: float = 0.7,
) -> dict[str, Any]:
    """Three-layer decomposition of a clause set over coordinates."""
    if not 0.0 < tau <= 1.0:
        raise ValueError("tau must be in (0, 1]")
    counted = [c for c in coordinates if c not in set(audit_only)]
    if not counted:
        raise ValueError("no counted coordinates (all audit-only?)")
    layers: dict[str, list[dict[str, Any]]] = {
        "common": [], "specific": [], "conflict": [],
    }
    for clause in clauses:
        _validate_clause(clause)
        row = _classify(clause, counted, tau)
        if row["layer"] == "conflict":
            row.update(_resolvability(clause, counted, tau))
        layers[row["layer"]].append(row)
    return {
        "tau": tau,
        "tau_source": "design value, uncalibrated",
        "counted_coordinates": counted,
        "audit_only_excluded": list(audit_only),
        "common": layers["common"],
        "specific": layers["specific"],
        "conflict": layers["conflict"],
        "counts": {k: len(v) for k, v in layers.items()},
        "boundary": "structure in the coordinate encoding, not ethical truth; "
                    "common != consented by real traditions",
    }


def conflict_transition_graph(decomposition: Mapping[str, Any]) -> dict[str, Any]:
    """Nodes = conflict clauses; edge label = condition that resolves it.

    Fundamental conflicts get a node with no outgoing resolution edge,
    so scheduling cannot mistake them for one condition away.
    """
    nodes, edges = [], []
    for row in decomposition["conflict"]:
        nodes.append({"id": row["id"], "kind": row.get("kind", "fundamental")})
        if row.get("resolvable"):
            edges.append({
                "from": row["id"], "to": "common_or_specific",
                "condition": row.get("condition", ""),
            })
    return {"nodes": nodes, "edges": edges}
