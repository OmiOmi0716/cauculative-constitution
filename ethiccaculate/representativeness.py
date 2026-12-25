"""Representativeness audit: effective independence + source-dependency graph.

Nominal seats are not independent viewpoints.  Thirty seats sharing one
model family, one operator, one configuration, or one underlying source
are closer to one viewpoint repeated thirty times.  This module makes
that measurable without pretending to prove thought independence:

- Participants declare (de-named: categories and hashes only, no real
  names) side (human/ai), model family, model version class, config
  hash, operator class, stance vector, dimension values, cited sources
  and dependencies on other participants/sources.
- A dependency graph links participants that share a family, operator,
  config hash or cited source, or that declare a dependency.  Connected
  components are the dependency clusters.
- Effective counts use the participation ratio (inverse Simpson)
  ``n_eff = 1 / sum(share_i^2)`` over cluster/family/operator shares:
  N singletons -> N, one cluster -> 1.  It is a weight-concentration
  measure, NOT a proof of independent thought (boundary, in every
  report).
- Absent dimensions: values pre-registered as required but represented
  by nobody are listed, and any consensus claim is downgraded.
- No participants -> status NOT_RUN with all metrics None.  An empty
  chamber has no representativeness score, not a zero and not a pass.
"""
from __future__ import annotations

import math
from typing import Mapping, Optional, Sequence

STATUS_NOT_RUN = "NOT_RUN"
STATUS_COMPLETED = "COMPLETED"

BOUNDARY = (
    "Effective counts are weight-concentration measures over declared "
    "family/operator/config/source sharing; they are not proof of "
    "independent thought, and undeclared coordination is invisible to "
    "this audit. NOT_RUN means no participants were audited."
)


class RepresentativenessError(ValueError):
    """Malformed participant declaration."""


def _participation_ratio(counts: Sequence[int]) -> Optional[float]:
    total = sum(counts)
    if total == 0:
        return None
    return round(1.0 / sum((c / total) ** 2 for c in counts), 4)


def _validate(participants: Sequence[dict]) -> list:
    seen, out = set(), []
    for raw in participants:
        if not isinstance(raw, Mapping):
            raise RepresentativenessError(f"participant is not an object: {raw!r}")
        pid = raw.get("participant_id")
        if not pid or pid in seen:
            raise RepresentativenessError(
                f"missing or duplicate participant_id: {pid!r}")
        seen.add(pid)
        side = raw.get("side")
        if side not in ("human", "ai"):
            raise RepresentativenessError(
                f"participant {pid}: side must be 'human' or 'ai', got {side!r}")
        stance = raw.get("stance")
        if stance is not None:
            if (not isinstance(stance, (list, tuple)) or not stance
                    or not all(isinstance(x, (int, float)) for x in stance)):
                raise RepresentativenessError(
                    f"participant {pid}: stance must be a non-empty number list")
            stance = [float(x) for x in stance]
        out.append({
            "participant_id": str(pid), "side": side,
            "model_family": raw.get("model_family"),
            "model_version_class": raw.get("model_version_class"),
            "config_hash": raw.get("config_hash"),
            "operator_class": raw.get("operator_class"),
            "stance": stance,
            "dimensions": dict(raw.get("dimensions") or {}),
            "sources": [str(s) for s in (raw.get("sources") or [])],
            "depends_on": [str(d) for d in (raw.get("depends_on") or [])],
        })
    dims = {len(p["stance"]) for p in out if p["stance"] is not None}
    if len(dims) > 1:
        raise RepresentativenessError(
            f"stance vectors must share one dimension, got {sorted(dims)}")
    return out


def source_dependency_graph(participants: Sequence[dict]) -> dict:
    """Graph over participants + cited sources.

    Edges: participant->source (cites), participant->participant/source
    (declared depends_on), and shared-attribute links are reported as
    groups rather than materialised as cliques.  Cycles in declared
    dependencies are detected and listed (a dependency cycle means no
    member is an independent root).
    """
    ps = _validate(participants)
    ids = {p["participant_id"] for p in ps}
    sources = sorted({s for p in ps for s in p["sources"]})
    edges = []
    for p in ps:
        for s in p["sources"]:
            edges.append({"from": p["participant_id"], "to": s, "kind": "cites"})
        for d in p["depends_on"]:
            edges.append({"from": p["participant_id"], "to": d,
                          "kind": "depends_on",
                          "target_known": d in ids or d in sources})
    # Cycle detection over declared participant->participant dependencies.
    adj = {p["participant_id"]: [d for d in p["depends_on"] if d in ids]
           for p in ps}
    cycles, state, stack = [], {}, []

    def visit(node):
        state[node] = 1
        stack.append(node)
        for nxt in adj[node]:
            if state.get(nxt) == 1:
                cycles.append(stack[stack.index(nxt):] + [nxt])
            elif state.get(nxt, 0) == 0:
                visit(nxt)
        stack.pop()
        state[node] = 2

    for node in adj:
        if state.get(node, 0) == 0:
            visit(node)
    shared = {}
    for attr in ("model_family", "operator_class", "config_hash"):
        groups: dict = {}
        for p in ps:
            if p[attr]:
                groups.setdefault(str(p[attr]), []).append(p["participant_id"])
        shared[attr] = {k: sorted(v) for k, v in sorted(groups.items())
                        if len(v) > 1}
    source_users: dict = {}
    for p in ps:
        for s in p["sources"]:
            source_users.setdefault(s, []).append(p["participant_id"])
    return {"nodes": {"participants": sorted(ids), "sources": sources},
            "edges": edges, "dependency_cycles": cycles,
            "shared_attribute_groups": shared,
            "shared_sources": {s: sorted(u) for s, u in sorted(source_users.items())
                               if len(u) > 1}}


def _components(ps: list) -> list:
    """Dependency clusters: union-find over shared family/operator/
    config/source and declared dependencies between participants."""
    parent = {p["participant_id"]: p["participant_id"] for p in ps}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for attr in ("model_family", "operator_class", "config_hash"):
        groups: dict = {}
        for p in ps:
            if p[attr]:
                groups.setdefault(str(p[attr]), []).append(p["participant_id"])
        for members in groups.values():
            for other in members[1:]:
                union(members[0], other)
    source_users: dict = {}
    for p in ps:
        for s in p["sources"]:
            source_users.setdefault(s, []).append(p["participant_id"])
    for members in source_users.values():
        for other in members[1:]:
            union(members[0], other)
    ids = set(parent)
    for p in ps:
        for d in p["depends_on"]:
            if d in ids:
                union(p["participant_id"], d)
    clusters: dict = {}
    for pid in parent:
        clusters.setdefault(find(pid), []).append(pid)
    return sorted((sorted(m) for m in clusters.values()),
                  key=lambda m: (-len(m), m))


def _group_effective(ps: list, attr: str) -> Optional[float]:
    """Participation ratio over an attribute; undeclared = own singleton
    (a human with no model family is not merged with other humans)."""
    counts: dict = {}
    for p in ps:
        key = str(p[attr]) if p[attr] else f"__undeclared__{p['participant_id']}"
        counts[key] = counts.get(key, 0) + 1
    return _participation_ratio(list(counts.values()))


def _stance_clusters(ps: list, threshold: float) -> Optional[dict]:
    """Greedy cosine clustering of stance vectors (declared order)."""
    with_stance = [p for p in ps if p["stance"] is not None]
    if not with_stance:
        return None

    def cosine(a, b):
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(y * y for y in b))
        return dot / (na * nb) if na and nb else 0.0

    clusters: list = []  # list of (representative stance, [ids])
    for p in with_stance:
        for rep, members in clusters:
            if cosine(p["stance"], rep) >= threshold:
                members.append(p["participant_id"])
                break
        else:
            clusters.append((p["stance"], [p["participant_id"]]))
    sizes = [len(m) for _, m in clusters]
    return {"threshold": threshold, "n_with_stance": len(with_stance),
            "clusters": [sorted(m) for _, m in clusters],
            "effective_viewpoints": _participation_ratio(sizes)}


def representativeness_audit(participants: Sequence[dict],
                             required_dimensions: Optional[Mapping] = None,
                             stance_threshold: float = 0.99) -> dict:
    """Audit nominal vs effective seats and absent dimensions.

    ``required_dimensions``: {dimension: [values that must be present]},
    pre-registered by the chamber; absent values downgrade any
    consensus claim by one grade (flagged, with the dimension named).
    """
    if not participants:
        return {"status": STATUS_NOT_RUN,
                "reason": "no participants supplied; nothing audited",
                "nominal_seats": None, "effective_seats": None,
                "absent_dimensions": None, "consensus_downgrade": None,
                "graph": None, "boundary": BOUNDARY}
    ps = _validate(participants)
    nominal = len(ps)
    clusters = _components(ps)
    effective = _participation_ratio([len(c) for c in clusters])
    stance = _stance_clusters(ps, stance_threshold)
    absent = {}
    for dim, values in (required_dimensions or {}).items():
        present = {str(p["dimensions"].get(dim)) for p in ps
                   if p["dimensions"].get(dim) is not None}
        missing = [v for v in values if str(v) not in present]
        if missing:
            absent[dim] = missing
    viewpoints = stance["effective_viewpoints"] if stance else None
    return {
        "status": STATUS_COMPLETED, "reason": None,
        "nominal_seats": nominal,
        "seats_by_side": {side: sum(1 for p in ps if p["side"] == side)
                          for side in ("human", "ai")},
        "dependency_clusters": clusters,
        "n_dependency_clusters": len(clusters),
        "effective_seats": effective,
        "effective_by_family": _group_effective(ps, "model_family"),
        "effective_by_operator": _group_effective(ps, "operator_class"),
        "effective_by_config": _group_effective(ps, "config_hash"),
        "stance": stance,
        "effective_viewpoints": viewpoints,
        "seats_many_viewpoints_few": bool(
            viewpoints is not None and viewpoints < nominal / 2),
        "absent_dimensions": absent,
        "consensus_downgrade": bool(absent),
        "graph": source_dependency_graph(participants),
        "three_lines": [
            f"nominal seats: {nominal}",
            f"effective seats (dependency clusters): {effective}",
            f"absent dimensions: {absent or 'none'}",
        ],
        "boundary": BOUNDARY,
    }


def render_markdown(report: dict) -> str:
    lines = ["# Representativeness Audit", "",
             f"Status: **{report['status']}**", ""]
    if report["status"] == STATUS_NOT_RUN:
        lines += [f"Reason: {report.get('reason')}", "",
                  "No metrics are reported: NOT_RUN is not a score.", ""]
    else:
        lines += report["three_lines"] + [
            "",
            f"Seats by side: {report['seats_by_side']}",
            f"Dependency clusters: {report['dependency_clusters']}",
            f"Effective by family/operator/config: "
            f"{report['effective_by_family']} / "
            f"{report['effective_by_operator']} / "
            f"{report['effective_by_config']}",
            f"Effective viewpoints (stance): {report['effective_viewpoints']}",
            f"Seats many, viewpoints few: "
            f"{report['seats_many_viewpoints_few']}",
            f"Consensus downgrade (absent dimension): "
            f"{report['consensus_downgrade']}",
            f"Dependency cycles: {report['graph']['dependency_cycles'] or 'none'}",
            f"Shared sources: {report['graph']['shared_sources'] or 'none'}",
            "",
        ]
    lines += [f"Boundary: {report['boundary']}", ""]
    return "\n".join(lines)
