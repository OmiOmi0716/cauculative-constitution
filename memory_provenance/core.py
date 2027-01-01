"""Core data structures: MemoryRecord (x,s,t,p,c,v), graph, invalidation."""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field

VALIDITY_STATES = ("VALID", "STALE", "CONFLICTED", "RETRACTED", "UNKNOWN")
EDGE_TYPES = ("supports", "derived_from", "contradicts", "supersedes",
              "summarizes", "retrieved_by")
ERROR_CATEGORIES = {
    "M01": "Source Confusion", "M02": "Temporal Drift",
    "M03": "Context Loss", "M04": "Compression Loss",
    "M05": "Inference Conversion", "M06": "Confidence Inflation",
    "M07": "Contradiction Suppression", "M08": "Entity Confusion",
    "M09": "Attribution Error", "M10": "Retrieval Misalignment",
    "M11": "Repetition Reinforcement", "M12": "Instruction Contamination",
    "M13": "False Generalization", "M14": "Version Confusion",
    "M15": "Correction Failure",
}


@dataclass
class Source:
    source_id: str
    speaker: str
    kind: str  # user | ai | document | inference | hypothesis
    timestamp: float
    content_hash: str


class SourceRegistry:
    def __init__(self) -> None:
        self._sources: dict[str, Source] = {}

    def register(self, speaker: str, kind: str, timestamp: float,
                 content: str) -> Source:
        digest = hashlib.sha256(content.encode()).hexdigest()
        sid = f"src-{digest[:12]}"
        if sid not in self._sources:
            self._sources[sid] = Source(sid, speaker, kind, timestamp, digest)
        return self._sources[sid]

    def get(self, source_id: str) -> Source | None:
        return self._sources.get(source_id)


@dataclass
class MemoryRecord:
    """M_i = (x, s, t, p, c, v): content, source, time, path, confidence, validity.

    ``support_sets`` optionally declares alternative minimal support sets
    (OR-of-ANDs): a list of sets of memory ids, any one of which fully
    supports this record. ``None`` (default) means a single support set
    equal to the parent set ``p``; empty ``p`` then means no support
    dependency. An explicitly empty list declares no way to be supported;
    an empty set inside the list is an anchor needing no support.
    """
    memory_id: str
    x: str
    s: str  # source_id
    t: float
    p: tuple[str, ...] = ()  # derivation path (parent memory ids)
    c: float = 0.5  # uncalibrated confidence in [0,1]
    v: str = "UNKNOWN"
    kind: str = "fact"  # fact | inference | hypothesis | instruction
    entity: str = ""
    version: str = ""
    meta: dict = field(default_factory=dict)
    support_sets: tuple[frozenset, ...] | None = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.c) or not 0.0 <= self.c <= 1.0:
            raise ValueError("confidence must be finite in [0,1]")
        if self.v not in VALIDITY_STATES:
            raise ValueError(f"validity must be one of {VALIDITY_STATES}")
        if self.support_sets is not None:
            normalized = []
            for support in self.support_sets:
                if isinstance(support, str):
                    raise ValueError("each support set must be a set of memory ids")
                members = frozenset(support)
                if not all(isinstance(m, str) for m in members):
                    raise ValueError("support_sets members must be memory ids")
                normalized.append(members)
            self.support_sets = tuple(normalized)

    def declared_support_sets(self) -> tuple[frozenset, ...]:
        """Effective OR-of-ANDs support declaration (see class docstring)."""
        if self.support_sets is not None:
            return self.support_sets
        if self.p:
            return (frozenset(self.p),)
        return (frozenset(),)  # no support dependency: anchored


class MemoryGraph:
    def __init__(self) -> None:
        self.records: dict[str, MemoryRecord] = {}
        self.edges: list[tuple[str, str, str]] = []  # (src, dst, type)

    def add(self, record: MemoryRecord) -> MemoryRecord:
        if record.memory_id in self.records:
            raise ValueError(f"duplicate memory_id {record.memory_id}")
        self.records[record.memory_id] = record
        for parent in record.p:
            self.add_edge(parent, record.memory_id, "derived_from")
        # Declared supports outside the derivation path must still reach
        # this record in downstream() so invalidation can evaluate it.
        support_members = set().union(*record.support_sets) \
            if record.support_sets else set()
        for member in sorted(support_members - set(record.p)):
            self.add_edge(member, record.memory_id, "supports")
        return record

    def add_edge(self, src: str, dst: str, edge_type: str) -> None:
        if edge_type not in EDGE_TYPES:
            raise ValueError(f"edge type must be one of {EDGE_TYPES}")
        self.edges.append((src, dst, edge_type))

    def downstream(self, memory_id: str) -> set[str]:
        seen, stack = set(), [memory_id]
        while stack:
            cur = stack.pop()
            for src, dst, etype in self.edges:
                if src == cur and etype in ("derived_from", "summarizes",
                                            "supports") and dst not in seen:
                    seen.add(dst)
                    stack.append(dst)
        return seen

    def invalidate(self, memory_id: str, new_state: str = "RETRACTED") -> dict:
        """Mark a record and cascade validity loss to downstream dependents.

        A downstream VALID record survives iff at least one of its minimal
        support sets (OR-of-ANDs, see MemoryRecord.support_sets) consists
        entirely of records that remain VALID, judged recursively. It is
        downgraded (CONFLICTED for RETRACTED roots, else STALE, as before)
        only when every support set contains a retracted/downgraded/missing
        member. Records whose support depends on a cycle with no external
        anchor are neither confirmed nor downgraded: their ``v`` is left
        unchanged (no new validity state), ``meta["undecided_cycle"]`` is
        set, and they are reported under ``undecided_cycle`` instead of
        silently picking a fixed point.

        Returns root/new_state/affected as before, plus survived,
        downgraded, support_changed (evaluated records whose active
        support sets differ from the declared ones), active_supports
        ({id: [sorted support sets still fully VALID]}; undecided records
        are omitted, not claimed active), and undecided_cycle.
        """
        if new_state not in VALIDITY_STATES:
            raise ValueError(new_state)
        if memory_id not in self.records:
            raise KeyError(memory_id)
        self.records[memory_id].v = new_state
        affected = self.downstream(memory_id)
        # Only VALID downstream records are evaluated; other states keep
        # their existing semantics and cannot support anyone.
        candidates = {mid for mid in affected
                      if mid != memory_id and mid in self.records
                      and self.records[mid].v == "VALID"}
        declared = {mid: self.records[mid].declared_support_sets()
                    for mid in candidates}
        status: dict[str, str] = {}  # candidate id -> "alive" | "dead"

        def member_state(mid: str) -> str:
            if mid == memory_id:
                return "alive" if new_state == "VALID" else "dead"
            if mid in candidates:
                return status.get(mid, "undecided")
            rec = self.records.get(mid)
            return "alive" if rec is not None and rec.v == "VALID" else "dead"

        # Three-valued fixpoint: alive needs one all-alive set, dead needs
        # every set hit by a dead member; the rest stays undecided, which
        # in a finite graph means support rests on an unanchored cycle.
        progress = True
        while progress:
            progress = False
            for mid in candidates:
                if mid in status:
                    continue
                sets = declared[mid]
                if any(all(member_state(m) == "alive" for m in s)
                       for s in sets):
                    status[mid] = "alive"
                elif all(any(member_state(m) == "dead" for m in s)
                         for s in sets):
                    status[mid] = "dead"
                else:
                    continue
                progress = True

        survived, downgraded, undecided = [], [], []
        support_changed, active_supports = [], {}
        downgrade_state = "CONFLICTED" if new_state == "RETRACTED" else "STALE"
        for mid in sorted(candidates):
            rec = self.records[mid]
            if mid not in status:
                undecided.append(mid)
                rec.meta["undecided_cycle"] = True
                continue
            rec.meta.pop("undecided_cycle", None)
            active = [s for s in declared[mid]
                      if all(member_state(m) == "alive" for m in s)]
            active_supports[mid] = [sorted(s) for s in active]
            rec.meta["active_supports"] = active_supports[mid]
            changed = len(active) != len(declared[mid])
            rec.meta["support_changed"] = changed
            if changed:
                support_changed.append(mid)
            if status[mid] == "alive":
                survived.append(mid)
            else:
                rec.v = downgrade_state
                downgraded.append(mid)
        return {"root": memory_id, "new_state": new_state,
                "affected": sorted(affected),
                "survived": survived, "downgraded": downgraded,
                "support_changed": support_changed,
                "active_supports": active_supports,
                "undecided_cycle": undecided}


def classify_error(record: MemoryRecord, registry: SourceRegistry,
                   *, now: float | None = None,
                   current_version: str = "") -> list[str]:
    """Rule-based heuristic M01-M15 detection. Interface, not ground truth."""
    hits: list[str] = []
    src = registry.get(record.s)
    m = record.meta
    if src is None:
        hits.append("M09")
    elif m.get("claimed_speaker") and m["claimed_speaker"] != src.speaker:
        hits.append("M01")
    if now is not None and m.get("ttl") is not None and now - record.t > m["ttl"] \
            and record.v == "VALID":
        hits.append("M02")
    if m.get("context_dropped"):
        hits.append("M03")
    if m.get("conditions_dropped"):
        hits.append("M04")
    if record.kind == "fact" and src is not None and src.kind in (
            "inference", "hypothesis"):
        hits.append("M05")
    if record.c >= 0.9 and m.get("evidence_count", 1) == 0:
        hits.append("M06")
    if m.get("contradiction_hidden"):
        hits.append("M07")
    if m.get("claimed_entity") and record.entity and \
            m["claimed_entity"] != record.entity:
        hits.append("M08")
    if m.get("retrieval_relevance", 1.0) < 0.3:
        hits.append("M10")
    if m.get("repetitions", 0) >= 3 and m.get("evidence_count", 1) <= 1:
        hits.append("M11")
    if record.kind == "instruction" and m.get("permanent") and \
            m.get("temporary_origin"):
        hits.append("M12")
    if m.get("generalized_from_single_case"):
        hits.append("M13")
    if current_version and record.version and record.version != current_version:
        hits.append("M14")
    if m.get("superseded_but_used"):
        hits.append("M15")
    return hits


def root_cause_attribution(graph: MemoryGraph, memory_id: str) -> dict:
    rec = graph.records[memory_id]
    ancestors, stack = set(), list(rec.p)
    while stack:
        cur = stack.pop()
        if cur in ancestors or cur not in graph.records:
            continue
        ancestors.add(cur)
        stack.extend(graph.records[cur].p)
    affected = graph.downstream(memory_id)
    s_score = 1.0 if rec.s else 0.0
    t_score = 1.0 if rec.t else 0.0
    p_score = 1.0 if rec.p or rec.kind == "fact" else 0.5
    d_score = 1.0 if affected or True else 0.0
    return {
        "root_node": memory_id, "ancestors": sorted(ancestors),
        "affected": sorted(affected), "validity": rec.v,
        "rca_components": {"source": s_score, "temporal": t_score,
                           "path": p_score, "dependency": d_score},
        "rca_score": round((s_score + t_score + p_score + d_score) / 4, 4),
        "suggested_repair": "re-verify source, then re-run downstream" ,
        "boundary": "heuristic attribution; not causal proof",
    }
