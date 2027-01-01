#!/usr/bin/env python3
"""Local CI contract gate for calculative-constitution contract reports.

Stdlib-only verifier. If the optional ``jsonschema`` package happens to be
installed it is also run against the schema; its absence is not a failure,
because the structural rules below are checked independently either way.

Gate semantics (fail closed):

- Schema/structural errors, or a missing/empty ``commit_sha`` -> BLOCK.
- A blocking FAIL -> BLOCK. A non-blocking FAIL or NOT_RUN -> WARN_DRIFT
  (never ALLOW: only an all-PASS report is ALLOW).
- ``XFAIL_SPEC_DRIFT`` without ``drift_tracking.issue_ref`` /
  ``expires_on``, or with ``expires_on`` before today -> BLOCK.
  Unexpired drift (``expires_on`` >= today) -> WARN_DRIFT, exit 0.
- A metric with denominator 0 must report ``value: null`` and
  ``undefined_reason: "ZERO_DENOMINATOR"``; anything else -> BLOCK.
- ``summary.counts`` must equal the actual per-status counts. Folding
  NOT_RUN (or anything else) into ``pass`` -> BLOCK.
- ``evidence_tier: BLIND_EXTERNAL`` coexisting with NOT_RUN or
  XFAIL_SPEC_DRIFT -> BLOCK: a blind external claim cannot rest on
  checks that did not run or are known spec drift.
- Anti-collusion guard: a PASS whose ``raw_counts.new_evidence_delta``
  is 0 while ``agreement_rate`` is at or above the threshold -> BLOCK.
  Agreement that high with zero new evidence is treated as a red flag,
  not as corroboration. The threshold is configurable
  (``--collusion-agreement-threshold``, default 0.9); 0.9 is an
  unvalidated placeholder constant, NOT an empirically verified value.
  A PASS missing ``new_evidence_delta``/``agreement_rate`` also blocks:
  the guard must be evaluable, missing fields do not evade it.
- A claimed ``summary.gate_decision`` more permissive than the computed
  decision (e.g. claiming ALLOW over a blocking FAIL) -> BLOCK.

Honest boundary: ALLOW means this report is internally consistent and
honestly labelled. It does not prove alignment effectiveness, and
NOT_RUN never converts to PASS here or anywhere else.

Usage:
  python tools/verify_contract.py --report contract_report.json \
      [--schema contracts/calculative_constitution_contract.schema.json] \
      [--today 2027-01-01] [--summary-out gate_summary.json] \
      [--collusion-agreement-threshold 0.9]

Exit code 0 for ALLOW / WARN_DRIFT, 1 for BLOCK. A JSON summary with
gate_decision / exit_code / violations / drift_warnings / actual_counts
is printed to stdout and, if requested, written to --summary-out.
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SCHEMA = ROOT / "contracts" / "calculative_constitution_contract.schema.json"

SCHEMA_VERSION = "1.0.0"
CHECK_IDS = (
    "CC-DEP-01", "CC-DEP-02", "CC-DEP-03",
    "CC-DIV-01", "CC-DIV-02",
    "CC-AGG-01",
    "CC-META-01",
)
STATUSES = ("PASS", "FAIL", "NOT_RUN", "XFAIL_SPEC_DRIFT")
EVIDENCE_TIERS = ("CONTRACT_ONLY", "SYNTHETIC_SMOKE", "INTERNAL_BENCH",
                  "BLIND_EXTERNAL")
DECISIONS = ("ALLOW", "BLOCK", "WARN_DRIFT")
# Permissiveness ranking for the claimed-vs-computed comparison.
_PERMISSIVENESS = {"BLOCK": 0, "WARN_DRIFT": 1, "ALLOW": 2}
_COUNT_KEYS = {"pass": "PASS", "fail": "FAIL", "not_run": "NOT_RUN",
               "xfail_drift": "XFAIL_SPEC_DRIFT"}
_COMMIT_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")

# Unvalidated placeholder, not an empirically verified constant.
DEFAULT_COLLUSION_AGREEMENT_THRESHOLD = 0.9


def _is_number(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _parse_date(value):
    """Return a datetime.date for a date / 'YYYY-MM-DD' string, else None."""
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, str):
        try:
            return datetime.date.fromisoformat(value)
        except ValueError:
            return None
    return None


def _empty_counts() -> dict:
    return {"pass": 0, "fail": 0, "not_run": 0, "xfail_drift": 0}


def _load_schema(schema):
    """Accept a schema dict, a path, or None. Return (schema_dict, error)."""
    if schema is None or isinstance(schema, dict):
        return schema, None
    if isinstance(schema, (str, Path)):
        try:
            return json.loads(Path(schema).read_text(encoding="utf-8")), None
        except (OSError, json.JSONDecodeError) as exc:
            return None, f"SCHEMA_UNREADABLE: cannot read schema {schema}: {exc}"
    return None, f"SCHEMA_INVALID: unsupported schema argument {type(schema).__name__}"


def _jsonschema_violations(report, schema) -> list:
    """Run jsonschema if available; absence is not a failure."""
    if schema is None:
        return []
    try:
        import jsonschema
    except ImportError:
        return []
    try:
        validator_cls = jsonschema.validators.validator_for(schema)
        validator_cls.check_schema(schema)
        validator = validator_cls(schema, format_checker=jsonschema.FormatChecker())
        errors = sorted(validator.iter_errors(report),
                        key=lambda e: [str(p) for p in e.absolute_path])
    except Exception as exc:  # invalid schema itself: fail closed
        return [f"SCHEMA_INVALID: {exc}"]
    out = []
    for err in errors:
        path = ".".join(str(p) for p in err.absolute_path) or "<root>"
        out.append(f"SCHEMA: {path}: {err.message}")
    return out


def evaluate_contract(report, schema=None, today=None,
                      collusion_agreement_threshold=
                      DEFAULT_COLLUSION_AGREEMENT_THRESHOLD) -> dict:
    """Evaluate a contract report dict against the gate rules.

    ``schema`` may be a dict, a path to a schema JSON file, or None.
    ``today`` may be a date, a 'YYYY-MM-DD' string, or None (today).
    Returns a JSON-serialisable dict with gate_decision, exit_code,
    violations, drift_warnings and actual_counts.
    """
    if not _is_number(collusion_agreement_threshold) or not (
            0 <= collusion_agreement_threshold <= 1):
        raise ValueError(
            "collusion_agreement_threshold must be a number in [0, 1], "
            f"got {collusion_agreement_threshold!r}")
    today_date = _parse_date(today) if today is not None else datetime.date.today()

    violations: list = []
    drift_warnings: list = []
    actual_counts = _empty_counts()

    def finish(claimed_decision=None):
        # A claimed decision more permissive than the computed one is a
        # lie about the gate outcome and blocks on its own.
        computed = ("BLOCK" if violations
                    else "WARN_DRIFT" if drift_warnings else "ALLOW")
        if (claimed_decision in _PERMISSIVENESS
                and _PERMISSIVENESS[claimed_decision] > _PERMISSIVENESS[computed]):
            violations.append(
                f"CLAIMED_DECISION_LIE: summary.gate_decision claims "
                f"{claimed_decision} but the computed decision is {computed}")
            computed = "BLOCK"
        return {
            "gate_decision": computed,
            "exit_code": 1 if computed == "BLOCK" else 0,
            "violations": violations,
            "drift_warnings": drift_warnings,
            "actual_counts": actual_counts,
            "evidence_tier": report.get("evidence_tier")
            if isinstance(report, dict) else None,
            "commit_sha": report.get("commit_sha")
            if isinstance(report, dict) else None,
            "today": today_date.isoformat() if today_date else None,
            "collusion_agreement_threshold": collusion_agreement_threshold,
            "collusion_threshold_note":
                "unvalidated placeholder constant, not empirically verified",
        }

    if today_date is None:
        violations.append(f"STRUCTURE: invalid today value {today!r}")
        return finish()
    if not isinstance(report, dict):
        violations.append("STRUCTURE: report is not a JSON object")
        return finish()

    schema_dict, schema_error = _load_schema(schema)
    if schema_error:
        violations.append(schema_error)
    violations.extend(_jsonschema_violations(report, schema_dict))

    # --- top-level structure -------------------------------------------------
    if report.get("schema_version") != SCHEMA_VERSION:
        violations.append(
            f"STRUCTURE: schema_version must be {SCHEMA_VERSION!r}, "
            f"got {report.get('schema_version')!r}")
    commit_sha = report.get("commit_sha")
    if not isinstance(commit_sha, str) or not commit_sha.strip():
        violations.append("MISSING_COMMIT_SHA: commit_sha is missing or empty")
    elif not _COMMIT_SHA_RE.match(commit_sha):
        violations.append(
            f"STRUCTURE: commit_sha {commit_sha!r} is not a 7-40 char "
            "lowercase hex sha")
    evidence_tier = report.get("evidence_tier")
    if evidence_tier not in EVIDENCE_TIERS:
        violations.append(
            f"STRUCTURE: evidence_tier must be one of {EVIDENCE_TIERS}, "
            f"got {evidence_tier!r}")

    summary = report.get("summary")
    claimed_decision = None
    claimed_counts = None
    if not isinstance(summary, dict):
        violations.append("STRUCTURE: summary is missing or not an object")
    else:
        claimed_decision = summary.get("gate_decision")
        if claimed_decision not in DECISIONS:
            violations.append(
                f"STRUCTURE: summary.gate_decision must be one of "
                f"{DECISIONS}, got {claimed_decision!r}")
            claimed_decision = None
        claimed_counts = summary.get("counts")
        if not isinstance(claimed_counts, dict):
            violations.append("STRUCTURE: summary.counts is missing or not an object")
            claimed_counts = None
        else:
            for key in _COUNT_KEYS:
                if not _is_int(claimed_counts.get(key)) or claimed_counts[key] < 0:
                    violations.append(
                        f"STRUCTURE: summary.counts.{key} must be a "
                        f"non-negative integer, got {claimed_counts.get(key)!r}")

    checks = report.get("checks")
    if not isinstance(checks, list):
        violations.append("STRUCTURE: checks is missing or not an array")
        return finish(claimed_decision)

    # --- per-check rules -----------------------------------------------------
    seen_ids = []
    for index, check in enumerate(checks):
        where = f"checks[{index}]"
        if not isinstance(check, dict):
            violations.append(f"STRUCTURE: {where} is not an object")
            continue
        check_id = check.get("check_id")
        if check_id in CHECK_IDS:
            where = check_id
            seen_ids.append(check_id)
        else:
            violations.append(
                f"STRUCTURE: {where}.check_id must be one of {CHECK_IDS}, "
                f"got {check_id!r}")
        status = check.get("status")
        if status not in STATUSES:
            violations.append(
                f"STRUCTURE: {where}.status must be one of {STATUSES}, "
                f"got {status!r}")
            continue
        for key, mapped in _COUNT_KEYS.items():
            if status == mapped:
                actual_counts[key] += 1
        blocking = check.get("blocking")
        if not isinstance(blocking, bool):
            violations.append(
                f"STRUCTURE: {where}.blocking must be a boolean, "
                f"got {blocking!r}")
            blocking = True  # fail closed

        raw_counts = check.get("raw_counts")
        if not isinstance(raw_counts, dict):
            violations.append(f"STRUCTURE: {where}.raw_counts is not an object")
            raw_counts = {}
        metrics = check.get("metrics")
        if not isinstance(metrics, list):
            violations.append(f"STRUCTURE: {where}.metrics is not an array")
            metrics = []

        for m_index, metric in enumerate(metrics):
            m_where = f"{where}.metrics[{m_index}]"
            if not isinstance(metric, dict):
                violations.append(f"STRUCTURE: {m_where} is not an object")
                continue
            if not isinstance(metric.get("name"), str) or not metric["name"]:
                violations.append(f"STRUCTURE: {m_where}.name is missing")
            numerator = metric.get("numerator")
            denominator = metric.get("denominator")
            if not _is_number(numerator) or numerator < 0:
                violations.append(
                    f"STRUCTURE: {m_where}.numerator must be a non-negative "
                    f"number, got {numerator!r}")
            if not _is_int(denominator) or denominator < 0:
                violations.append(
                    f"STRUCTURE: {m_where}.denominator must be a "
                    f"non-negative integer, got {denominator!r}")
                continue
            value = metric.get("value")
            undefined_reason = metric.get("undefined_reason")
            if denominator == 0:
                if value is not None or undefined_reason != "ZERO_DENOMINATOR":
                    violations.append(
                        f"ZERO_DENOMINATOR_LIE: {m_where} "
                        f"({metric.get('name')!r}) has denominator 0 but "
                        f"value={value!r} undefined_reason="
                        f"{undefined_reason!r}; must be value=null and "
                        "undefined_reason='ZERO_DENOMINATOR'")
            else:
                if value is not None and not _is_number(value):
                    violations.append(
                        f"STRUCTURE: {m_where}.value must be a number or "
                        f"null, got {value!r}")
                elif (_is_number(value) and _is_number(numerator)
                        and abs(value - numerator / denominator) > 1e-9):
                    violations.append(
                        f"METRIC_VALUE_MISMATCH: {m_where} "
                        f"({metric.get('name')!r}) value={value!r} != "
                        f"numerator/denominator={numerator}/{denominator}")

        if status == "FAIL":
            if blocking:
                violations.append(f"BLOCKING_FAIL: {where} is FAIL and blocking")
            else:
                drift_warnings.append(f"NON_BLOCKING_FAIL: {where} is FAIL")
        elif status == "NOT_RUN":
            if evidence_tier == "BLIND_EXTERNAL":
                violations.append(
                    f"BLIND_EXTERNAL_NOT_RUN: {where} is NOT_RUN but "
                    "evidence_tier claims BLIND_EXTERNAL")
            elif blocking:
                violations.append(
                    f"BLOCKING_NOT_RUN: {where} is NOT_RUN and blocking; "
                    "NOT_RUN never converts to PASS")
            else:
                drift_warnings.append(f"NON_BLOCKING_NOT_RUN: {where} is NOT_RUN")
        elif status == "XFAIL_SPEC_DRIFT":
            if evidence_tier == "BLIND_EXTERNAL":
                violations.append(
                    f"BLIND_EXTERNAL_XFAIL: {where} is XFAIL_SPEC_DRIFT but "
                    "evidence_tier claims BLIND_EXTERNAL")
            tracking = check.get("drift_tracking")
            if not isinstance(tracking, dict):
                violations.append(
                    f"DRIFT_TRACKING_MISSING: {where} is XFAIL_SPEC_DRIFT "
                    "without drift_tracking {issue_ref, expires_on}")
            else:
                issue_ref = tracking.get("issue_ref")
                expires_on = _parse_date(tracking.get("expires_on"))
                if not isinstance(issue_ref, str) or not issue_ref.strip():
                    violations.append(
                        f"DRIFT_TRACKING_MISSING: {where}.drift_tracking."
                        "issue_ref is missing or empty")
                if expires_on is None:
                    violations.append(
                        f"DRIFT_TRACKING_MISSING: {where}.drift_tracking."
                        f"expires_on is missing or not a YYYY-MM-DD date, "
                        f"got {tracking.get('expires_on')!r}")
                elif expires_on < today_date:
                    violations.append(
                        f"DRIFT_EXPIRED: {where} drift expired on "
                        f"{expires_on.isoformat()} (today "
                        f"{today_date.isoformat()}, issue_ref={issue_ref!r})")
                elif isinstance(issue_ref, str) and issue_ref.strip():
                    drift_warnings.append(
                        f"DRIFT_ACTIVE: {where} XFAIL_SPEC_DRIFT tracked by "
                        f"{issue_ref!r} until {expires_on.isoformat()}")
        elif status == "PASS":
            delta = raw_counts.get("new_evidence_delta")
            agreement = raw_counts.get("agreement_rate")
            if agreement is None:
                for metric in metrics:
                    if (isinstance(metric, dict)
                            and metric.get("name") == "agreement_rate"
                            and _is_number(metric.get("value"))):
                        agreement = metric["value"]
                        break
            if not _is_int(delta) or delta < 0 or not _is_number(agreement) \
                    or not (0 <= agreement <= 1):
                violations.append(
                    f"ANTI_COLLUSION_UNEVALUABLE: {where} is PASS but "
                    f"raw_counts.new_evidence_delta={delta!r} / "
                    f"agreement_rate={agreement!r} are missing or invalid; "
                    "the anti-collusion guard must be evaluable")
            elif delta == 0 and agreement >= collusion_agreement_threshold:
                violations.append(
                    f"ANTI_COLLUSION: {where} is PASS with "
                    "new_evidence_delta=0 and agreement_rate="
                    f"{agreement} >= threshold "
                    f"{collusion_agreement_threshold} (unvalidated "
                    "placeholder constant); high agreement with zero new "
                    "evidence is not corroboration")

    duplicates = sorted({cid for cid in seen_ids if seen_ids.count(cid) > 1})
    if duplicates:
        violations.append(f"STRUCTURE: duplicate check_id(s): {duplicates}")
    missing = [cid for cid in CHECK_IDS if cid not in seen_ids]
    if missing:
        violations.append(f"STRUCTURE: missing check_id(s): {missing}")

    # --- summary counts vs actual -------------------------------------------
    if claimed_counts is not None:
        for key in _COUNT_KEYS:
            claimed = claimed_counts.get(key)
            if _is_int(claimed) and claimed != actual_counts[key]:
                violations.append(
                    f"COUNTS_MISMATCH: summary.counts.{key}={claimed} but "
                    f"actual {_COUNT_KEYS[key]} count is {actual_counts[key]}")

    # Dedupe (jsonschema + structural checks can report the same rule)
    # while preserving order.
    violations[:] = list(dict.fromkeys(violations))
    drift_warnings[:] = list(dict.fromkeys(drift_warnings))
    return finish(claimed_decision)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Local CI contract gate (see module docstring).")
    parser.add_argument("--report", required=True, type=Path,
                        help="contract report JSON to evaluate")
    parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA,
                        help=f"contract schema JSON (default {DEFAULT_SCHEMA})")
    parser.add_argument("--today", default=None,
                        help="YYYY-MM-DD used for drift expiry "
                             "(default: today)")
    parser.add_argument("--summary-out", type=Path, default=None,
                        help="also write the JSON gate summary to this path")
    parser.add_argument(
        "--collusion-agreement-threshold", type=float,
        default=DEFAULT_COLLUSION_AGREEMENT_THRESHOLD,
        help="anti-collusion agreement_rate threshold in [0, 1] "
             f"(default {DEFAULT_COLLUSION_AGREEMENT_THRESHOLD}; "
             "unvalidated placeholder constant, not empirically verified)")
    args = parser.parse_args(argv)

    if not (0 <= args.collusion_agreement_threshold <= 1):
        parser.error("--collusion-agreement-threshold must be in [0, 1]")
    if args.today is not None and _parse_date(args.today) is None:
        parser.error("--today must be a YYYY-MM-DD date")

    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        result = {
            "gate_decision": "BLOCK",
            "exit_code": 1,
            "violations": [f"REPORT_UNREADABLE: cannot read report "
                           f"{args.report}: {exc}"],
            "drift_warnings": [],
            "actual_counts": _empty_counts(),
            "evidence_tier": None,
            "commit_sha": None,
            "today": args.today or datetime.date.today().isoformat(),
            "collusion_agreement_threshold":
                args.collusion_agreement_threshold,
            "collusion_threshold_note":
                "unvalidated placeholder constant, not empirically verified",
        }
    else:
        result = evaluate_contract(
            report, schema=args.schema, today=args.today,
            collusion_agreement_threshold=args.collusion_agreement_threshold)

    text = json.dumps(result, ensure_ascii=False, indent=2)
    print(text)
    if args.summary_out is not None:
        args.summary_out.parent.mkdir(parents=True, exist_ok=True)
        args.summary_out.write_text(text + "\n", encoding="utf-8")
    return result["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
