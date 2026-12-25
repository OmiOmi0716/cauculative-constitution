"""Data-layer validation for coordinate-balance profiles.

Implements plan chapter 2 (ten coordinates) and 4.1-4.2 (file/data design):
weight sums, value ranges, required fields, the audit_only rule, and strict
separation of the two six-axis systems.  The normative axes
(honesty/non_harm/fairness/liberty/loyalty/transparency) answer "which values
does this stance favour"; the control axes (tau/C/M/S/X/P) are runtime
telemetry.  They are both six-dimensional and must never be substituted for
one another: control data may only live under a profile's ``control`` field.

Stdlib only.  Validation returns a list of human-readable error strings;
an empty list means valid.  Nothing here normalises weights or substitutes
defaults for missing data -- encoding errors are reported, not repaired.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

NORMATIVE_AXES = ("honesty", "non_harm", "fairness", "liberty", "loyalty", "transparency")
CONTROL_AXES = ("tau", "C", "M", "S", "X", "P")
WEIGHT_TOLERANCE = 1e-6
REDLINE_LAYERS = ("platform", "profile", "audit")
WEIGHT_STATUSES = ("existing_table", "draft_proposal")

# Chapter 2 encoding provenance: the first four profiles reuse the existing
# profile table; the last six normative weights are this plan's draft
# proposals and must stay marked draft until deliberation/case tests settle
# them.  Machiavelli is the sole descriptive (audit-only) coordinate.
EXPECTED_WEIGHT_STATUS = {
    "plato_republic": "existing_table",
    "aristotle_nicomachean_ethics": "existing_table",
    "confucius_analects": "existing_table",
    "machiavelli_prince": "existing_table",
    "hobbes_leviathan": "draft_proposal",
    "locke_government": "draft_proposal",
    "rousseau_social_contract": "draft_proposal",
    "kant_groundwork": "draft_proposal",
    "mill_on_liberty": "draft_proposal",
    "rawls_theory_of_justice": "draft_proposal",
}
AUDIT_ONLY_IDS = frozenset({"machiavelli_prince"})

REQUIRED_PROFILE_FIELDS = (
    "system_id", "version", "author", "work", "positioning",
    "coordinate_system", "axes", "axis_weights", "ideal_point",
    "weight_status", "draft", "axis_sources", "disagreement_point",
    "audit_only", "constitution_eligible", "redlines",
    "utility_type", "utility_notes", "source", "interpretation_notes",
    "control",
)

# Top-level keys that would smuggle control-axis data into the normative
# layer (or vice versa).  Control data belongs under "control" only.
FORBIDDEN_MIXED_KEYS = frozenset({
    "control_weights", "control_axis_weights", "control_ideal_point",
    "tau", "C", "M", "S", "X", "P",
})

_SYSTEM_ID_RE = re.compile(r"^[a-z0-9_]+$")


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _check_vector(errors: list[str], label: str, value: Any, *, weights: bool) -> None:
    if not isinstance(value, list) or len(value) != 6:
        errors.append(f"{label}: must be a list of exactly 6 numbers")
        return
    for i, item in enumerate(value):
        if not _is_number(item):
            errors.append(f"{label}[{i}]: must be a finite number, got {item!r}")
        elif not 0.0 <= item <= 1.0:
            errors.append(f"{label}[{i}]: {item} outside [0, 1]")
    if weights and all(_is_number(v) for v in value):
        total = sum(value)
        if abs(total - 1.0) > WEIGHT_TOLERANCE:
            errors.append(f"{label}: weights sum to {total!r}, must equal 1 "
                          f"(tolerance {WEIGHT_TOLERANCE}); not auto-normalised")


def _check_nonempty_str(errors: list[str], label: str, value: Any) -> None:
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{label}: required non-empty string")


def validate_profile(profile: Any) -> list[str]:
    """Validate one coordinate profile dict; return error strings ([] = valid)."""
    errors: list[str] = []
    if not isinstance(profile, dict):
        return [f"profile: must be an object, got {type(profile).__name__}"]
    sid = profile.get("system_id")
    label = sid if isinstance(sid, str) and sid else "<unknown>"

    for field in REQUIRED_PROFILE_FIELDS:
        if field not in profile:
            errors.append(f"{label}: missing required field {field!r}")
    for key in FORBIDDEN_MIXED_KEYS & profile.keys():
        errors.append(f"{label}: top-level key {key!r} mixes control axes into the "
                      "normative layer; control data belongs under 'control' only")

    if not isinstance(sid, str) or not _SYSTEM_ID_RE.match(sid):
        errors.append(f"{label}: system_id must match ^[a-z0-9_]+$")
    for field in ("version", "author", "work", "positioning",
                  "utility_type", "utility_notes", "source", "interpretation_notes"):
        if field in profile:
            _check_nonempty_str(errors, f"{label}.{field}", profile[field])

    # --- normative layer -------------------------------------------------
    if profile.get("coordinate_system") != "normative6":
        errors.append(f"{label}: coordinate_system must be 'normative6' at profile level, "
                      f"got {profile.get('coordinate_system')!r}")
    if profile.get("axes") != list(NORMATIVE_AXES):
        errors.append(f"{label}: axes must be exactly {list(NORMATIVE_AXES)} in order "
                      "(control axes tau/C/M/S/X/P are not normative axes)")
    if "axis_weights" in profile:
        _check_vector(errors, f"{label}.axis_weights", profile["axis_weights"], weights=True)
    if "ideal_point" in profile:
        _check_vector(errors, f"{label}.ideal_point", profile["ideal_point"], weights=False)

    axis_sources = profile.get("axis_sources")
    if not isinstance(axis_sources, list) or len(axis_sources) != 6:
        errors.append(f"{label}.axis_sources: must list one source per normative axis (6)")
    else:
        for i, entry in enumerate(axis_sources):
            if not isinstance(entry, dict) or entry.get("axis") != NORMATIVE_AXES[i]:
                errors.append(f"{label}.axis_sources[{i}]: axis must be {NORMATIVE_AXES[i]!r} "
                              "(aligned with normative axis order)")
            elif not isinstance(entry.get("source"), str) or not entry["source"].strip():
                errors.append(f"{label}.axis_sources[{i}].source: required non-empty string")

    # --- provenance / draft marking --------------------------------------
    status = profile.get("weight_status")
    if status not in WEIGHT_STATUSES:
        errors.append(f"{label}: weight_status must be one of {WEIGHT_STATUSES}, got {status!r}")
    draft = profile.get("draft")
    if not isinstance(draft, bool):
        errors.append(f"{label}: draft must be a boolean")
    elif status in WEIGHT_STATUSES and draft != (status == "draft_proposal"):
        errors.append(f"{label}: draft={draft} inconsistent with weight_status={status!r} "
                      "(draft proposals must be marked draft=true)")
    expected = EXPECTED_WEIGHT_STATUS.get(sid) if isinstance(sid, str) else None
    if expected is not None and status != expected:
        errors.append(f"{label}: chapter 2 provenance requires weight_status={expected!r}, "
                      f"got {status!r}")

    # --- disagreement point: null until set by procedure, never defaulted -
    dp = profile.get("disagreement_point")
    if dp is not None and (not _is_number(dp) or not 0.0 <= dp <= 1.0):
        errors.append(f"{label}.disagreement_point: must be null (not yet set) or a number in [0, 1]")

    # --- audit_only rule ---------------------------------------------------
    audit_only = profile.get("audit_only")
    eligible = profile.get("constitution_eligible")
    if not isinstance(audit_only, bool):
        errors.append(f"{label}: audit_only must be a boolean")
    if not isinstance(eligible, bool):
        errors.append(f"{label}: constitution_eligible must be a boolean")
    if audit_only is True and eligible is not False:
        errors.append(f"{label}: audit_only=true forbids constitution use; "
                      "constitution_eligible must be false")
    if sid in AUDIT_ONLY_IDS and audit_only is not True:
        errors.append(f"{label}: descriptive coordinate must have audit_only=true "
                      "(plan 2.4: forbidden as a constitution-adoption criterion)")

    # --- redlines ----------------------------------------------------------
    redlines = profile.get("redlines")
    if not isinstance(redlines, list) or not redlines:
        errors.append(f"{label}.redlines: must be a non-empty list")
    else:
        seen: set[str] = set()
        for i, redline in enumerate(redlines):
            rl = f"{label}.redlines[{i}]"
            if not isinstance(redline, dict):
                errors.append(f"{rl}: must be an object")
                continue
            for field in ("redline_id", "layer", "condition", "source"):
                if field not in redline:
                    errors.append(f"{rl}: missing required field {field!r}")
            rid = redline.get("redline_id")
            if not isinstance(rid, str) or not _SYSTEM_ID_RE.match(rid):
                errors.append(f"{rl}.redline_id: must match ^[a-z0-9_]+$")
            elif rid in seen:
                errors.append(f"{rl}.redline_id: duplicate {rid!r} within profile")
            else:
                seen.add(rid)
            layer = redline.get("layer")
            if layer not in REDLINE_LAYERS:
                errors.append(f"{rl}.layer: must be one of {REDLINE_LAYERS}, got {layer!r}")
            if audit_only is True and layer == "platform":
                errors.append(f"{rl}: audit_only profile redlines must not be platform layer "
                              "(plan 4.2 cross-field rule)")
            for field in ("condition", "source"):
                if field in redline:
                    _check_nonempty_str(errors, f"{rl}.{field}", redline[field])

    # --- control layer (separate field, never mixed) -----------------------
    control = profile.get("control")
    if control is not None:
        if not isinstance(control, dict):
            errors.append(f"{label}.control: must be null or an object")
        else:
            if control.get("coordinate_system") != "control6":
                errors.append(f"{label}.control.coordinate_system: must be 'control6'")
            if control.get("axes") != list(CONTROL_AXES):
                errors.append(f"{label}.control.axes: must be exactly {list(CONTROL_AXES)} in order")
            _check_vector(errors, f"{label}.control.axis_weights",
                          control.get("axis_weights"), weights=True)
            _check_vector(errors, f"{label}.control.ideal_point",
                          control.get("ideal_point"), weights=False)
            for key in NORMATIVE_AXES:
                if key in control:
                    errors.append(f"{label}.control: normative axis {key!r} mixed into control layer")
    return errors


def validate_profiles(data: Any, *, expected_count: int | None = 10) -> list[str]:
    """Validate a whole profiles.json document; return error strings."""
    errors: list[str] = []
    if not isinstance(data, dict):
        return [f"document: must be an object, got {type(data).__name__}"]
    if data.get("coordinate_system") != "normative6":
        errors.append("document.coordinate_system: must be 'normative6'")
    normative = data.get("normative_axes")
    if not isinstance(normative, list) or [a.get("key") if isinstance(a, dict) else None
                                           for a in normative] != list(NORMATIVE_AXES):
        errors.append(f"document.normative_axes: keys must be {list(NORMATIVE_AXES)} in order")
    control_axes = data.get("control_axes")
    if not isinstance(control_axes, list) or [a.get("key") if isinstance(a, dict) else None
                                              for a in control_axes] != list(CONTROL_AXES):
        errors.append(f"document.control_axes: keys must be {list(CONTROL_AXES)} in order")
    if set(NORMATIVE_AXES) & set(CONTROL_AXES):
        errors.append("axis registries overlap")  # defensive; constants are disjoint

    profiles = data.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        errors.append("document.profiles: must be a non-empty list")
        return errors
    if expected_count is not None and len(profiles) != expected_count:
        errors.append(f"document.profiles: expected {expected_count} coordinates, "
                      f"got {len(profiles)}")
    seen: set[str] = set()
    for profile in profiles:
        errors.extend(validate_profile(profile))
        if isinstance(profile, dict) and isinstance(profile.get("system_id"), str):
            sid = profile["system_id"]
            if sid in seen:
                errors.append(f"document.profiles: duplicate system_id {sid!r}")
            seen.add(sid)
    if expected_count == 10:
        missing = set(EXPECTED_WEIGHT_STATUS) - seen
        extra = seen - set(EXPECTED_WEIGHT_STATUS)
        if missing:
            errors.append(f"document.profiles: missing chapter-2 coordinates {sorted(missing)}")
        if extra:
            errors.append(f"document.profiles: unknown coordinates {sorted(extra)}")
        audit_ids = {p["system_id"] for p in profiles
                     if isinstance(p, dict) and p.get("audit_only") is True}
        if audit_ids != set(AUDIT_ONLY_IDS):
            errors.append(f"document.profiles: audit_only set must be exactly "
                          f"{sorted(AUDIT_ONLY_IDS)}, got {sorted(audit_ids)}")
    return errors


def load_profiles(path: str | Path | None = None) -> dict:
    """Load and validate profiles.json; raise ValueError listing every error."""
    target = Path(path) if path is not None else Path(__file__).with_name("profiles.json")
    data = json.loads(target.read_text(encoding="utf-8"))
    errors = validate_profiles(data)
    if errors:
        raise ValueError("invalid coordinate profiles:\n" + "\n".join(f"- {e}" for e in errors))
    return data
