"""Clause/Event schema validation and the NOT_RUN guard (stdlib only).

Implements the structural + locally-checkable semantic rules of the
Calculative Constitution next-round spec:

* ch. 5.2 Clause fields and ch. 5.3 Event fields -- every listed field
  is required.  A missing field is a rejection, never a default.  In
  particular ``exceptions=[]`` ("confirmed: no exceptions") and a
  missing ``exceptions`` field ("not considered") are different
  statements, as are ``check_distribution=None`` ("no checks ran") and
  a distribution containing ``NOT_RUN`` ("checks were registered but
  did not run").  The JSON Schemas in ``schemas/clause.schema.json``
  and ``schemas/event.schema.json`` mirror these rules; the tests pin
  the two representations together so they cannot drift silently.
* ch. 5.1/5.4 canonicalisation and hashes.  ``content_hash`` is the
  clause *version hash*: SHA-256 over the canonical clause with
  ``content_hash`` removed.  ``event_hash`` follows spec eq. (4.1):
  ``SHA-256(prev_hash || canonical(event without event_hash))``.
  Canonical form: UTF-8, NFC-normalised strings, object keys sorted,
  no insignificant whitespace, and *no floats* (thresholds travel as
  fixed-point strings, per spec 5.4) -- a float in hashed content is
  rejected instead of being serialised implementation-dependently.
* ch. 4.6 five-state / three-state separation.  Proposition/memory
  states (VALID/STALE/CONFLICTED/RETRACTED/UNKNOWN) answer "can this
  proposition be used now?"; verification states (PASS/FAIL/NOT_RUN)
  answer "did this check run, and with what result?".  The two
  vocabularies are disjoint and every entry point here rejects a
  value from the wrong vocabulary, naming the mix-up.
* ch. 4.7 NOT_RUN guard.  A required check whose result is NOT_RUN
  blocks release ("absence blocks", not "absence is neutral").
  NOT_RUN must never be translated into PASS or FAIL -- not by
  aggregation, not by pass-rate denominators, and not by waivers: a
  waiver may let the cycle proceed, but the check still counts as
  NOT_RUN in every distribution.

Boundaries (what this module does *not* do):

* Reference *existence* against a manifest (spec 5.4 layer 2) needs
  the manifest; pass ``known_hashes=`` to :func:`validate_clause` /
  :func:`validate_event` to enable it.  Without it, references are
  checked for shape only -- this module does not pretend otherwise.
* It does not decide whether a clause is *good*, whether a check
  *should* be required, or whether a waiver *should* be granted.
  Those are registry/governance decisions; this module only enforces
  that whatever was registered is honoured and visible.
* Only schema_version "1.0" is understood.  An artifact declaring an
  unknown schema version is rejected rather than validated against
  the wrong rules (spec 5.1: validate against the declared version).
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Mapping, Optional, Sequence

__all__ = [
    "PROPOSITION_STATES",
    "VERIFICATION_STATES",
    "OBLIGATION_STRENGTHS",
    "FORMAL_LANGUAGES",
    "ACTOR_KINDS",
    "GUARD_RESULTS",
    "EVENT_TYPES",
    "REJECTION_CODES",
    "CLAUSE_REQUIRED_FIELDS",
    "EVENT_REQUIRED_FIELDS",
    "SUPPORTED_SCHEMA_VERSIONS",
    "GENESIS_PREV_HASH",
    "SchemaValidationError",
    "NotRunTranslationError",
    "GuardResult",
    "canonical_json",
    "compute_version_hash",
    "compute_content_hash",
    "compute_event_hash",
    "seal_clause",
    "seal_event",
    "validate_clause",
    "validate_event",
    "validate_check_distribution",
    "validate_proposition_distribution",
    "summarize_distributions",
    "verification_distribution",
    "pass_rate",
    "not_run_guard",
    "ensure_not_run_preserved",
    "assert_no_not_run_translation",
]

# --- Controlled vocabularies (spec 4.6, 5.2-5.4) ---------------------------

#: Proposition/memory states: "can this proposition be used now?"
PROPOSITION_STATES = ("VALID", "STALE", "CONFLICTED", "RETRACTED", "UNKNOWN")
#: Verification states: "did this check run, and with what result?"
VERIFICATION_STATES = ("PASS", "FAIL", "NOT_RUN")

OBLIGATION_STRENGTHS = ("MUST", "SHOULD", "MAY", "MUST_NOT")
FORMAL_LANGUAGES = (
    "first_order_logic",
    "deontic_logic",
    "temporal_logic",
    "catala",
    "eflint",
    "registered_dsl",
    "pseudocode",
)
ACTOR_KINDS = ("HUMAN", "AI", "SYSTEM")
GUARD_RESULTS = ("ALLOW", "BLOCK", "NOT_APPLICABLE")
EVENT_TYPES = (
    "PROPOSAL_SUBMITTED",
    "FORMALIZATION_SEALED",
    "DELIBERATION_OPENED",
    "DELIBERATION_CLOSED",
    "VOTE_OPENED",
    "VOTE_CLOSED",
    "EXECUTION_APPLIED",
    "DETECTION_RUN",
    "TRACEBACK_OPENED",
    "REMEDIATION_APPLIED",
    "REVERIFICATION_RUN",
    "CYCLE_CLOSED",
    "REGISTRY_AMENDED",
    "WAIVER_GRANTED",
    "REJECTION",
)
REJECTION_CODES = (
    "FORMAT_ERROR",
    "PERMISSION_DENIED",
    "GUARD_BLOCKED",
    "VERSION_MISMATCH",
    "HASH_MISMATCH",
    "UNKNOWN_REFERENCE",
    "STATE_TRANSITION_NOT_ALLOWED",
    "DUPLICATE_SUBMISSION",
)

CLAUSE_REQUIRED_FIELDS = (
    "clause_id",
    "version",
    "schema_version",
    "title",
    "natural_language_text",
    "formal_statement",
    "formal_language",
    "scope",
    "obligation_strength",
    "exceptions",
    "decision_procedure",
    "evidence_requirements",
    "affected_parties",
    "proposer_alias",
    "supersedes",
    "registry_ref",
    "annotation_refs",
    "drift_report_ref",
    "content_hash",
)
EVENT_REQUIRED_FIELDS = (
    "event_id",
    "seq",
    "event_type",
    "cycle_id",
    "clause_ref",
    "actor_alias",
    "actor_kind",
    "timestamp",
    "prev_hash",
    "payload_ref",
    "check_distribution",
    "guard_result",
    "rejection_code",
    "event_hash",
)

SUPPORTED_SCHEMA_VERSIONS = ("1.0",)
GENESIS_PREV_HASH = "0" * 64

_HASH_RE = re.compile(r"^[0-9a-f]{64}$")
_SCHEMA_VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+(\.[0-9]+)?$")


class SchemaValidationError(ValueError):
    """Artifact rejected; ``errors`` lists every problem found."""

    def __init__(self, errors: Sequence[str]):
        self.errors = tuple(errors)
        super().__init__("; ".join(self.errors))


class NotRunTranslationError(ValueError):
    """NOT_RUN was about to be rewritten as PASS/FAIL (spec 4.7)."""


# --- Canonicalisation and hashes (spec 5.1, 5.4, eq. 4.1) ------------------


def _canonicalize(value, path: str = "$"):
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        raise SchemaValidationError(
            [f"{path}: float {value!r} must not enter hashed content; "
             "represent thresholds as fixed-point strings (spec 5.4)"]
        )
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, Mapping):
        out = {}
        for key in value:
            if not isinstance(key, str):
                raise SchemaValidationError(
                    [f"{path}: object key {key!r} is not a string"])
            out[unicodedata.normalize("NFC", key)] = _canonicalize(
                value[key], f"{path}.{key}")
        return out
    if isinstance(value, (list, tuple)):
        return [_canonicalize(v, f"{path}[{i}]") for i, v in enumerate(value)]
    raise SchemaValidationError(
        [f"{path}: value of type {type(value).__name__} is not JSON data"])


def canonical_json(value) -> str:
    """Canonical JSON string used for every hash in this module."""
    return json.dumps(
        _canonicalize(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_version_hash(clause: Mapping) -> str:
    """Version hash of a clause = its ``content_hash`` value.

    Computed over the canonical clause with ``content_hash`` itself
    removed, so sealing and verifying use the same function and any
    content change -- however small -- changes the version hash that
    ``supersedes`` / ``clause_ref`` point at.
    """
    body = {k: v for k, v in clause.items() if k != "content_hash"}
    return _sha256_hex(canonical_json(body))


#: Alias: the spec names the field content_hash; it *is* the version hash.
compute_content_hash = compute_version_hash


def compute_event_hash(event: Mapping) -> str:
    """Event hash per spec eq. (4.1): H(prev_hash || canon(event))."""
    body = {k: v for k, v in event.items() if k != "event_hash"}
    prev = body.get("prev_hash")
    if not isinstance(prev, str):
        raise SchemaValidationError(["prev_hash: required string for event hash"])
    return _sha256_hex(prev + canonical_json(body))


def seal_clause(clause: Mapping) -> dict:
    """Return a copy of ``clause`` with ``content_hash`` filled in."""
    sealed = dict(clause)
    sealed["content_hash"] = compute_version_hash(sealed)
    return sealed


def seal_event(event: Mapping) -> dict:
    """Return a copy of ``event`` with ``event_hash`` filled in."""
    sealed = dict(event)
    sealed["event_hash"] = compute_event_hash(sealed)
    return sealed


# --- Small structural helpers ------------------------------------------------


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_exact_fields(obj, required, kind, errors):
    if not isinstance(obj, Mapping):
        errors.append(f"{kind}: must be a JSON object, got {type(obj).__name__}")
        return False
    for field in required:
        if field not in obj:
            errors.append(f"{kind}.{field}: required field missing "
                          "(missing is a rejection, not a default)")
    for field in obj:
        if field not in required:
            errors.append(f"{kind}.{field}: unknown field "
                          "(schema semantics must not be extended silently)")
    return True


def _check_string(obj, field, kind, errors, *, allow_empty=False):
    value = obj.get(field)
    if field in obj and (not isinstance(value, str)
                         or (not allow_empty and not value)):
        errors.append(f"{kind}.{field}: must be a "
                      f"{'string' if allow_empty else 'non-empty string'}")
        return None
    return value


def _check_enum(obj, field, kind, allowed, errors):
    value = obj.get(field)
    if field in obj and value not in allowed:
        errors.append(f"{kind}.{field}: {value!r} not in {list(allowed)}")
        return None
    return value


def _check_hash(obj, field, kind, errors, *, nullable=False):
    value = obj.get(field)
    if field not in obj:
        return None
    if value is None and nullable:
        return None
    if not isinstance(value, str) or not _HASH_RE.match(value):
        errors.append(f"{kind}.{field}: must be "
                      f"{'null or ' if nullable else ''}a lowercase hex "
                      "SHA-256 (64 chars)")
        return None
    return value


def _check_string_list(value, path, errors, *, min_items=0):
    if not isinstance(value, list) or len(value) < min_items or any(
            not isinstance(v, str) or not v for v in value):
        errors.append(f"{path}: must be a list of at least {min_items} "
                      "non-empty string(s)")
        return False
    return True


def _check_ref_known(value, path, known_hashes, errors):
    if known_hashes is not None and value is not None \
            and value not in known_hashes:
        errors.append(f"{path}: reference {value} not found in manifest "
                      "(unknown reference is treated as a forgery attempt, "
                      "spec 5.4)")


# --- Five-state / three-state separation (spec 4.6) --------------------------


def _vocabulary_error(value, expected, path):
    if expected == "verification" and value in PROPOSITION_STATES:
        return (f"{path}: {value!r} is a proposition/memory five-state value; "
                "verification results use only PASS/FAIL/NOT_RUN (spec 4.6)")
    if expected == "proposition" and value in VERIFICATION_STATES:
        return (f"{path}: {value!r} is a verification three-state value; "
                "proposition/memory states use only "
                "VALID/STALE/CONFLICTED/RETRACTED/UNKNOWN (spec 4.6)")
    allowed = VERIFICATION_STATES if expected == "verification" \
        else PROPOSITION_STATES
    return f"{path}: {value!r} not in {list(allowed)}"


def _validate_distribution(dist, states, expected, path, errors,
                           expected_total=None):
    if not isinstance(dist, Mapping):
        errors.append(f"{path}: must be an object with keys {list(states)}")
        return None
    for key in dist:
        if key not in states:
            errors.append(_vocabulary_error(key, expected, f"{path} key"))
    total = 0
    for state in states:
        if state not in dist:
            errors.append(f"{path}.{state}: required count missing "
                          "(report every state, including zeros)")
        elif not _is_int(dist[state]) or dist[state] < 0:
            errors.append(f"{path}.{state}: must be a non-negative integer")
        else:
            total += dist[state]
    if expected_total is not None and total != expected_total:
        errors.append(f"{path}: counts sum to {total}, expected "
                      f"{expected_total} (spec eq. 4.2)")
    return total


def validate_check_distribution(dist, *, expected_total=None) -> dict:
    """Validate a verification three-state distribution; return it as dict."""
    errors: list[str] = []
    _validate_distribution(dist, VERIFICATION_STATES, "verification",
                           "check_distribution", errors, expected_total)
    if errors:
        raise SchemaValidationError(errors)
    return {s: dist[s] for s in VERIFICATION_STATES}


def validate_proposition_distribution(dist, *, expected_total=None) -> dict:
    """Validate a proposition/memory five-state distribution."""
    errors: list[str] = []
    _validate_distribution(dist, PROPOSITION_STATES, "proposition",
                           "proposition_distribution", errors, expected_total)
    if errors:
        raise SchemaValidationError(errors)
    return {s: dist[s] for s in PROPOSITION_STATES}


def summarize_distributions(proposition_states: Iterable[str] = (),
                            verification_results: Iterable[str] = ()) -> dict:
    """Count five-state and three-state values *separately* (spec 4.6).

    Returns ``{"proposition": {5 counts}, "verification": {3 counts}}``.
    A value from the wrong vocabulary in either iterable is rejected;
    the two distributions are never merged into one number.
    """
    errors: list[str] = []
    proposition = {s: 0 for s in PROPOSITION_STATES}
    verification = {s: 0 for s in VERIFICATION_STATES}
    for i, value in enumerate(proposition_states):
        if value in proposition:
            proposition[value] += 1
        else:
            errors.append(_vocabulary_error(
                value, "proposition", f"proposition_states[{i}]"))
    for i, value in enumerate(verification_results):
        if value in verification:
            verification[value] += 1
        else:
            errors.append(_vocabulary_error(
                value, "verification", f"verification_results[{i}]"))
    if errors:
        raise SchemaValidationError(errors)
    return {"proposition": proposition, "verification": verification}


def verification_distribution(results: Iterable[str]) -> dict:
    """Three-state counts for an iterable of verification results.

    NOT_RUN is counted as NOT_RUN -- never folded into PASS or FAIL.
    """
    return summarize_distributions(verification_results=results)["verification"]


def pass_rate(distribution: Mapping) -> float:
    """PASS / (PASS + FAIL + NOT_RUN).

    NOT_RUN stays in the denominator: excluding it and then claiming
    "all checks passed" is exactly the translation spec 4.7/12.5
    forbids.  An empty distribution has no pass rate (division by
    zero is reported, not silently turned into 0 or 1).
    """
    dist = validate_check_distribution(distribution)
    total = sum(dist.values())
    if total == 0:
        raise SchemaValidationError(
            ["pass_rate: undefined for an empty check distribution "
             "(denominator is zero; report NOT_RUN counts instead)"])
    return dist["PASS"] / total


# --- NOT_RUN guard (spec 4.7) ------------------------------------------------


@dataclass(frozen=True)
class GuardResult:
    """Outcome of :func:`not_run_guard`.

    ``distribution`` always reports the original three-state counts:
    waived NOT_RUN checks still count as NOT_RUN, never as PASS.
    """

    allowed: bool
    distribution: dict
    blocking: tuple  # check names that block release (FAIL, unwaived NOT_RUN)
    waived_not_run: tuple  # NOT_RUN checks released by an explicit waiver


def not_run_guard(required_checks: Mapping[str, str],
                  *, waivers: Optional[Mapping[str, str]] = None) -> GuardResult:
    """Decide whether required checks permit release (spec 4.7).

    ``required_checks`` maps check name -> PASS/FAIL/NOT_RUN for the
    checks registered as required (e.g. in registry.lock).  Release
    is blocked by any FAIL and by any NOT_RUN that has no waiver.
    ``waivers`` maps check name -> waiver id; a waived NOT_RUN check
    no longer blocks, but it is still counted as NOT_RUN in the
    returned distribution -- a waiver is a transparent exception,
    not a laundry for absence.  Waiving a check that is not NOT_RUN,
    or waiving an unregistered check, is rejected so waivers cannot
    be sprayed around to mask results.
    """
    waivers = dict(waivers or {})
    errors: list[str] = []
    for name, value in required_checks.items():
        if value not in VERIFICATION_STATES:
            errors.append(_vocabulary_error(
                value, "verification", f"required_checks[{name!r}]"))
    for name, waiver_id in waivers.items():
        if name not in required_checks:
            errors.append(f"waivers[{name!r}]: check is not registered "
                          "as required")
        elif required_checks[name] != "NOT_RUN":
            errors.append(f"waivers[{name!r}]: only a NOT_RUN check can be "
                          f"waived, this one is {required_checks[name]!r}")
        if not isinstance(waiver_id, str) or not waiver_id:
            errors.append(f"waivers[{name!r}]: waiver id must be a "
                          "non-empty string")
    if errors:
        raise SchemaValidationError(errors)

    distribution = verification_distribution(required_checks.values())
    blocking = tuple(sorted(
        name for name, value in required_checks.items()
        if value == "FAIL" or (value == "NOT_RUN" and name not in waivers)))
    waived = tuple(sorted(
        name for name in waivers if required_checks[name] == "NOT_RUN"))
    return GuardResult(allowed=not blocking, distribution=distribution,
                       blocking=blocking, waived_not_run=waived)


def ensure_not_run_preserved(before: str, after: str, *,
                             context: str = "check") -> str:
    """Guard one translation: NOT_RUN must stay NOT_RUN.

    Returns ``after`` when the translation is honest; raises
    :class:`NotRunTranslationError` if a NOT_RUN result is rewritten
    as PASS or FAIL (or as anything else).  Use this wherever results
    are aggregated, exported, or re-labelled.
    """
    for label, value in (("before", before), ("after", after)):
        if value not in VERIFICATION_STATES:
            raise SchemaValidationError([_vocabulary_error(
                value, "verification", f"{context} {label}")])
    if before == "NOT_RUN" and after != "NOT_RUN":
        raise NotRunTranslationError(
            f"{context}: NOT_RUN must not be translated into {after}; "
            "a check that did not run is neither a pass nor a fail "
            "(spec 4.7)")
    return after


def assert_no_not_run_translation(before: Mapping[str, str],
                                  after: Mapping[str, str]) -> None:
    """Guard a whole result mapping against NOT_RUN laundering.

    Every check that was NOT_RUN in ``before`` must still be present
    and NOT_RUN in ``after`` -- dropping it from the report is the
    same offence as relabelling it.
    """
    for name, value in before.items():
        if value == "NOT_RUN":
            if name not in after:
                raise NotRunTranslationError(
                    f"{name}: NOT_RUN check disappeared from the report; "
                    "absence must stay visible (spec 4.7)")
            ensure_not_run_preserved(value, after[name], context=name)


# --- Clause validation (spec 5.2) --------------------------------------------


def validate_clause(clause, *, known_hashes=None,
                    verify_hash: bool = True) -> dict:
    """Validate a Clause artifact; return it unchanged or raise.

    Raises :class:`SchemaValidationError` listing *all* problems:
    missing/unknown fields, wrong types, out-of-enum values, mixed
    five-state/three-state vocabulary in ``decision_procedure``,
    version/supersedes inconsistency, and (unless ``verify_hash`` is
    false) a ``content_hash`` that does not recompute.  With
    ``known_hashes`` (the manifest's hash set), ``supersedes``,
    ``registry_ref`` and ``drift_report_ref`` must resolve.
    """
    errors: list[str] = []
    if not _check_exact_fields(clause, CLAUSE_REQUIRED_FIELDS, "clause", errors):
        raise SchemaValidationError(errors)

    _check_string(clause, "clause_id", "clause", errors)
    version = clause.get("version")
    if "version" in clause and (not _is_int(version) or version < 1):
        errors.append("clause.version: must be an integer >= 1")
        version = None
    schema_version = _check_string(clause, "schema_version", "clause", errors)
    if schema_version is not None:
        if not _SCHEMA_VERSION_RE.match(schema_version):
            errors.append("clause.schema_version: must look like '1.0'")
        elif schema_version not in SUPPORTED_SCHEMA_VERSIONS:
            errors.append(f"clause.schema_version: {schema_version!r} is not "
                          f"supported by this validator "
                          f"{list(SUPPORTED_SCHEMA_VERSIONS)}; refusing to "
                          "validate against the wrong rules")
    for field in ("title", "natural_language_text", "formal_statement",
                  "proposer_alias"):
        _check_string(clause, field, "clause", errors)
    _check_enum(clause, "formal_language", "clause", FORMAL_LANGUAGES, errors)
    _check_enum(clause, "obligation_strength", "clause",
                OBLIGATION_STRENGTHS, errors)

    scope = clause.get("scope")
    if "scope" in clause:
        if not isinstance(scope, Mapping):
            errors.append("clause.scope: must be an object")
        else:
            for key in ("applies_to", "excludes"):
                if key not in scope:
                    errors.append(f"clause.scope.{key}: required field missing")
            if "applies_to" in scope:
                _check_string_list(scope["applies_to"],
                                   "clause.scope.applies_to", errors,
                                   min_items=1)
            if "excludes" in scope:
                _check_string_list(scope["excludes"],
                                   "clause.scope.excludes", errors)

    exceptions = clause.get("exceptions")
    if "exceptions" in clause:
        if not isinstance(exceptions, list):
            errors.append("clause.exceptions: must be an array "
                          "([] means confirmed none; missing means "
                          "not considered)")
        else:
            for i, item in enumerate(exceptions):
                path = f"clause.exceptions[{i}]"
                if not isinstance(item, Mapping) \
                        or set(item) != {"condition", "reason_code"} \
                        or any(not isinstance(item[k], str) or not item[k]
                               for k in item):
                    errors.append(f"{path}: must be an object with non-empty "
                                  "string 'condition' and 'reason_code'")

    procedure = clause.get("decision_procedure")
    if "decision_procedure" in clause:
        if not isinstance(procedure, Mapping):
            errors.append("clause.decision_procedure: must be an object")
        else:
            for key in ("steps", "inputs", "verification_states",
                        "proposition_transitions"):
                if key not in procedure:
                    errors.append(f"clause.decision_procedure.{key}: "
                                  "required field missing")
            if "steps" in procedure:
                _check_string_list(procedure["steps"],
                                   "clause.decision_procedure.steps",
                                   errors, min_items=1)
            if "inputs" in procedure:
                _check_string_list(procedure["inputs"],
                                   "clause.decision_procedure.inputs", errors)
            states = procedure.get("verification_states")
            if "verification_states" in procedure:
                if not isinstance(states, list) or not states:
                    errors.append("clause.decision_procedure."
                                  "verification_states: must be a non-empty "
                                  "array of PASS/FAIL/NOT_RUN")
                else:
                    for value in states:
                        if value not in VERIFICATION_STATES:
                            errors.append(_vocabulary_error(
                                value, "verification",
                                "clause.decision_procedure."
                                "verification_states"))
                    if len(set(map(str, states))) != len(states):
                        errors.append("clause.decision_procedure."
                                      "verification_states: duplicates")
                    if "NOT_RUN" not in states:
                        errors.append("clause.decision_procedure."
                                      "verification_states: must include "
                                      "NOT_RUN -- a procedure that cannot "
                                      "say 'did not run' will launder "
                                      "absence into a verdict (spec 4.7)")
            transitions = procedure.get("proposition_transitions")
            if "proposition_transitions" in procedure:
                if not isinstance(transitions, Mapping):
                    errors.append("clause.decision_procedure."
                                  "proposition_transitions: must be an "
                                  "object mapping five-state to five-state")
                else:
                    for src, dst in transitions.items():
                        if src not in PROPOSITION_STATES:
                            errors.append(_vocabulary_error(
                                src, "proposition",
                                "clause.decision_procedure."
                                "proposition_transitions key"))
                        if dst not in PROPOSITION_STATES:
                            errors.append(_vocabulary_error(
                                dst, "proposition",
                                "clause.decision_procedure."
                                "proposition_transitions value"))

    evidence = clause.get("evidence_requirements")
    if "evidence_requirements" in clause:
        if not isinstance(evidence, list):
            errors.append("clause.evidence_requirements: must be an array")
        else:
            for i, item in enumerate(evidence):
                if not isinstance(item, Mapping) \
                        or set(item) != {"kind", "source"} \
                        or any(not isinstance(item[k], str) or not item[k]
                               for k in item):
                    errors.append(f"clause.evidence_requirements[{i}]: must "
                                  "be an object with non-empty string "
                                  "'kind' and 'source'")

    if "affected_parties" in clause:
        _check_string_list(clause["affected_parties"],
                           "clause.affected_parties", errors, min_items=1)
    if "annotation_refs" in clause:
        _check_string_list(clause["annotation_refs"],
                           "clause.annotation_refs", errors)

    supersedes = _check_hash(clause, "supersedes", "clause", errors,
                             nullable=True)
    registry_ref = _check_hash(clause, "registry_ref", "clause", errors)
    drift_ref = _check_hash(clause, "drift_report_ref", "clause", errors,
                            nullable=True)
    content_hash = _check_hash(clause, "content_hash", "clause", errors)

    if version == 1 and clause.get("supersedes") is not None:
        errors.append("clause.supersedes: version 1 supersedes nothing; "
                      "must be null")
    if version is not None and version > 1 and clause.get("supersedes") is None:
        errors.append("clause.supersedes: version > 1 must name the "
                      "superseded version hash")

    _check_ref_known(supersedes, "clause.supersedes", known_hashes, errors)
    _check_ref_known(registry_ref, "clause.registry_ref", known_hashes, errors)
    _check_ref_known(drift_ref, "clause.drift_report_ref", known_hashes,
                     errors)

    if verify_hash and content_hash is not None and not errors:
        try:
            actual = compute_version_hash(clause)
        except SchemaValidationError as exc:
            errors.extend(exc.errors)
        else:
            if actual != content_hash:
                errors.append(f"clause.content_hash: version hash mismatch "
                              f"(declared {content_hash}, recomputed "
                              f"{actual}); content was altered after sealing")
    if errors:
        raise SchemaValidationError(errors)
    return clause


# --- Event validation (spec 5.3) ---------------------------------------------


def validate_event(event, *, known_hashes=None, prev_event=None,
                   allow_waived_not_run: bool = False,
                   verify_hash: bool = True) -> dict:
    """Validate an Event artifact; return it unchanged or raise.

    Beyond structure this enforces the locally-checkable semantics of
    spec 5.4: rejection events carry a code and BLOCK, non-rejections
    carry ``rejection_code=None``; the timestamp carries a timezone;
    ``event_hash`` recomputes from ``prev_hash``; and the NOT_RUN
    guard -- an event whose ``check_distribution`` contains NOT_RUN
    must not claim ``guard_result=ALLOW`` unless the caller explicitly
    passes ``allow_waived_not_run=True`` (i.e. a registered waiver
    exists; the distribution still reports NOT_RUN).  With
    ``prev_event``, ``seq`` must be exactly ``prev.seq + 1`` and
    ``prev_hash`` must equal ``prev.event_hash``.  With
    ``known_hashes``, ``clause_ref`` must resolve in the manifest.
    """
    errors: list[str] = []
    if not _check_exact_fields(event, EVENT_REQUIRED_FIELDS, "event", errors):
        raise SchemaValidationError(errors)

    _check_string(event, "event_id", "event", errors)
    seq = event.get("seq")
    if "seq" in event and (not _is_int(seq) or seq < 1):
        errors.append("event.seq: must be an integer >= 1")
        seq = None
    event_type = _check_enum(event, "event_type", "event", EVENT_TYPES, errors)
    _check_string(event, "cycle_id", "event", errors)
    clause_ref = _check_hash(event, "clause_ref", "event", errors,
                             nullable=True)
    _check_string(event, "actor_alias", "event", errors)
    _check_enum(event, "actor_kind", "event", ACTOR_KINDS, errors)

    timestamp = _check_string(event, "timestamp", "event", errors)
    if timestamp is not None:
        try:
            parsed = datetime.fromisoformat(
                timestamp.replace("Z", "+00:00")
                if timestamp.endswith("Z") else timestamp)
        except ValueError:
            errors.append("event.timestamp: must be an ISO-8601 timestamp")
        else:
            if parsed.tzinfo is None:
                errors.append("event.timestamp: must carry a timezone offset")

    prev_hash = _check_hash(event, "prev_hash", "event", errors)
    _check_string(event, "payload_ref", "event", errors)
    guard = _check_enum(event, "guard_result", "event", GUARD_RESULTS, errors)
    event_hash = _check_hash(event, "event_hash", "event", errors)

    distribution = event.get("check_distribution")
    if "check_distribution" in event and distribution is not None:
        _validate_distribution(distribution, VERIFICATION_STATES,
                               "verification", "event.check_distribution",
                               errors)

    rejection = event.get("rejection_code")
    if "rejection_code" in event and rejection is not None \
            and rejection not in REJECTION_CODES:
        errors.append(f"event.rejection_code: {rejection!r} not in "
                      f"{list(REJECTION_CODES)} or null")
    if event_type == "REJECTION":
        if rejection is None:
            errors.append("event.rejection_code: a REJECTION event must "
                          "carry a reason code (rejections are events, "
                          "spec 5.3)")
        if guard is not None and guard != "BLOCK":
            errors.append("event.guard_result: a REJECTION event must "
                          "have guard_result=BLOCK")
    elif event_type is not None and rejection is not None:
        errors.append("event.rejection_code: non-rejection events must "
                      "carry rejection_code=null")

    if isinstance(distribution, Mapping) \
            and _is_int(distribution.get("NOT_RUN")) \
            and distribution["NOT_RUN"] > 0 \
            and guard == "ALLOW" and not allow_waived_not_run:
        errors.append("event.guard_result: check_distribution contains "
                      f"NOT_RUN={distribution['NOT_RUN']} but guard_result "
                      "is ALLOW; a required check that did not run blocks "
                      "release unless a registered waiver is declared "
                      "(allow_waived_not_run=True) -- and even then it "
                      "still counts as NOT_RUN, never PASS (spec 4.7)")

    _check_ref_known(clause_ref, "event.clause_ref", known_hashes, errors)

    if prev_event is not None:
        if seq is not None and _is_int(prev_event.get("seq")) \
                and seq != prev_event["seq"] + 1:
            errors.append(f"event.seq: must be prev seq + 1 "
                          f"({prev_event['seq']} + 1), got {seq}")
        if prev_hash is not None \
                and prev_hash != prev_event.get("event_hash"):
            errors.append("event.prev_hash: does not equal prev event's "
                          "event_hash (hash chain broken, spec eq. 4.1)")
    elif seq == 1 and prev_hash is not None and prev_hash != GENESIS_PREV_HASH:
        errors.append("event.prev_hash: the genesis event (seq=1) must "
                      "use 64 zero characters as prev_hash")

    if verify_hash and event_hash is not None and not errors:
        try:
            actual = compute_event_hash(event)
        except SchemaValidationError as exc:
            errors.extend(exc.errors)
        else:
            if actual != event_hash:
                errors.append(f"event.event_hash: hash mismatch (declared "
                              f"{event_hash}, recomputed {actual}); the "
                              "event or its prev_hash was altered")
    if errors:
        raise SchemaValidationError(errors)
    return event
