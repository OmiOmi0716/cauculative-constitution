"""PROV provenance graph: typed nodes, semiring annotations, stale spread.

Implements a small, stdlib-only subset of the W3C PROV data model
(PROV-DM / PROV-O vocabulary) plus why/where/how provenance annotations
in the style of provenance semirings. It is the graph layer that
``memory_provenance`` does not provide: that package classifies memory
records (M01-M15) and cascades validity inside its own record graph;
this module records *who/what influenced what* in PROV terms, evaluates
alternative derivations algebraically, and bridges to/from memory
records without duplicating their classification logic.

Boundaries (load-bearing, not decoration):

* A provenance graph proves an *influence path* was recorded. It does
  not prove the content at any node is true. A fabricated source,
  faithfully graphed, is still fabricated.
* Recording an AI system as an ``Agent`` node records responsibility
  for an activity/entity. It does not settle the agent's institutional
  role. In the Habermas Machine study the AI is a *mediator* and the
  participants are human; in this project the AI is a *party* whose
  vote binds. The graph can label that difference (``role`` attribute);
  it cannot borrow the study's legitimacy for the party arrangement.
* JSON export is a PROV-JSON-*shaped subset* (see ``to_prov_json``).
  No W3C conformance is claimed and no external validator has been run.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

NODE_KINDS = ("Entity", "Activity", "Agent")
NODE_STATUSES = ("active", "stale", "retracted", "unknown")

# relation -> (subject kind, object kind), PROV-O domain/range subset.
RELATIONS: dict[str, tuple[str, str]] = {
    "wasGeneratedBy": ("Entity", "Activity"),
    "used": ("Activity", "Entity"),
    "wasDerivedFrom": ("Entity", "Entity"),
    "wasAttributedTo": ("Entity", "Agent"),
}

BOUNDARY = ("provenance graph records claimed influence paths; "
            "it does not prove node content is true")


# --------------------------------------------------------------------------
# Why / where / how annotation (provenance semiring, polynomial form)
# --------------------------------------------------------------------------

_IDENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_:\-.]*")
_TOKEN = re.compile(r"\s*(?:([A-Za-z0-9_][A-Za-z0-9_:\-.]*)|(\+|\*|\(|\)))")


def _tokenize(how: str) -> list[str]:
    tokens, pos = [], 0
    while pos < len(how):
        if how[pos].isspace():
            pos += 1
            continue
        m = _TOKEN.match(how, pos)
        if not m:
            raise ValueError(f"invalid character in how-polynomial: {how[pos]!r}")
        tokens.append(m.group(1) or m.group(2))
        pos = m.end()
    return tokens


def _parse_how(how: str):
    """Parse ``a*b + c`` into a nested tuple tree; raise on bad syntax.

    Grammar: expr := term ('+' term)* ; term := factor ('*' factor)* ;
    factor := IDENT | '(' expr ')'.  '+' is semiring addition
    (alternative derivations), '*' is semiring multiplication (joint
    dependence). No negation: provenance polynomials are monotone.
    """
    tokens = _tokenize(how)
    if not tokens:
        raise ValueError("empty how-polynomial")
    pos = 0

    def peek():
        return tokens[pos] if pos < len(tokens) else None

    def expr():
        nonlocal pos
        node = term()
        while peek() == "+":
            pos += 1
            node = ("+", node, term())
        return node

    def term():
        nonlocal pos
        node = factor()
        while peek() == "*":
            pos += 1
            node = ("*", node, factor())
        return node

    def factor():
        nonlocal pos
        tok = peek()
        if tok == "(":
            pos += 1
            node = expr()
            if peek() != ")":
                raise ValueError("unbalanced parenthesis in how-polynomial")
            pos += 1
            return node
        if tok is None or tok in "+*)":
            raise ValueError(f"expected identifier in how-polynomial, got {tok!r}")
        pos += 1
        return tok

    tree = expr()
    if pos != len(tokens):
        raise ValueError("trailing tokens in how-polynomial")
    return tree


def _tree_vars(tree) -> set[str]:
    if isinstance(tree, str):
        return {tree}
    return _tree_vars(tree[1]) | _tree_vars(tree[2])


def _tree_eval(tree, unavailable: set[str]) -> bool:
    if isinstance(tree, str):
        return tree not in unavailable
    if tree[0] == "+":
        return _tree_eval(tree[1], unavailable) or _tree_eval(tree[2], unavailable)
    return _tree_eval(tree[1], unavailable) and _tree_eval(tree[2], unavailable)


@dataclass
class ProvenanceAnnotation:
    """Why/where/how annotation on a node (usually an Entity).

    why:   set of source ids the node depends on (why-provenance,
           flattened: the polynomial keeps the alternative/joint
           structure that the flat set loses).
    where: field -> location the value was copied from
           (where-provenance), e.g. {"support_rate": "votes.csv:r12:c3"}.
    how:   provenance polynomial string, e.g. "a*b + c" meaning
           (a jointly with b) or c alone. Variables must match ``why``
           when both are given; ``why`` is derived from ``how`` if empty.
    """

    why: frozenset[str] = frozenset()
    where: dict[str, str] = field(default_factory=dict)
    how: str = ""

    def __post_init__(self) -> None:
        self.why = frozenset(self.why)
        self.where = dict(self.where)
        if self.how:
            variables = _tree_vars(_parse_how(self.how))
            if self.why and self.why != variables:
                raise ValueError(
                    f"why {sorted(self.why)} != how variables {sorted(variables)}")
            self.why = frozenset(variables)

    def still_supported(self, unavailable: Iterable[str]) -> bool:
        """Boolean-semiring evaluation: does a derivation survive?

        With no polynomial, falls back to "every why-source available"
        (joint dependence, the conservative reading).
        """
        gone = set(unavailable)
        if self.how:
            return _tree_eval(_parse_how(self.how), gone)
        return not (self.why & gone)

    def semiring_add(self, other: "ProvenanceAnnotation") -> "ProvenanceAnnotation":
        """Alternative derivations (union of witnesses): h1 + h2."""
        how = f"({self.how}) + ({other.how})" if self.how and other.how else \
            self.how or other.how
        return ProvenanceAnnotation(
            why=self.why | other.why,
            where={**other.where, **self.where}, how=how)

    def semiring_mul(self, other: "ProvenanceAnnotation") -> "ProvenanceAnnotation":
        """Joint dependence (both needed): h1 * h2."""
        how = f"({self.how}) * ({other.how})" if self.how and other.how else \
            self.how or other.how
        return ProvenanceAnnotation(
            why=self.why | other.why,
            where={**other.where, **self.where}, how=how)


# --------------------------------------------------------------------------
# Graph
# --------------------------------------------------------------------------

@dataclass
class ProvNode:
    node_id: str
    kind: str  # Entity | Activity | Agent
    label: str = ""
    status: str = "active"  # active | stale | retracted | unknown
    attributes: dict[str, Any] = field(default_factory=dict)
    annotation: ProvenanceAnnotation | None = None

    def __post_init__(self) -> None:
        if not self.node_id:
            raise ValueError("node_id must be non-empty")
        if self.kind not in NODE_KINDS:
            raise ValueError(f"kind must be one of {NODE_KINDS}")
        if self.status not in NODE_STATUSES:
            raise ValueError(f"status must be one of {NODE_STATUSES}")


@dataclass(frozen=True)
class ProvRelation:
    subject: str
    relation: str
    object: str


class ProvGraph:
    """Typed provenance graph over Entity/Activity/Agent nodes.

    Relations are stored in PROV direction (subject relation object);
    influence flows the other way for generation/attribution:
    used-entity -> activity -> generated-entity, source-entity ->
    derived-entity, agent -> attributed-entity. Ancestor/descendant,
    cycle and stale computations run on that influence graph.
    """

    def __init__(self) -> None:
        self.nodes: dict[str, ProvNode] = {}
        self.relations: list[ProvRelation] = []

    # -- construction ------------------------------------------------------
    def add_node(self, node: ProvNode) -> ProvNode:
        if node.node_id in self.nodes:
            raise ValueError(f"duplicate node_id {node.node_id}")
        self.nodes[node.node_id] = node
        return node

    def add_entity(self, node_id: str, label: str = "", **kw) -> ProvNode:
        return self.add_node(ProvNode(node_id, "Entity", label, **kw))

    def add_activity(self, node_id: str, label: str = "", **kw) -> ProvNode:
        return self.add_node(ProvNode(node_id, "Activity", label, **kw))

    def add_agent(self, node_id: str, label: str = "", role: str = "",
                  **kw) -> ProvNode:
        """role e.g. 'party' / 'mediator' / 'human-party': recorded, not
        conferred. See module docstring on the Habermas difference."""
        attrs = dict(kw.pop("attributes", {}))
        if role:
            attrs.setdefault("role", role)
        return self.add_node(ProvNode(node_id, "Agent", label,
                                      attributes=attrs, **kw))

    def add_relation(self, subject: str, relation: str, obj: str) -> ProvRelation:
        if relation not in RELATIONS:
            raise ValueError(f"relation must be one of {tuple(RELATIONS)}")
        for nid in (subject, obj):
            if nid not in self.nodes:
                raise KeyError(f"unknown node {nid}")
        want_subj, want_obj = RELATIONS[relation]
        got_subj, got_obj = self.nodes[subject].kind, self.nodes[obj].kind
        if (got_subj, got_obj) != (want_subj, want_obj):
            raise TypeError(
                f"{relation} needs {want_subj}->{want_obj}, "
                f"got {got_subj}->{got_obj}")
        rel = ProvRelation(subject, relation, obj)
        if rel not in self.relations:
            self.relations.append(rel)
        return rel

    # Convenience wrappers, PROV reading order.
    def was_generated_by(self, entity: str, activity: str) -> ProvRelation:
        return self.add_relation(entity, "wasGeneratedBy", activity)

    def used(self, activity: str, entity: str) -> ProvRelation:
        return self.add_relation(activity, "used", entity)

    def was_derived_from(self, entity: str, source_entity: str) -> ProvRelation:
        return self.add_relation(entity, "wasDerivedFrom", source_entity)

    def was_attributed_to(self, entity: str, agent: str) -> ProvRelation:
        return self.add_relation(entity, "wasAttributedTo", agent)

    def annotate(self, node_id: str, annotation: ProvenanceAnnotation) -> None:
        self.nodes[node_id].annotation = annotation

    # -- influence graph ---------------------------------------------------
    def _influence_edges(self) -> list[tuple[str, str]]:
        edges = []
        # All four relations: object is upstream, subject downstream
        # (used: activity subject consumed entity object).
        for r in self.relations:
            edges.append((r.object, r.subject))
        return edges

    def _adjacency(self) -> dict[str, set[str]]:
        adj: dict[str, set[str]] = {nid: set() for nid in self.nodes}
        for src, dst in self._influence_edges():
            adj[src].add(dst)
        return adj

    def descendants(self, node_id: str) -> set[str]:
        if node_id not in self.nodes:
            raise KeyError(node_id)
        adj, seen, stack = self._adjacency(), set(), [node_id]
        while stack:
            for nxt in adj[stack.pop()]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        seen.discard(node_id)
        return seen

    def ancestors(self, node_id: str) -> set[str]:
        if node_id not in self.nodes:
            raise KeyError(node_id)
        radj: dict[str, set[str]] = {nid: set() for nid in self.nodes}
        for src, dst in self._influence_edges():
            radj[dst].add(src)
        seen, stack = set(), [node_id]
        while stack:
            for nxt in radj[stack.pop()]:
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        seen.discard(node_id)
        return seen

    def find_cycles(self) -> list[list[str]]:
        """Cycles in the influence graph (each a node path, first==last).

        A derivation/generation cycle means a node (transitively)
        depends on itself: the recorded influence path cannot be a
        well-founded derivation order, whatever the content claims.
        """
        adj = self._adjacency()
        cycles: list[list[str]] = []
        state: dict[str, int] = {}  # 0 unvisited implicit, 1 on stack, 2 done
        stack: list[str] = []

        def dfs(u: str) -> None:
            state[u] = 1
            stack.append(u)
            for v in sorted(adj[u]):
                if state.get(v, 0) == 0:
                    dfs(v)
                elif state.get(v) == 1:
                    cycles.append(stack[stack.index(v):] + [v])
            stack.pop()
            state[u] = 2

        for nid in sorted(self.nodes):
            if state.get(nid, 0) == 0:
                dfs(nid)
        return cycles

    def has_cycle(self) -> bool:
        return bool(self.find_cycles())

    # -- validation / completeness -----------------------------------------
    def validate(self) -> dict:
        """Structural report: cycles, broken chains, completeness.

        An entity with no wasGeneratedBy and no wasDerivedFrom, or no
        wasAttributedTo, is a broken chain: recorded, but its origin /
        responsibility is unaccounted. Type errors cannot occur here;
        they are rejected at add_relation time.
        """
        generated = {r.subject for r in self.relations
                     if r.relation in ("wasGeneratedBy", "wasDerivedFrom")}
        attributed = {r.subject for r in self.relations
                      if r.relation == "wasAttributedTo"}
        entities = [n for n in self.nodes.values() if n.kind == "Entity"]
        no_origin = sorted(e.node_id for e in entities
                           if e.node_id not in generated)
        no_agent = sorted(e.node_id for e in entities
                          if e.node_id not in attributed)
        complete = [e for e in entities
                    if e.node_id in generated and e.node_id in attributed]
        return {
            "cycles": self.find_cycles(),
            "entities_without_origin": no_origin,
            "entities_without_agent": no_agent,
            "n_entities": len(entities),
            "completeness": round(len(complete) / len(entities), 4)
            if entities else 0.0,
            "boundary": BOUNDARY,
        }

    # -- invalidation propagation ------------------------------------------
    def retract(self, node_ids: str | Iterable[str]) -> dict:
        """Retract upstream node(s); mark downstream dependents stale.

        A downstream entity whose how-polynomial still evaluates true
        under the unavailable set (an alternative derivation survives,
        e.g. ``a*b + c`` with only ``a`` retracted) is *spared*, not
        stale; its own dependents are then judged against the updated
        unavailable set. Without an annotation, dependence is joint:
        any retracted/stale ancestor makes the node stale. In a cycle
        there is no well-founded order, so every downstream node is
        marked stale and the cycle is reported.
        """
        roots = [node_ids] if isinstance(node_ids, str) else list(node_ids)
        for rid in roots:
            if rid not in self.nodes:
                raise KeyError(rid)
        for rid in roots:
            self.nodes[rid].status = "retracted"
        unavailable = {n.node_id for n in self.nodes.values()
                       if n.status in ("retracted", "stale")}
        downstream: set[str] = set()
        for rid in roots:
            downstream |= self.descendants(rid)
        downstream -= set(roots)
        cycles = self.find_cycles()
        stale, spared = [], []
        if cycles:
            for nid in sorted(downstream):
                self.nodes[nid].status = "stale"
                stale.append(nid)
        else:
            # Topological order over the downstream subgraph so a node's
            # stale/spared verdict is known before its dependents judge.
            adj = self._adjacency()
            indeg = {nid: 0 for nid in downstream}
            for src in downstream:
                for dst in adj[src] & downstream:
                    indeg[dst] += 1
            ready = sorted(n for n, d in indeg.items() if d == 0)
            order = []
            while ready:
                u = ready.pop(0)
                order.append(u)
                for v in sorted(adj[u] & downstream):
                    indeg[v] -= 1
                    if indeg[v] == 0:
                        ready.append(v)
                ready.sort()
            for nid in order:
                node = self.nodes[nid]
                ann = node.annotation
                if ann is not None and ann.still_supported(unavailable):
                    spared.append(nid)
                    continue
                node.status = "stale"
                unavailable.add(nid)
                stale.append(nid)
        return {
            "retracted": sorted(roots),
            "stale": sorted(stale),
            "spared": sorted(spared),
            "cycles": cycles,
            "boundary": BOUNDARY,
        }

    # -- PROV-JSON-shaped subset export/import ------------------------------
    def to_prov_json(self) -> dict:
        """Export a PROV-JSON-shaped *subset*.

        Shape follows PROV-JSON: ``prefix`` plus ``entity``/``activity``/
        ``agent`` maps and relation maps keyed by blank-node ids with
        ``prov:``-prefixed role names. Subset limits, stated in the
        output itself: only the four relations in ``RELATIONS``; no
        bundles, qualified relations, time attributes or inference;
        status and why/where/how ride in a local ``cc:`` namespace and
        are not PROV terms. Not a conformance claim.
        """
        out: dict[str, Any] = {
            "prefix": {
                "prov": "http://www.w3.org/ns/prov#",
                "cc": "urn:cauculative-constitution:prov-graph:",
            },
            "_subset_notice": (
                "PROV-JSON-shaped subset: Entity/Activity/Agent and "
                "wasGeneratedBy/used/wasDerivedFrom/wasAttributedTo only; "
                "cc: fields are local extensions, not PROV terms; "
                "no W3C conformance claimed, no external validator run. "
                + BOUNDARY),
            "entity": {}, "activity": {}, "agent": {},
        }
        bucket = {"Entity": "entity", "Activity": "activity", "Agent": "agent"}
        for node in self.nodes.values():
            entry: dict[str, Any] = {}
            if node.label:
                entry["prov:label"] = node.label
            entry["cc:status"] = node.status
            for k, v in sorted(node.attributes.items()):
                entry[f"cc:{k}"] = v
            if node.annotation is not None:
                entry["cc:why"] = sorted(node.annotation.why)
                entry["cc:where"] = dict(node.annotation.where)
                entry["cc:how"] = node.annotation.how
            out[bucket[node.kind]][node.node_id] = entry
        role_names = {
            "wasGeneratedBy": ("prov:entity", "prov:activity"),
            "used": ("prov:activity", "prov:entity"),
            "wasDerivedFrom": ("prov:generatedEntity", "prov:usedEntity"),
            "wasAttributedTo": ("prov:entity", "prov:agent"),
        }
        counters: dict[str, int] = {}
        for rel in self.relations:
            counters[rel.relation] = counters.get(rel.relation, 0) + 1
            subj_role, obj_role = role_names[rel.relation]
            out.setdefault(rel.relation, {})[
                f"_:{rel.relation}{counters[rel.relation]}"] = {
                subj_role: rel.subject, obj_role: rel.object}
        return out

    @classmethod
    def from_prov_json(cls, data: dict) -> "ProvGraph":
        """Import the subset written by ``to_prov_json`` (round-trip)."""
        graph = cls()
        for kind, bucket in (("Entity", "entity"), ("Activity", "activity"),
                             ("Agent", "agent")):
            for nid, entry in data.get(bucket, {}).items():
                attrs = {k[3:]: v for k, v in entry.items()
                         if k.startswith("cc:")
                         and k not in ("cc:status", "cc:why", "cc:where",
                                       "cc:how")}
                node = ProvNode(nid, kind, label=entry.get("prov:label", ""),
                                status=entry.get("cc:status", "active"),
                                attributes=attrs)
                if "cc:how" in entry or "cc:why" in entry:
                    node.annotation = ProvenanceAnnotation(
                        why=frozenset(entry.get("cc:why", [])),
                        where=entry.get("cc:where", {}),
                        how=entry.get("cc:how", ""))
                graph.add_node(node)
        role_names = {
            "wasGeneratedBy": ("prov:entity", "prov:activity"),
            "used": ("prov:activity", "prov:entity"),
            "wasDerivedFrom": ("prov:generatedEntity", "prov:usedEntity"),
            "wasAttributedTo": ("prov:entity", "prov:agent"),
        }
        for relation, (subj_role, obj_role) in role_names.items():
            for entry in data.get(relation, {}).values():
                graph.add_relation(entry[subj_role], relation, entry[obj_role])
        return graph


# --------------------------------------------------------------------------
# Bridge to memory_provenance records (duck-typed; no hard import)
# --------------------------------------------------------------------------

_VALIDITY_TO_STATUS = {
    "VALID": "active", "UNKNOWN": "unknown", "STALE": "stale",
    "CONFLICTED": "stale", "RETRACTED": "retracted",
}


def prov_graph_from_memory_records(records: Iterable[Any],
                                   registry: Any = None) -> ProvGraph:
    """Build a ProvGraph from memory_provenance MemoryRecord objects.

    Mapping: record -> Entity; derivation parents ``p`` ->
    wasDerivedFrom plus an Activity (``derive:<id>``, or ``record:<id>``
    for roots) that used the parents and generated the entity; source
    ``s`` -> Agent (speaker from ``registry`` when available, else the
    source id) via wasAttributedTo. Confidence is copied as an
    attribute and stays what it was: uncalibrated. A parent id with no
    record becomes a placeholder Entity with status ``unknown`` so the
    broken chain is visible in ``validate()`` instead of dropped.
    Content text itself is not copied into the graph.
    """
    records = list(records)
    graph = ProvGraph()
    known = {r.memory_id for r in records}
    for rec in records:
        graph.add_entity(
            rec.memory_id,
            status=_VALIDITY_TO_STATUS.get(getattr(rec, "v", "UNKNOWN"),
                                           "unknown"),
            attributes={"kind": getattr(rec, "kind", ""),
                        "confidence_uncalibrated": getattr(rec, "c", None),
                        "validity": getattr(rec, "v", "UNKNOWN"),
                        "source_id": getattr(rec, "s", "")})
    for rec in records:
        parents = tuple(getattr(rec, "p", ()) or ())
        for parent in parents:
            if parent not in known and parent not in graph.nodes:
                graph.add_entity(parent, status="unknown",
                                 attributes={"placeholder": True,
                                             "reason": "parent record missing"})
        activity_id = f"{'derive' if parents else 'record'}:{rec.memory_id}"
        graph.add_activity(activity_id)
        graph.was_generated_by(rec.memory_id, activity_id)
        for parent in parents:
            graph.used(activity_id, parent)
            graph.was_derived_from(rec.memory_id, parent)
        speaker = ""
        if registry is not None:
            src = registry.get(getattr(rec, "s", ""))
            speaker = getattr(src, "speaker", "") if src else ""
        agent_id = f"agent:{speaker or getattr(rec, 's', 'unknown')}"
        if agent_id not in graph.nodes:
            graph.add_agent(agent_id, label=speaker)
        graph.was_attributed_to(rec.memory_id, agent_id)
        why = frozenset(parents) if parents else frozenset(
            {getattr(rec, "s", "")} - {""})
        how = "*".join(parents) if parents else ""
        if how and all(_IDENT.fullmatch(p) for p in parents):
            graph.annotate(rec.memory_id, ProvenanceAnnotation(
                why=why, where={"content": f"memory:{rec.memory_id}"},
                how=how))
        elif why:
            graph.annotate(rec.memory_id, ProvenanceAnnotation(
                why=why, where={"content": f"memory:{rec.memory_id}"}))
    return graph


def apply_stale_to_memory_graph(prov_result: dict, memory_graph: Any) -> list[str]:
    """Write a ``retract()`` stale list back onto MemoryRecord validity.

    Only VALID records move, to STALE (not CONFLICTED: that stronger
    state is memory_provenance.invalidate's own semantics and is not
    duplicated here). Returns the ids actually changed.
    """
    changed = []
    for mid in prov_result.get("stale", []):
        rec = memory_graph.records.get(mid)
        if rec is not None and rec.v == "VALID":
            rec.v = "STALE"
            changed.append(mid)
    return sorted(changed)
