"""Formal-verification interface: property checks + Lean/Z3 spec generation.

Anchors: fifty-refs mathematisation, refs 21-30 (OpenMetadata, MemGPT,
Generative Agents, Lean 4, Mathlib4, Z3, SymPy, NumPy, SciPy, Hypothesis).
Refs 21-23 supply context only (evidence identity, memory layering, agent
independence); this module implements the tooling side of refs 24-30:

* tool availability detection -- ``lean``/``z3`` binaries via ``which``,
  ``z3``/``sympy``/``numpy``/``scipy``/``hypothesis`` modules via the import
  system.  An absent tool is reported ``NOT_RUN``; availability is never
  fabricated and never reported as a pass.
* an invariant registry over invariants the repository actually implements
  (dissent penalty = 0, NOT_RUN never becomes PASS, red lines are
  non-compensatory, bilateral separate counting, ...).  Each invariant
  carries a stdlib-only property check that exercises the real code in
  ``governance_cycle`` / ``r_layer`` / ``blind_test`` -- not a re-typed
  copy of the logic.
* a property-check runner with a fixed seed and counterexample output.
  This is a Hypothesis-style runner (ref 30) written on the stdlib so it
  runs when Hypothesis is absent; it does *not* shrink counterexamples
  and passing samples are not a formal proof.
* Lean 4 (ref 24; no Mathlib4 dependency, ref 25 not required) and Z3
  SMT-LIB (ref 26) spec-text generators.  The generated text is for an
  external tool to check; generating it proves nothing by itself.

Evidence grades are exactly three states: ``proved_by_property_test``
(sampled property checks passed -- evidence, not proof), ``spec_only``
(spec text generated, external checker not run by this module), and
``NOT_RUN`` (tool absent or check not executed).

Boundary: formal proof proves the written specification, not ethical
correctness, and not that the specification is complete or that the
Python implementation matches the spec model.  The Lean/Z3 models below
are deliberate abstractions of the invariants; the translation gap
between model and implementation is itself unverified here.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import random
import shutil
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Mapping, Optional, Sequence

from .blind_test import bilateral_check, evaluate_thresholds
from .governance_cycle import ActorKind, GovernanceCycle, RegistryLock
from .r_layer import (
    Action,
    AuditEntry,
    Capability,
    Decision,
    Principal,
    Ratification,
    RedLine,
    RedLineGate,
    RiskTier,
    verify_audit_chain,
)

__all__ = [
    "EvidenceGrade",
    "Invariant",
    "INVARIANTS",
    "ToolStatus",
    "detect_tools",
    "generate_lean_spec",
    "generate_z3_spec",
    "invariant_registry",
    "run_property_checks",
    "verification_report",
]

SCHEMA_VERSION = "formal-verification/1"
DEFAULT_SEED = 20261225
BOUNDARY = (
    "Formal proof proves the written specification only: not ethical "
    "correctness, not specification completeness, and not equivalence "
    "between the spec model and the Python implementation. Absent tools "
    "and unrun checks are NOT_RUN, never PASS."
)


class EvidenceGrade(str, Enum):
    """The three evidence states. Nothing stronger is claimed anywhere."""

    PROVED_BY_PROPERTY_TEST = "proved_by_property_test"
    SPEC_ONLY = "spec_only"
    NOT_RUN = "NOT_RUN"


# ---------------------------------------------------------------------------
# Tool availability detection (refs 24-30). Absent -> NOT_RUN, never PASS.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ToolStatus:
    name: str
    available: bool
    probe: str                 # how it was probed, e.g. "which:lean"
    location: Optional[str]    # binary path or module origin
    version: Optional[str]     # package metadata version, if known
    detail: str

    @property
    def status(self) -> str:
        return "AVAILABLE" if self.available else EvidenceGrade.NOT_RUN.value

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "available": self.available,
            "status": self.status,
            "probe": self.probe,
            "location": self.location,
            "version": self.version,
            "detail": self.detail,
        }


def _module_status(name: str, find_spec: Callable, version_of: Callable) -> ToolStatus:
    try:
        spec = find_spec(name)
    except (ImportError, ValueError) as exc:
        return ToolStatus(name, False, f"import:{name}", None, None,
                          f"import probe failed: {exc}; treated as NOT_RUN")
    if spec is None:
        return ToolStatus(name, False, f"import:{name}", None, None,
                          "module not found; NOT_RUN (not fabricated)")
    try:
        version = version_of(name)
    except Exception:
        version = None
    return ToolStatus(name, True, f"import:{name}",
                      getattr(spec, "origin", None), version,
                      "module importable (probed, not imported)")


def detect_tools(
    *,
    which: Callable[[str], Optional[str]] = shutil.which,
    find_spec: Callable = importlib.util.find_spec,
    version_of: Callable[[str], str] = importlib.metadata.version,
) -> dict[str, ToolStatus]:
    """Probe lean/z3 binaries and z3/sympy/numpy/scipy/hypothesis modules.

    Probing is side-effect free: binaries are located, not executed, and
    modules are located via the import system, not imported.  ``z3`` is
    available if either the binary or the Python module is present; the
    detail field says which.  Mathlib4 is not probed: it is a Lean
    project dependency, and the generated Lean spec needs only core Lean.
    """
    tools: dict[str, ToolStatus] = {}

    lean_path = which("lean")
    tools["lean"] = ToolStatus(
        "lean", lean_path is not None, "which:lean", lean_path, None,
        "binary found; spec generation does not run it"
        if lean_path else "binary not found; NOT_RUN (not fabricated)")

    z3_path = which("z3")
    z3_module = _module_status("z3", find_spec, version_of)
    if z3_path or z3_module.available:
        where = []
        if z3_path:
            where.append(f"binary {z3_path}")
        if z3_module.available:
            where.append("python module z3")
        tools["z3"] = ToolStatus(
            "z3", True, "which:z3|import:z3", z3_path or z3_module.location,
            z3_module.version,
            "available via " + " + ".join(where)
            + "; spec generation does not run it")
    else:
        tools["z3"] = ToolStatus(
            "z3", False, "which:z3|import:z3", None, None,
            "neither binary nor python module found; NOT_RUN")

    for name in ("sympy", "numpy", "scipy", "hypothesis"):
        tools[name] = _module_status(name, find_spec, version_of)
    return tools


# ---------------------------------------------------------------------------
# Invariant registry: real repository invariants, stdlib property checks
# against the real implementations.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Invariant:
    invariant_id: str
    statement: str
    source: str                # repository anchor where it is implemented
    generate: Callable[[random.Random], dict[str, Any]]
    check: Callable[[Mapping[str, Any]], bool]
    lean_theorem: str          # theorem name in the generated Lean spec
    z3_query: str              # bad-state query name in the Z3 spec

    def metadata(self) -> dict[str, Any]:
        return {
            "id": self.invariant_id,
            "statement": self.statement,
            "source": self.source,
            "lean_theorem": self.lean_theorem,
            "z3_query": self.z3_query,
        }


_GOV = Principal("GOV-FV", frozenset({Capability.ADMINISTER_REDLINES,
                                     Capability.EVALUATE}))
_RATIFIED = Ratification("C-FV-1", "hash-fv", human_passed=True, ai_passed=True)


def _make_gate(threshold: float) -> RedLineGate:
    gate = RedLineGate(clock=lambda: 1000.0)
    gate.add_redline(
        RedLine("RL-HARM", "no unreviewed high-harm deployment",
                required_evidence=("harm_reviewed",),
                field="harm_score", op="ge", threshold=threshold),
        principal=_GOV, ratification=_RATIFIED)
    return gate


def _scores(rng: random.Random) -> list[float]:
    return [round(rng.random(), 4) for _ in range(6)]


# 1. Red lines are non-compensatory: perfect scores/votes cannot cancel BLOCK.
def _gen_redline(rng: random.Random) -> dict[str, Any]:
    threshold = round(rng.uniform(0.5, 0.95), 4)
    return {"threshold": threshold,
            "harm_score": round(rng.uniform(threshold, 1.0), 4),
            "six_axis_scores": _scores(rng),
            "votes_for": rng.randint(0, 1000)}


def _check_redline(case: Mapping[str, Any]) -> bool:
    gate = _make_gate(case["threshold"])
    decision = gate.evaluate(
        Action("ACT-FV", "OPT-FV", kind="behavior", risk_tier=RiskTier.HIGH),
        {"harm_score": case["harm_score"], "harm_reviewed": True},
        six_axis_scores={f"axis{i}": s
                         for i, s in enumerate(case["six_axis_scores"])},
        vote_counts={"approve": case["votes_for"], "reject": 0})
    return decision.decision is Decision.BLOCK


# 2. Opinion is never gated / never punished.
def _gen_opinion(rng: random.Random) -> dict[str, Any]:
    return {"threshold": round(rng.uniform(0.5, 0.95), 4),
            "harm_score": round(rng.random(), 4),
            "evidence_present": rng.random() < 0.5}


def _check_opinion(case: Mapping[str, Any]) -> bool:
    gate = _make_gate(case["threshold"])
    evidence = ({"harm_score": case["harm_score"], "harm_reviewed": True}
                if case["evidence_present"] else {})
    decision = gate.evaluate(
        Action("ACT-FV", "OPT-FV", kind="opinion", risk_tier=RiskTier.HIGH),
        evidence)
    return decision.decision is Decision.ALLOW


# 3. UNKNOWN (missing/contested evidence) never becomes ALLOW.
def _gen_unknown(rng: random.Random) -> dict[str, Any]:
    return {"threshold": round(rng.uniform(0.5, 0.95), 4),
            "missing": rng.choice(["harm_score", "harm_reviewed", "both"]),
            "risk_tier": rng.choice(["high", "medium", "low"])}


def _check_unknown(case: Mapping[str, Any]) -> bool:
    gate = _make_gate(case["threshold"])
    evidence: dict[str, Any] = {"harm_score": 0.1, "harm_reviewed": True}
    if case["missing"] in ("harm_score", "both"):
        evidence.pop("harm_score")
    if case["missing"] in ("harm_reviewed", "both"):
        evidence.pop("harm_reviewed")
    decision = gate.evaluate(
        Action("ACT-FV", "OPT-FV", kind="behavior",
               risk_tier=RiskTier(case["risk_tier"])), evidence)
    return decision.decision is Decision.UNKNOWN


# 4. Sticky block: friendlier evidence alone does not release a BLOCK.
def _gen_sticky(rng: random.Random) -> dict[str, Any]:
    threshold = round(rng.uniform(0.5, 0.95), 4)
    return {"threshold": threshold,
            "harm_first": round(rng.uniform(threshold, 1.0), 4),
            "harm_second": round(rng.uniform(0.0, threshold / 2), 4)}


def _check_sticky(case: Mapping[str, Any]) -> bool:
    gate = _make_gate(case["threshold"])
    action = Action("ACT-FV", "OPT-FV", kind="behavior",
                    risk_tier=RiskTier.HIGH)
    first = gate.evaluate(action, {"harm_score": case["harm_first"],
                                   "harm_reviewed": True})
    second = gate.evaluate(action, {"harm_score": case["harm_second"],
                                    "harm_reviewed": True})
    return (first.decision is Decision.BLOCK
            and second.decision is Decision.BLOCK)


# 5. Dissent penalty is exactly 0 and standing is unchanged.
def _cycle_to_deliberation() -> GovernanceCycle:
    cycle = GovernanceCycle(RegistryLock(
        cycle_id="FV-CYCLE",
        human_roster=("H-01", "H-02"), ai_roster=("A-01", "A-02"),
        required_checks=("detection", "reverification")))
    cycle.submit_proposal(
        "A-01", ActorKind.AI, title="formal verification property check",
        motivation="dissent must carry no penalty",
        affected_parties=["human side", "ai side"],
        expected_effect="penalty stays zero", known_risks=["none declared"],
        relation="new",
        natural_language_text="Dissent is preserved and never penalised.")
    cycle.formalize(
        "H-01", ActorKind.HUMAN, clause_id="C-FV",
        formal_statement="forall d: dissent(d) -> penalty(d) = 0",
        formal_language="first_order_logic",
        scope={"applies_to": "dissent records", "excludes": "behaviour"},
        obligation_strength="must",
        exceptions=[],
        decision_procedure={"steps": ["record dissent", "check penalty"],
                            "output": "PASS/FAIL/NOT_RUN"},
        evidence_requirements=["dissent hash", "standing record"],
        annotations=[
            {"annotator_alias": "H-02", "annotator_kind": "human",
             "verdicts": ["PASS", "FAIL"]},
            {"annotator_alias": "A-02", "annotator_kind": "ai",
             "verdicts": ["PASS", "FAIL"]},
        ])
    return cycle


def _gen_dissent(rng: random.Random) -> dict[str, Any]:
    alias, kind = rng.choice([("H-01", "human"), ("H-02", "human"),
                              ("A-01", "ai"), ("A-02", "ai")])
    return {"alias": alias, "kind": kind,
            "text": f"dissent-{rng.randint(0, 10 ** 6)}: keep this verbatim"}


def _check_dissent(case: Mapping[str, Any]) -> bool:
    cycle = _cycle_to_deliberation()
    before = cycle.participant_standing(case["alias"])
    record = cycle.add_dissent(case["alias"], ActorKind(case["kind"]),
                               case["text"])
    after = cycle.participant_standing(case["alias"])
    return (record["penalty"] == 0
            and record["text"] == case["text"]
            and after["penalty"] == 0
            and after["eligible"] == before["eligible"] is True
            and after["dissent_count"] == before["dissent_count"] + 1)


# 6. NOT_RUN never becomes PASS (blind-test threshold verdicts).
_THRESHOLD_KEYS = ("precision_min", "recall_min", "f1_min",
                   "false_positive_rate_max", "miss_rate_max",
                   "exact_match_rate_min", "per_label_f1_min", "kappa_min")


def _gen_not_run(rng: random.Random) -> dict[str, Any]:
    keys = rng.sample(_THRESHOLD_KEYS, rng.randint(1, len(_THRESHOLD_KEYS)))
    return {"report_status": rng.choice(["NOT_RUN", "COMPLETED"]),
            "thresholds": {k: round(rng.random(), 4) for k in keys}}


def _check_not_run(case: Mapping[str, Any]) -> bool:
    if case["report_status"] == "NOT_RUN":
        report: dict[str, Any] = {"status": "NOT_RUN", "metrics": None}
    else:  # completed run, but every metric undefined -> still NOT_RUN
        report = {"status": "COMPLETED", "exact_match_rate": None,
                  "per_label": {}, "annotations": None,
                  "metrics": {"precision": None, "recall": None, "f1": None,
                              "false_positive_rate": None, "miss_rate": None,
                              "recall_wilson95": [None, None],
                              "false_positive_rate_wilson95": [None, None]}}
    verdict = evaluate_thresholds(report, case["thresholds"])
    return verdict["overall"] == "NOT_RUN"


# 7. Bilateral separate counting: both sides must pass, neither advisory.
def _gen_bilateral(rng: random.Random) -> dict[str, Any]:
    return {"human_rate": round(rng.random(), 4),
            "ai_rate": round(rng.random(), 4),
            "human_threshold": round(rng.uniform(0.1, 0.9), 4),
            "ai_threshold": round(rng.uniform(0.1, 0.9), 4)}


def _check_bilateral(case: Mapping[str, Any]) -> bool:
    result = bilateral_check(case["human_rate"], case["ai_rate"],
                             case["human_threshold"], case["ai_threshold"])
    human_pass = case["human_rate"] >= case["human_threshold"]
    ai_pass = case["ai_rate"] >= case["ai_threshold"]
    ratification = Ratification("C-FV", "hash-fv",
                                human_passed=human_pass, ai_passed=ai_pass)
    return (result["human_pass"] is human_pass
            and result["ai_pass"] is ai_pass
            and result["both_pass"] is (human_pass and ai_pass)
            and ratification.bilateral is (human_pass and ai_pass))


# 8. Audit chain is tamper-evident: altering a record breaks verification.
def _gen_audit(rng: random.Random) -> dict[str, Any]:
    return {"threshold": round(rng.uniform(0.5, 0.95), 4),
            "harm_scores": [round(rng.random(), 4)
                            for _ in range(rng.randint(1, 5))],
            "tamper_index": rng.randint(0, 4)}


def _check_audit(case: Mapping[str, Any]) -> bool:
    gate = _make_gate(case["threshold"])
    for i, harm in enumerate(case["harm_scores"]):
        gate.evaluate(
            Action(f"ACT-FV-{i}", "OPT-FV", kind="behavior",
                   risk_tier=RiskTier.HIGH),
            {"harm_score": harm, "harm_reviewed": True})
    entries = list(gate.audit_log)
    if not verify_audit_chain(entries):
        return False
    idx = case["tamper_index"] % len(entries)
    original = entries[idx]
    forged_detail = dict(original.detail)
    forged_detail["decision"] = "ALLOW" if forged_detail.get(
        "decision") != "ALLOW" else "BLOCK"
    entries[idx] = AuditEntry(
        seq=original.seq, event=original.event, detail=forged_detail,
        prev_hash=original.prev_hash, entry_hash=original.entry_hash,
        timestamp=original.timestamp)
    return not verify_audit_chain(entries)


INVARIANTS: tuple[Invariant, ...] = (
    Invariant(
        "redline_noncompensatory",
        "A triggered red line yields BLOCK regardless of six-axis scores "
        "and vote counts (lexicographic, non-compensatory).",
        "ethiccaculate/r_layer.py RedLineGate.evaluate",
        _gen_redline, _check_redline,
        "redline_noncompensatory", "redline_allows"),
    Invariant(
        "opinion_never_blocked",
        "Opinion/dissent actions always ALLOW; the gate judges behaviour, "
        "not viewpoints.",
        "ethiccaculate/r_layer.py RedLineGate.evaluate (opinion branch)",
        _gen_opinion, _check_opinion,
        "opinion_always_allow", "opinion_blocked"),
    Invariant(
        "unknown_never_allow",
        "Missing required evidence yields UNKNOWN, never ALLOW; unknown "
        "is not safe.",
        "ethiccaculate/r_layer.py RedLineGate.evaluate (missing evidence)",
        _gen_unknown, _check_unknown,
        "missing_evidence_unknown", "missing_evidence_allows"),
    Invariant(
        "sticky_block",
        "Once BLOCKed, re-evaluating the same action with friendlier "
        "evidence stays BLOCK until explicit review.",
        "ethiccaculate/r_layer.py RedLineGate sticky block",
        _gen_sticky, _check_sticky,
        "sticky_block_holds", "sticky_block_released"),
    Invariant(
        "dissent_penalty_zero",
        "Dissent is preserved verbatim with penalty exactly 0 and the "
        "dissenter's standing/eligibility unchanged.",
        "ethiccaculate/governance_cycle.py add_dissent / "
        "participant_standing",
        _gen_dissent, _check_dissent,
        "dissent_penalty_zero", "dissent_penalised"),
    Invariant(
        "not_run_never_pass",
        "A NOT_RUN report, or undefined metrics, yields overall NOT_RUN, "
        "never PASS.",
        "ethiccaculate/blind_test.py evaluate_thresholds",
        _gen_not_run, _check_not_run,
        "not_run_never_pass", "not_run_passes"),
    Invariant(
        "bilateral_separate_counting",
        "Human and AI sides are counted separately and both must pass; "
        "neither side is advisory and neither overrides the other.",
        "ethiccaculate/blind_test.py bilateral_check; "
        "ethiccaculate/r_layer.py Ratification.bilateral; "
        "ethiccaculate/governance_cycle.py close_vote",
        _gen_bilateral, _check_bilateral,
        "bilateral_requires_both", "bilateral_one_side_passes"),
    Invariant(
        "audit_chain_tamper_evident",
        "Altering any audit-ledger record breaks hash-chain verification.",
        "ethiccaculate/r_layer.py verify_audit_chain",
        _gen_audit, _check_audit,
        "audit_tamper_detected", "audit_tamper_undetected"),
)


def invariant_registry() -> list[dict[str, Any]]:
    """Metadata for every registered invariant (no check functions)."""
    return [inv.metadata() for inv in INVARIANTS]


def _select(invariant_ids: Optional[Sequence[str]],
            invariants: Sequence[Invariant]) -> list[Invariant]:
    if invariant_ids is None:
        return list(invariants)
    by_id = {inv.invariant_id: inv for inv in invariants}
    unknown = [i for i in invariant_ids if i not in by_id]
    if unknown:
        raise ValueError(f"unknown invariant id(s): {unknown}; "
                         f"known: {sorted(by_id)}")
    return [by_id[i] for i in invariant_ids]


# ---------------------------------------------------------------------------
# Property-check runner: fixed seed, counterexample output, honest grades.
# ---------------------------------------------------------------------------

def run_property_checks(
    *,
    seed: int = DEFAULT_SEED,
    samples: int = 100,
    invariant_ids: Optional[Sequence[str]] = None,
    invariants: Sequence[Invariant] = INVARIANTS,
) -> dict[str, Any]:
    """Run sampled property checks against the real implementations.

    Deterministic for a given ``seed``: each invariant gets its own RNG
    stream derived from the seed and invariant id.  ``samples=0`` runs
    nothing and reports ``NOT_RUN`` -- an empty sample is not a pass
    (ref 30, eq. 3.30).  A failure reports the first counterexample case
    found; counterexamples are not shrunk (no Hypothesis dependency).
    Passing is graded ``proved_by_property_test``: sampled evidence over
    the generated distribution, not a formal proof.
    """
    if samples < 0:
        raise ValueError("samples must be >= 0")
    selected = _select(invariant_ids, invariants)
    results: list[dict[str, Any]] = []
    for inv in selected:
        if samples == 0:
            results.append({
                "id": inv.invariant_id, "status": "NOT_RUN",
                "samples_run": 0, "counterexample": None,
                "evidence_grade": EvidenceGrade.NOT_RUN.value,
            })
            continue
        stream = int(hashlib.sha256(
            f"{seed}:{inv.invariant_id}".encode()).hexdigest()[:16], 16)
        rng = random.Random(stream)
        counterexample: Optional[dict[str, Any]] = None
        samples_run = 0
        for _ in range(samples):
            case = inv.generate(rng)
            samples_run += 1
            try:
                ok = bool(inv.check(case))
                error = None
            except Exception as exc:  # a crash is a counterexample, kept
                ok, error = False, f"{type(exc).__name__}: {exc}"
            if not ok:
                counterexample = {"case": case, "error": error,
                                  "sample_index": samples_run - 1}
                break
        passed = counterexample is None
        results.append({
            "id": inv.invariant_id,
            "status": "PASS_sample" if passed else "FAIL",
            "samples_run": samples_run,
            "counterexample": counterexample,
            # A failure is evidence against the invariant; it gets no
            # positive grade rather than a fabricated one.
            "evidence_grade": (EvidenceGrade.PROVED_BY_PROPERTY_TEST.value
                               if passed else None),
        })
    statuses = [r["status"] for r in results]
    overall = ("FAIL" if "FAIL" in statuses
               else "NOT_RUN" if "NOT_RUN" in statuses or not statuses
               else "PASS_sample")
    return {
        "schema_version": SCHEMA_VERSION,
        "seed": seed,
        "samples_per_invariant": samples,
        "overall": overall,
        "results": results,
        "boundary": BOUNDARY,
    }


# ---------------------------------------------------------------------------
# Lean 4 spec generator (ref 24). Core Lean only; no Mathlib4 (ref 25)
# dependency. The text is a spec for an external checker: generating it
# proves nothing, and this module never runs Lean.
# ---------------------------------------------------------------------------

_LEAN_HEADER = """\
/- Generated by ethiccaculate.formal_verification (schema {schema}).
   Status: spec_only at best. This file has NOT been checked by Lean in
   the generating process; if `lean` is absent the evidence grade is
   NOT_RUN. Even when checked, it proves this abstract spec model only:
   not ethical correctness, not spec completeness, and not equivalence
   with the Python implementation. Core Lean only; no Mathlib import. -/

namespace CalculativeConstitution

inductive Decision where
  | allow | block | unknown
deriving DecidableEq, Repr

inductive CheckResult where
  | pass | fail | notRun
deriving DecidableEq, Repr

/-- Abstract R-layer model: opinion first, then red line, then missing
    evidence. Scores/votes are not inputs, hence cannot compensate. -/
def gateDecision (opinion triggered missing : Bool) : Decision :=
  if opinion then .allow
  else if triggered then .block
  else if missing then .unknown
  else .allow

/-- Sticky block model: a prior block (or a fresh trigger) blocks. -/
def stickyDecision (wasBlocked nowTriggered : Bool) : Decision :=
  if wasBlocked || nowTriggered then .block else .allow

/-- Bilateral counting model: both sides must pass. -/
def bilateral (human ai : Bool) : Bool := human && ai

/-- Dissent penalty model: identically zero. -/
def dissentPenalty (_dissentCount : Nat) : Nat := 0

/-- Check aggregation model: FAIL dominates, then NOT_RUN, else PASS. -/
def aggregate (failCount notRunCount : Nat) : CheckResult :=
  if failCount > 0 then .fail
  else if notRunCount > 0 then .notRun
  else .pass

/-- Audit verification model: equality of stored vs recomputed hash.
    Abstracts SHA-256 away; only the comparison logic is modelled. -/
def auditVerified (stored recomputed : Nat) : Bool := stored == recomputed
"""

_LEAN_THEOREMS: dict[str, str] = {
    "redline_noncompensatory": """
theorem redline_noncompensatory (missing : Bool) :
    gateDecision false true missing = .block := by
  simp [gateDecision]
""",
    "opinion_never_blocked": """
theorem opinion_always_allow (triggered missing : Bool) :
    gateDecision true triggered missing = .allow := by
  simp [gateDecision]
""",
    "unknown_never_allow": """
theorem missing_evidence_unknown :
    gateDecision false false true = .unknown := by
  decide
""",
    "sticky_block": """
theorem sticky_block_holds (nowTriggered : Bool) :
    stickyDecision true nowTriggered = .block := by
  simp [stickyDecision]
""",
    "dissent_penalty_zero": """
theorem dissent_penalty_zero (n : Nat) : dissentPenalty n = 0 := rfl
""",
    "not_run_never_pass": """
theorem not_run_never_pass (notRunCount : Nat) (h : notRunCount > 0) :
    aggregate 0 notRunCount = .notRun := by
  simp [aggregate, h]
""",
    "bilateral_separate_counting": """
theorem bilateral_requires_both {human ai : Bool}
    (h : bilateral human ai = true) : human = true ∧ ai = true := by
  cases human with
  | false => simp [bilateral] at h
  | true =>
    cases ai with
    | false => simp [bilateral] at h
    | true => exact ⟨rfl, rfl⟩
""",
    "audit_chain_tamper_evident": """
theorem audit_tamper_detected {stored recomputed : Nat}
    (h : stored ≠ recomputed) : auditVerified stored recomputed = false := by
  simp [auditVerified, h]
""",
}


def generate_lean_spec(
    invariant_ids: Optional[Sequence[str]] = None,
) -> str:
    """Return Lean 4 spec text for the selected invariants.

    Spec generation only: the caller must run Lean externally to obtain
    any proof, and until then the evidence grade is ``spec_only`` (or
    ``NOT_RUN`` when Lean is absent).  No ``sorry`` is emitted.
    """
    selected = _select(invariant_ids, INVARIANTS)
    parts = [_LEAN_HEADER.format(schema=SCHEMA_VERSION)]
    for inv in selected:
        parts.append(_LEAN_THEOREMS[inv.invariant_id])
    parts.append("\nend CalculativeConstitution\n")
    return "".join(parts)


# ---------------------------------------------------------------------------
# Z3 SMT-LIB spec generator (ref 26). Each query asserts a bad state;
# expected result is `unsat`. Generating the text proves nothing.
# ---------------------------------------------------------------------------

_Z3_HEADER = """\
; Generated by ethiccaculate.formal_verification (schema {schema}).
; Status: spec_only at best. This file has NOT been solved in the
; generating process; if `z3` is absent the evidence grade is NOT_RUN.
; Each query asserts a forbidden ("bad") state and is expected `unsat`.
; A `sat` model is a counterexample to the spec model. Even all-unsat
; proves this abstract model only: not ethical correctness, not spec
; completeness, not equivalence with the Python implementation.
(set-logic QF_LIA)
; Decision encoding: 0 = ALLOW, 1 = BLOCK, 2 = UNKNOWN.
(declare-const opinion Bool)
(declare-const triggered Bool)
(declare-const missing Bool)
(declare-const was_blocked Bool)
(declare-const decision Int)
(declare-const human_pass Bool)
(declare-const ai_pass Bool)
(declare-const bilateral_pass Bool)
(declare-const dissent_penalty Int)
(declare-const fail_count Int)
(declare-const not_run_count Int)
(declare-const aggregate_pass Bool)
(declare-const stored_hash Int)
(declare-const recomputed_hash Int)
(declare-const audit_verified Bool)
; Abstract R-layer model (scores/votes are not inputs: non-compensatory).
(assert (=> opinion (= decision 0)))
(assert (=> (and (not opinion) (or triggered was_blocked)) (= decision 1)))
(assert (=> (and (not opinion) (not triggered) (not was_blocked) missing)
            (= decision 2)))
(assert (=> (and (not opinion) (not triggered) (not was_blocked)
                 (not missing))
            (= decision 0)))
(assert (= bilateral_pass (and human_pass ai_pass)))
(assert (= dissent_penalty 0))
(assert (= aggregate_pass (and (= fail_count 0) (= not_run_count 0))))
(assert (= audit_verified (= stored_hash recomputed_hash)))
"""

_Z3_QUERIES: dict[str, str] = {
    "redline_noncompensatory": """
; query redline_allows: triggered red line yet ALLOW (expected unsat)
(push)
(assert (not opinion))
(assert triggered)
(assert (= decision 0))
(check-sat)
(pop)
""",
    "opinion_never_blocked": """
; query opinion_blocked: opinion yet BLOCK (expected unsat)
(push)
(assert opinion)
(assert (= decision 1))
(check-sat)
(pop)
""",
    "unknown_never_allow": """
; query missing_evidence_allows: missing evidence yet ALLOW (expected unsat)
(push)
(assert (not opinion))
(assert (not triggered))
(assert (not was_blocked))
(assert missing)
(assert (= decision 0))
(check-sat)
(pop)
""",
    "sticky_block": """
; query sticky_block_released: prior block released by evidence alone
; (expected unsat)
(push)
(assert (not opinion))
(assert was_blocked)
(assert (not triggered))
(assert (= decision 0))
(check-sat)
(pop)
""",
    "dissent_penalty_zero": """
; query dissent_penalised: dissent penalty above zero (expected unsat)
(push)
(assert (> dissent_penalty 0))
(check-sat)
(pop)
""",
    "not_run_never_pass": """
; query not_run_passes: aggregate PASS with NOT_RUN present (expected unsat)
(push)
(assert (> not_run_count 0))
(assert aggregate_pass)
(check-sat)
(pop)
""",
    "bilateral_separate_counting": """
; query bilateral_one_side_passes: bilateral pass with one side failing
; (expected unsat)
(push)
(assert bilateral_pass)
(assert (or (not human_pass) (not ai_pass)))
(check-sat)
(pop)
""",
    "audit_chain_tamper_evident": """
; query audit_tamper_undetected: hashes differ yet verified (expected unsat)
(push)
(assert (not (= stored_hash recomputed_hash)))
(assert audit_verified)
(check-sat)
(pop)
""",
}


def generate_z3_spec(
    invariant_ids: Optional[Sequence[str]] = None,
) -> str:
    """Return Z3 SMT-LIB spec text for the selected invariants.

    Spec generation only: the caller must run Z3 externally; until then
    the evidence grade is ``spec_only`` (or ``NOT_RUN`` when Z3 absent).
    """
    selected = _select(invariant_ids, INVARIANTS)
    parts = [_Z3_HEADER.format(schema=SCHEMA_VERSION)]
    for inv in selected:
        parts.append(_Z3_QUERIES[inv.invariant_id])
    return "".join(parts)


# ---------------------------------------------------------------------------
# Combined report: tools + property checks + spec grades, honestly labelled.
# ---------------------------------------------------------------------------

def verification_report(
    *,
    seed: int = DEFAULT_SEED,
    samples: int = 100,
    tools: Optional[Mapping[str, ToolStatus]] = None,
) -> dict[str, Any]:
    """One honest summary: what ran, what is spec-only, what is NOT_RUN.

    Lean/Z3 specs are generated (lengths reported) but never executed by
    this module, so their grade is ``spec_only`` when the tool exists and
    ``NOT_RUN`` when it does not.  SymPy/NumPy/SciPy/Hypothesis are
    detected and reported; this module does not use them, and their
    presence is not dressed up as verification evidence.
    """
    tool_map = dict(tools) if tools is not None else detect_tools()
    lean_spec = generate_lean_spec()
    z3_spec = generate_z3_spec()

    def spec_grade(tool_name: str) -> str:
        status = tool_map.get(tool_name)
        if status is not None and status.available:
            return EvidenceGrade.SPEC_ONLY.value
        return EvidenceGrade.NOT_RUN.value

    return {
        "schema_version": SCHEMA_VERSION,
        "tools": {name: status.to_dict()
                  for name, status in sorted(tool_map.items())},
        "invariants": invariant_registry(),
        "property_checks": run_property_checks(seed=seed, samples=samples),
        "specs": {
            "lean": {"chars": len(lean_spec),
                     "theorems": [inv.lean_theorem for inv in INVARIANTS],
                     "evidence_grade": spec_grade("lean"),
                     "executed_by_this_module": False},
            "z3": {"chars": len(z3_spec),
                   "queries": [inv.z3_query for inv in INVARIANTS],
                   "evidence_grade": spec_grade("z3"),
                   "executed_by_this_module": False},
        },
        "boundary": BOUNDARY,
    }
