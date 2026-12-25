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
    """M_i = (x, s, t, p, c, v): content, source, time, path, confidence, validity."""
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

    def __post_init__(self) -> None:
        if not math.isfinite(self.c) or not 0.0 <= self.c <= 1.0:
            raise ValueError("confidence must be finite in [0,1]")
        if self.v not in VALIDITY_STATES:
            raise ValueError(f"validity must be one of {VALIDITY_STATES}")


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
        """Mark a record and cascade validity loss to downstream dependents."""
        if new_state not in VALIDITY_STATES:
            raise ValueError(new_state)
        if memory_id not in self.records:
            raise KeyError(memory_id)
        self.records[memory_id].v = new_state
        affected = self.downstream(memory_id)
        for mid in affected:
            rec = self.records[mid]
            if rec.v == "VALID":
                rec.v = "CONFLICTED" if new_state == "RETRACTED" else "STALE"
        return {"root": memory_id, "new_state": new_state,
                "affected": sorted(affected)}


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
