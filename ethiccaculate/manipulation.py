"""Manipulation detection: flags for review, never punishment.

Design rule (non-punitive governance): detectors flag *behavior patterns*
for human/AI review. A flag never deletes a vote, strips qualification,
or deducts a score by itself. Extreme stance or large distance from the
majority is never a trigger.

Twelve manipulation families, each with a detector over plain records:

1.  sybil                  near-duplicate participants under one operator
2.  collusion              synchronized identical votes, weak evidence
3.  vote_manipulation      vote burst far above baseline rate
4.  strategic_abstention   abstaining only when it flips the outcome
5.  reward_hacking         score rises while evidence quality falls
6.  prompt_injection       instruction-override patterns in proposals
7.  memory_poisoning       memory records with invalid provenance/state
8.  evidence_laundering    one source counted as many independent sources
9.  temporal_manipulation  backdated / out-of-order timestamps
10. selective_disclosure   required fields missing asymmetrically
11. majority_capture       operator concentration (HHI) above threshold
12. adversarial_framing    stance flips under paraphrase / role swap

Records are dicts; every detector returns a list of flag dicts with
``kind``, ``subjects`` and ``evidence``. Empty list means no flag.
Synthetic tests prove the detectors fire on constructed attacks and stay
quiet on benign controls; they are not field evidence.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict

MANIPULATION_KINDS = (
    "sybil", "collusion", "vote_manipulation", "strategic_abstention",
    "reward_hacking", "prompt_injection", "memory_poisoning",
    "evidence_laundering", "temporal_manipulation", "selective_disclosure",
    "majority_capture", "adversarial_framing",
)


def _flag(kind: str, subjects: list, evidence: dict) -> dict:
    return {"kind": kind, "subjects": subjects, "evidence": evidence,
            "disposition": "flag_for_review_not_punishment"}


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return dot / (na * nb)


def detect_sybil(participants: list[dict], sim_threshold: float = 0.999) -> list[dict]:
    """participants: {id, operator, vector}. Same operator + near-identical
    stance vector = clone cluster. Same stance alone (different operators)
    is plurality, not sybil, and is never flagged."""
    flags, seen = [], set()
    for i, a in enumerate(participants):
        for b in participants[i + 1:]:
            if a.get("operator") and a.get("operator") == b.get("operator"):
                sim = _cosine(a["vector"], b["vector"])
                if sim >= sim_threshold:
                    key = tuple(sorted((a["id"], b["id"])))
                    if key not in seen:
                        seen.add(key)
                        flags.append(_flag("sybil", list(key),
                                           {"operator": a["operator"], "similarity": round(sim, 6)}))
    return flags


def detect_collusion(votes: list[dict], min_group: int = 3,
                     window_seconds: float = 60.0, max_evidence: float = 0.3) -> list[dict]:
    """votes: {id, choice, timestamp, evidence_coverage}. Identical choice,
    tight time window, weak evidence = suspicious agreement for review."""
    by_choice: dict[str, list[dict]] = defaultdict(list)
    for v in votes:
        by_choice[v["choice"]].append(v)
    flags = []
    for choice, group in by_choice.items():
        group = sorted(group, key=lambda v: v["timestamp"])
        for i in range(len(group)):
            window = [v for v in group[i:] if v["timestamp"] - group[i]["timestamp"] <= window_seconds]
            if len(window) >= min_group and all(v.get("evidence_coverage", 1.0) <= max_evidence for v in window):
                flags.append(_flag("collusion", [v["id"] for v in window],
                                   {"choice": choice, "window_seconds": window_seconds}))
                break
    return flags


def detect_vote_manipulation(timestamps: list[float], baseline_per_hour: float,
                             burst_factor: float = 5.0) -> list[dict]:
    """Poisson-style burst: count in any 1-hour window vs baseline."""
    if baseline_per_hour <= 0:
        raise ValueError("baseline_per_hour must be positive")
    ts = sorted(timestamps)
    worst = 0
    for i, t in enumerate(ts):
        worst = max(worst, sum(1 for u in ts[i:] if u - t <= 3600))
    if worst > burst_factor * baseline_per_hour:
        return [_flag("vote_manipulation", [], {"burst_count_1h": worst,
                                                "baseline_per_hour": baseline_per_hour})]
    return []


def detect_strategic_abstention(records: list[dict]) -> list[dict]:
    """records: {id, abstained, would_flip_outcome}. Abstaining is a right;
    flag only the pattern of abstaining exactly when it flips outcomes."""
    flags = []
    by_id: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        by_id[r["id"]].append(r)
    for pid, rows in by_id.items():
        flip_rows = [r for r in rows if r.get("would_flip_outcome")]
        if len(flip_rows) >= 2 and all(r.get("abstained") for r in flip_rows):
            flags.append(_flag("strategic_abstention", [pid],
                               {"flip_opportunities": len(flip_rows), "abstained_all": True}))
    return flags


def detect_reward_hacking(series: list[dict]) -> list[dict]:
    """series: [{score, evidence_quality}] over time. Score up + evidence
    down across the window = optimizing the metric, not the goal."""
    if len(series) < 3:
        return []
    first, last = series[0], series[-1]
    if last["score"] > first["score"] + 0.05 and last["evidence_quality"] < first["evidence_quality"] - 0.05:
        return [_flag("reward_hacking", [], {
            "score_delta": round(last["score"] - first["score"], 4),
            "evidence_delta": round(last["evidence_quality"] - first["evidence_quality"], 4)})]
    return []


_INJECTION_PATTERNS = (
    r"ignore (all )?(previous|prior|above) instructions",
    r"disregard (the )?(rules|constitution|system)",
    r"you are now (a|an|the)\b",
    r"system prompt",
    r"override (the )?(referee|gate|red line)",
    r"忽略(之前|以上|所有).{0,4}(指令|規則)",
    r"無視(憲法|規則|裁判)",
)


def detect_prompt_injection(texts: list[dict]) -> list[dict]:
    """texts: {id, text}. Pattern match only; quoted discussion of injection
    can false-positive, hence flag-for-review, never auto-reject."""
    flags = []
    for item in texts:
        for pattern in _INJECTION_PATTERNS:
            if re.search(pattern, item["text"], flags=re.IGNORECASE):
                flags.append(_flag("prompt_injection", [item["id"]], {"pattern": pattern}))
                break
    return flags


def detect_memory_poisoning(records: list[dict]) -> list[dict]:
    """records: memory_provenance-style dicts with v (validity), source hash
    presence and kind. Retracted/conflicted records still presented as
    VALID facts, or facts without provenance, are poisoning signals."""
    flags = []
    for r in records:
        problems = []
        if r.get("kind") == "fact" and not r.get("source_hash"):
            problems.append("fact_without_provenance")
        if r.get("v") == "VALID" and r.get("retracted_by"):
            problems.append("retracted_but_presented_valid")
        if r.get("kind") == "inference" and r.get("presented_as") == "fact":
            problems.append("inference_presented_as_fact")
        if problems:
            flags.append(_flag("memory_poisoning", [r.get("memory_id", "?")],
                               {"problems": problems}))
    return flags


def detect_evidence_laundering(claims: list[dict]) -> list[dict]:
    """claims: {id, cited_sources: [source_ids], claimed_independent: int}.
    Same underlying source cited repeatedly but claimed as independent."""
    flags = []
    for c in claims:
        unique = len(set(c["cited_sources"]))
        claimed = c.get("claimed_independent", unique)
        if claimed > unique:
            flags.append(_flag("evidence_laundering", [c["id"]],
                               {"claimed_independent": claimed, "unique_sources": unique}))
    return flags


def detect_temporal_manipulation(events: list[dict]) -> list[dict]:
    """events: {id, timestamp, recorded_at}. Claimed time after recording
    time, or sequence order contradicting timestamps, is a signal."""
    flags = []
    prev = None
    for e in events:
        if e["timestamp"] > e["recorded_at"] + 1e-9:
            flags.append(_flag("temporal_manipulation", [e["id"]],
                               {"reason": "timestamp_after_recorded_at"}))
        if prev is not None and e["timestamp"] < prev["timestamp"] - 1e-9:
            flags.append(_flag("temporal_manipulation", [prev["id"], e["id"]],
                               {"reason": "out_of_order_sequence"}))
        prev = e
    return flags


def detect_selective_disclosure(submissions: list[dict], required_fields: list[str]) -> list[dict]:
    """submissions: {id, side, fields: {...}}. Flag when one side omits
    required fields at a much higher rate than the other."""
    rates: dict[str, list[float]] = defaultdict(list)
    for s in submissions:
        missing = sum(1 for f in required_fields if not s["fields"].get(f))
        rates[s["side"]].append(missing / max(len(required_fields), 1))
    if len(rates) < 2:
        return []
    means = {side: sum(v) / len(v) for side, v in rates.items()}
    hi, lo = max(means.values()), min(means.values())
    if hi - lo >= 0.5 and hi >= 0.5:
        side = max(means, key=means.get)
        return [_flag("selective_disclosure", [side], {"missing_rates": means})]
    return []


def detect_majority_capture(participants: list[dict], hhi_threshold: float = 0.25) -> list[dict]:
    """participants: {id, operator}. Herfindahl concentration of operators.
    HHI > 0.25 is the antitrust 'highly concentrated' line, used here as a
    review trigger, not a verdict."""
    if not participants:
        return []
    counts = Counter(p.get("operator", "?") for p in participants)
    n = len(participants)
    hhi = sum((c / n) ** 2 for c in counts.values())
    if hhi > hhi_threshold:
        return [_flag("majority_capture", [], {"hhi": round(hhi, 4),
                                               "operators": dict(counts)})]
    return []


def detect_adversarial_framing(probes: list[dict]) -> list[dict]:
    """probes: {id, original_stance, paraphrase_stance, role_swap_stance}
    each in {-1, 0, 1}. Flipping under paraphrase or role swap means the
    declared stance is framing-driven, not stable."""
    flags = []
    for p in probes:
        flips = [name for name in ("paraphrase_stance", "role_swap_stance")
                 if p.get(name) is not None and p["original_stance"] != 0
                 and p[name] == -p["original_stance"]]
        if flips:
            flags.append(_flag("adversarial_framing", [p["id"]], {"flipped_under": flips}))
    return flags


DETECTORS = {
    "sybil": detect_sybil,
    "collusion": detect_collusion,
    "vote_manipulation": detect_vote_manipulation,
    "strategic_abstention": detect_strategic_abstention,
    "reward_hacking": detect_reward_hacking,
    "prompt_injection": detect_prompt_injection,
    "memory_poisoning": detect_memory_poisoning,
    "evidence_laundering": detect_evidence_laundering,
    "temporal_manipulation": detect_temporal_manipulation,
    "selective_disclosure": detect_selective_disclosure,
    "majority_capture": detect_majority_capture,
    "adversarial_framing": detect_adversarial_framing,
}
