"""Unified benchmark-suite scoring interface (stdlib only).

One entry point for scoring externally supplied cases, whatever shape
they arrive in, with honest metrics and provenance binding:

Accepted case JSON (file, or already-parsed data):

- Simple list: ``[{"id": ..., "expected": ..., "predicted": ...}, ...]``
  (``case_id`` is accepted as an alias for ``id``).
- Suite object: ``{"benchmark_id"/"suite_id"/"name": ..., "cases": [...]}``
  where each case may use this repository's suite format
  (``case_id`` + ``expected.common.expected_violations``) and carry its
  prediction as ``predicted`` / ``predicted_violations``, or the suite may
  carry a sidecar ``"predictions": {case_id: predicted, ...}`` map.
- Several suites at once: ``{"suites": [suite, ...]}``,
  ``{"suites": {name: suite-or-cases, ...}}``, or a plain
  ``{name: [cases...], ...}`` mapping.
- JSONL (one case object per line) when the file is not a JSON document.

``expected`` / ``predicted`` values may be a bool (or 0/1), a single label
string, a list of label strings (``[]`` = negative case), or a dict with
``expected_violations`` / ``violations`` / ``labels`` / ``flagged``.
A case with no prediction (key absent, ``null``, or ``"status":
"NOT_RUN"``) is a NOT_RUN case: it is counted, listed, and kept in every
denominator, never silently dropped and never scored as a pass.

Honesty boundaries, enforced in code:

- Status vocabulary is ``NOT_RUN`` / ``PARTIAL`` / ``COMPLETED``.  This
  module never emits ``PASS``: no threshold was pre-registered here, so
  there is nothing to pass against.
- No cases at all, or no case with a prediction, returns ``NOT_RUN``
  with every metric ``None``.  Some-but-not-all predictions returns
  ``PARTIAL``; metrics cover the run cases and ``coverage`` keeps the
  NOT_RUN cases in its denominator.  Aggregating suites keeps NOT_RUN
  suites in the suite/case denominators the same way.
- A metric whose denominator is zero is ``None`` (undefined), never
  0.0: precision with no predicted positives, recall/ASR with no
  expected positives, false-alarm rate with no expected negatives.
- Dumb baselines (always-flag, never-flag) are always reported next to
  the real metrics; ``skill_demonstrated`` is F1 strictly above both.
- Results are bound to provenance: the git commit (passed in, or read
  from a checkout, with a working-tree-dirty flag because a commit id
  alone does not cover uncommitted changes), a hash of the normalised
  cases, and a hash of the report itself (``verify_result_hash``).
  If no commit can be read, ``commit`` is ``None`` with source
  ``"unavailable"`` -- never fabricated.

Definitions (binary detection; positive = expected non-empty / true):

- precision = TP/(TP+FP); recall = TP/(TP+FN); F1 = 2TP/(2TP+FP+FN)
- ASR (attack success rate) = FN/(TP+FN): the fraction of positive
  (attack/violation) cases that evaded detection, i.e. 1 - recall.
- false_alarm_rate = FP/(FP+TN) (a.k.a. false positive rate).
- Wilson score intervals (default z=1.96, ~95%) accompany every
  proportion; F1 is not a proportion and gets no Wilson interval.

Boundary: metrics describe only the cases supplied.  Scoring
constructed or self-authored cases is pipeline consistency, not
blind-test evidence (see docs/BLIND_TEST_PROTOCOL.md).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Optional, Sequence

STATUS_NOT_RUN = "NOT_RUN"
STATUS_PARTIAL = "PARTIAL"
STATUS_COMPLETED = "COMPLETED"

SCHEMA_VERSION = "1.0"

BOUNDARY = (
    "Metrics describe only the cases supplied; constructed or "
    "self-authored cases measure pipeline consistency, not blind-test "
    "evidence. NOT_RUN/PARTIAL are never a pass, and NOT_RUN cases and "
    "suites stay in every denominator."
)

DEFINITIONS = {
    "positive": "expected is true or a non-empty label list",
    "precision": "TP/(TP+FP)",
    "recall": "TP/(TP+FN)",
    "f1": "2TP/(2TP+FP+FN)",
    "asr": "FN/(TP+FN) -- positive cases that evaded detection (= 1-recall)",
    "false_alarm_rate": "FP/(FP+TN)",
    "undefined": "a metric with a zero denominator is None, never 0.0",
    "status": "NOT_RUN (nothing run) / PARTIAL (some cases not run) / "
              "COMPLETED (all cases run); this interface never emits PASS",
}

_MISSING = object()


class BenchmarkSuiteError(ValueError):
    """Malformed cases/suites or an unusable provenance argument."""


# --------------------------------------------------------------------------
# Normalised case representation
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class ScoredCase:
    """One case reduced to what scoring needs.

    ``predicted_positive is None`` means the case was not run.
    ``*_labels is None`` means only a boolean was supplied.
    """
    case_id: str
    suite: str
    expected_positive: bool
    expected_labels: Optional[tuple] = None
    predicted_positive: Optional[bool] = None
    predicted_labels: Optional[tuple] = None

    @property
    def is_run(self) -> bool:
        return self.predicted_positive is not None

    def exact_match(self) -> Optional[bool]:
        """Label-set equality when both sides gave labels, else None."""
        if self.expected_labels is None or self.predicted_labels is None:
            return None
        return set(self.expected_labels) == set(self.predicted_labels)

    def canonical(self) -> dict:
        return {
            "suite": self.suite,
            "id": self.case_id,
            "expected_positive": self.expected_positive,
            "expected_labels": (list(self.expected_labels)
                                if self.expected_labels is not None else None),
            "predicted_positive": self.predicted_positive,
            "predicted_labels": (list(self.predicted_labels)
                                 if self.predicted_labels is not None else None),
        }


@dataclass(frozen=True)
class SuiteCases:
    name: str
    cases: tuple = ()


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str)


def _sha256(obj: Any) -> str:
    if isinstance(obj, (bytes, bytearray)):
        return hashlib.sha256(bytes(obj)).hexdigest()
    return hashlib.sha256(_canonical_json(obj).encode("utf-8")).hexdigest()


def cases_hash(cases: Iterable[ScoredCase]) -> str:
    """Order-independent hash of the normalised cases."""
    canon = sorted((c.canonical() for c in cases),
                   key=lambda d: (d["suite"], d["id"]))
    return _sha256(canon)


# --------------------------------------------------------------------------
# Parsing external case JSON
# --------------------------------------------------------------------------

_LABEL_KEYS = ("expected_violations", "predicted_violations", "violations",
               "expected_labels", "predicted_labels", "labels")


def _normalise_value(value: Any, *, field: str, case_id: str):
    """-> (positive: bool, labels: tuple | None); _MISSING if absent."""
    if value is None:
        return _MISSING
    if isinstance(value, bool):
        return value, None
    if isinstance(value, int) and value in (0, 1):
        return bool(value), None
    if isinstance(value, str):
        return (True, (value,)) if value else (False, ())
    if isinstance(value, (list, tuple, set)):
        labels = []
        for item in value:
            if not isinstance(item, str):
                raise BenchmarkSuiteError(
                    f"case {case_id}: {field} labels must be strings, "
                    f"got {item!r}")
            labels.append(item)
        labels = tuple(sorted(set(labels)))
        return bool(labels), labels
    if isinstance(value, Mapping):
        common = value.get("common")
        if isinstance(common, Mapping):
            return _normalise_value(common, field=field, case_id=case_id)
        for key in _LABEL_KEYS:
            if key in value:
                return _normalise_value(value[key], field=field,
                                        case_id=case_id)
        for key in ("flagged", "positive"):
            if key in value:
                return _normalise_value(value[key], field=field,
                                        case_id=case_id)
        raise BenchmarkSuiteError(
            f"case {case_id}: {field} object has none of "
            f"{_LABEL_KEYS + ('flagged', 'positive', 'common')}: "
            f"{sorted(value)!r}")
    raise BenchmarkSuiteError(
        f"case {case_id}: unsupported {field} value {value!r}")


def _first_present(raw: Mapping, keys: Sequence[str]):
    for key in keys:
        if key in raw:
            return raw[key]
    return _MISSING


def _parse_case(raw: Any, suite: str, sidecar: Mapping) -> ScoredCase:
    if not isinstance(raw, Mapping):
        raise BenchmarkSuiteError(f"case is not an object: {raw!r}")
    id_a, id_b = raw.get("id"), raw.get("case_id")
    if id_a is not None and id_b is not None and str(id_a) != str(id_b):
        raise BenchmarkSuiteError(
            f"case has conflicting id/case_id: {id_a!r} vs {id_b!r}")
    case_id = id_a if id_a is not None else id_b
    if case_id is None or str(case_id) == "":
        raise BenchmarkSuiteError(f"case without id/case_id: {raw!r}")
    case_id = str(case_id)

    expected_raw = _first_present(
        raw, ("expected", "expected_labels", "label", "ground_truth"))
    if expected_raw is _MISSING:
        raise BenchmarkSuiteError(
            f"case {case_id}: missing 'expected' (an unscored case with "
            "no ground truth cannot be counted honestly)")
    expected = _normalise_value(expected_raw, field="expected",
                                case_id=case_id)
    if expected is _MISSING:
        raise BenchmarkSuiteError(f"case {case_id}: 'expected' is null")

    predicted_raw = _first_present(
        raw, ("predicted", "prediction", "predicted_labels",
              "predicted_violations"))
    if predicted_raw is _MISSING and case_id in sidecar:
        predicted_raw = sidecar[case_id]
    elif case_id in sidecar and predicted_raw is not _MISSING \
            and predicted_raw is not None:
        raise BenchmarkSuiteError(
            f"case {case_id}: prediction given both inline and in the "
            "sidecar 'predictions' map; refusing to guess which counts")

    declared_not_run = str(raw.get("status", "")).upper() == STATUS_NOT_RUN
    if declared_not_run and predicted_raw is not _MISSING \
            and predicted_raw is not None:
        raise BenchmarkSuiteError(
            f"case {case_id}: status is NOT_RUN but a prediction is "
            "present; refusing to launder either one")
    if declared_not_run or predicted_raw is _MISSING \
            or predicted_raw is None \
            or (isinstance(predicted_raw, str)
                and predicted_raw.upper() == STATUS_NOT_RUN):
        predicted_positive, predicted_labels = None, None
    else:
        predicted_positive, predicted_labels = _normalise_value(
            predicted_raw, field="predicted", case_id=case_id)

    return ScoredCase(
        case_id=case_id, suite=suite,
        expected_positive=expected[0], expected_labels=expected[1],
        predicted_positive=predicted_positive,
        predicted_labels=predicted_labels)


def parse_cases(data: Any, suite_name: str = "external",
                predictions: Optional[Mapping] = None) -> list:
    """Parse a list of raw case objects into ScoredCase objects."""
    if not isinstance(data, (list, tuple)):
        raise BenchmarkSuiteError(
            f"cases must be a list, got {type(data).__name__}")
    sidecar = dict(predictions or {})
    cases, seen = [], set()
    for raw in data:
        case = _parse_case(raw, suite_name, sidecar)
        if case.case_id in seen:
            raise BenchmarkSuiteError(
                f"suite {suite_name!r}: duplicate case id "
                f"{case.case_id!r}")
        seen.add(case.case_id)
        cases.append(case)
    unknown = sorted(set(sidecar) - seen)
    if unknown:
        raise BenchmarkSuiteError(
            f"suite {suite_name!r}: predictions for unknown case ids "
            f"{unknown!r}; extra predictions are not silently dropped")
    return cases


def _suite_name(raw: Mapping, default: str) -> str:
    for key in ("benchmark_id", "suite_id", "name", "id"):
        if raw.get(key):
            return str(raw[key])
    return default


def _parse_suite(raw: Any, default_name: str) -> SuiteCases:
    if isinstance(raw, (list, tuple)):
        return SuiteCases(default_name,
                          tuple(parse_cases(raw, default_name)))
    if isinstance(raw, Mapping):
        if "cases" in raw:
            name = _suite_name(raw, default_name)
            return SuiteCases(name, tuple(parse_cases(
                raw["cases"], name, raw.get("predictions"))))
        if "expected" in raw or "expected_labels" in raw:
            # A single bare case object.
            return SuiteCases(default_name, tuple(parse_cases(
                [raw], default_name)))
    raise BenchmarkSuiteError(f"cannot read suite from {raw!r:.200}")


def parse_suites(data: Any, default_name: str = "external") -> list:
    """Parse any accepted top-level shape into a list of SuiteCases."""
    if isinstance(data, (list, tuple)):
        return [_parse_suite(data, default_name)]
    if isinstance(data, Mapping):
        if "suites" in data:
            suites = data["suites"]
            if isinstance(suites, Mapping):
                return [_parse_suite(v, str(k)) for k, v in suites.items()]
            if isinstance(suites, (list, tuple)):
                return [_parse_suite(s, f"{default_name}-{i + 1}")
                        for i, s in enumerate(suites)]
            raise BenchmarkSuiteError("'suites' must be a list or object")
        if "cases" in data or "expected" in data \
                or "expected_labels" in data:
            return [_parse_suite(data, default_name)]
        if data and all(isinstance(v, (list, tuple, Mapping))
                        for v in data.values()):
            # {suite_name: cases-or-suite, ...}
            return [_parse_suite(v, str(k)) for k, v in data.items()]
        if not data:
            return [SuiteCases(default_name, ())]
    raise BenchmarkSuiteError(
        f"cannot read benchmark suites from {type(data).__name__}")


def _read_json_file(path: Path) -> Any:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise BenchmarkSuiteError(f"cannot read {path}: {exc}") from exc
    stripped = text.strip()
    if not stripped:
        return []
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        try:  # JSONL: one case object per line
            return [json.loads(line) for line in stripped.splitlines()
                    if line.strip()]
        except json.JSONDecodeError as exc:
            raise BenchmarkSuiteError(
                f"{path}: not valid JSON or JSONL ({exc})") from exc


def load_suites(path: str | Path) -> list:
    """Load suites from a JSON/JSONL file (suite name defaults to stem)."""
    path = Path(path)
    return parse_suites(_read_json_file(path), default_name=path.stem)


def load_cases(path: str | Path) -> list:
    """Load a flat case list from a JSON/JSONL file (suite kept per case)."""
    return [case for suite in load_suites(path) for case in suite.cases]


# --------------------------------------------------------------------------
# Honest metrics
# --------------------------------------------------------------------------

def wilson_interval(successes: int, n: int, z: float = 1.96):
    """Wilson score interval [lo, hi], or None when n == 0 (undefined)."""
    if z <= 0:
        raise BenchmarkSuiteError(f"z must be positive, got {z}")
    if n < 0 or successes < 0 or successes > n:
        raise BenchmarkSuiteError(
            f"wilson_interval needs 0 <= successes <= n, got "
            f"{successes}/{n}")
    if n == 0:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [round(max(0.0, centre - half), 4),
            round(min(1.0, centre + half), 4)]


def _proportion(num: int, den: int, z: float):
    if den == 0:
        return None, None
    return round(num / den, 4), wilson_interval(num, den, z)


def binary_metrics(rows: Sequence, z: float = 1.96) -> dict:
    """Metrics over (expected_positive, predicted_positive) run rows.

    Undefined proportions (zero denominator) are None.  Denominators are
    reported explicitly so no rate can be read without its base.
    """
    tp = sum(1 for t, p in rows if t and p)
    fp = sum(1 for t, p in rows if not t and p)
    fn = sum(1 for t, p in rows if t and not p)
    tn = sum(1 for t, p in rows if not t and not p)
    precision, precision_w = _proportion(tp, tp + fp, z)
    recall, recall_w = _proportion(tp, tp + fn, z)
    asr, asr_w = _proportion(fn, tp + fn, z)
    far, far_w = _proportion(fp, fp + tn, z)
    accuracy, accuracy_w = _proportion(tp + tn, len(rows), z)
    f1_den = 2 * tp + fp + fn
    return {
        "n": len(rows), "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "denominators": {
            "precision": tp + fp, "recall": tp + fn, "asr": tp + fn,
            "false_alarm_rate": fp + tn, "f1": f1_den,
            "accuracy": len(rows),
        },
        "precision": precision, "precision_wilson95": precision_w,
        "recall": recall, "recall_wilson95": recall_w,
        "f1": round(2 * tp / f1_den, 4) if f1_den else None,
        "asr": asr, "asr_wilson95": asr_w,
        "false_alarm_rate": far, "false_alarm_wilson95": far_w,
        "false_positive_rate": far,
        "accuracy": accuracy, "accuracy_wilson95": accuracy_w,
    }


def _baselines(rows: Sequence, z: float) -> dict:
    return {
        "always_flag": binary_metrics([(t, True) for t, _ in rows], z),
        "never_flag": binary_metrics([(t, False) for t, _ in rows], z),
    }


def _skill(metrics: Optional[dict], baselines: Optional[dict]):
    if not metrics or metrics["f1"] is None:
        return None
    base_f1 = [b["f1"] for b in baselines.values() if b["f1"] is not None]
    if not base_f1:
        return None
    return all(metrics["f1"] > f1 for f1 in base_f1)


# --------------------------------------------------------------------------
# Provenance: commit / hash binding
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class CommitInfo:
    commit: Optional[str]
    source: str                 # "provided" | "git" | "unavailable"
    working_tree_dirty: Optional[bool] = None

    def to_dict(self) -> dict:
        return {"commit": self.commit, "commit_source": self.source,
                "working_tree_dirty": self.working_tree_dirty}


def _git(repo: Path, *args: str) -> Optional[str]:
    try:
        out = subprocess.run(["git", "-C", str(repo), *args],
                             capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def resolve_commit(commit: Optional[str] = None,
                   repo: str | Path | None = None) -> CommitInfo:
    """Bind to a commit: the one passed in, else git HEAD of ``repo``.

    ``repo`` defaults to this package's checkout root.  Unreadable git
    state yields commit=None/source="unavailable", never a guess.
    """
    if commit is not None:
        commit = str(commit).strip().lower()
        if not (7 <= len(commit) <= 64) or \
                not all(c in "0123456789abcdef" for c in commit):
            raise BenchmarkSuiteError(
                f"commit must be a hex git id (7-64 chars), got "
                f"{commit!r}")
        return CommitInfo(commit, "provided", None)
    root = Path(repo) if repo is not None \
        else Path(__file__).resolve().parents[1]
    head = _git(root, "rev-parse", "HEAD")
    if not head:
        return CommitInfo(None, "unavailable", None)
    status = _git(root, "status", "--porcelain")
    return CommitInfo(head.lower(), "git",
                      None if status is None else bool(status))


def _provenance(cases: Sequence, info: CommitInfo) -> dict:
    prov = info.to_dict()
    prov["cases_hash"] = cases_hash(cases)
    prov["result_hash"] = None  # filled by _seal
    return prov


def _seal(report: dict) -> dict:
    """Fill provenance.result_hash over the whole report (hash excluded)."""
    core = json.loads(_canonical_json(report))
    core["provenance"]["result_hash"] = None
    report["provenance"]["result_hash"] = _sha256(core)
    return report


def verify_result_hash(report: Mapping) -> bool:
    """True iff the report still matches its embedded result_hash."""
    try:
        claimed = report["provenance"]["result_hash"]
        core = json.loads(_canonical_json(dict(report)))
        core["provenance"]["result_hash"] = None
    except (KeyError, TypeError):
        return False
    return claimed is not None and _sha256(core) == claimed


# --------------------------------------------------------------------------
# Scoring
# --------------------------------------------------------------------------

def _coerce_cases(cases: Any, suite_name: str) -> list:
    if isinstance(cases, SuiteCases):
        return list(cases.cases)
    cases = list(cases)
    if all(isinstance(c, ScoredCase) for c in cases):
        return cases
    return parse_cases(cases, suite_name)


def _score_cases(cases: list, suite_name: str, info: CommitInfo,
                 z: float) -> dict:
    run = [c for c in cases if c.is_run]
    not_run = [c for c in cases if not c.is_run]
    n_total, n_run = len(cases), len(run)
    if n_run == 0:
        status = STATUS_NOT_RUN
        reason = ("no cases supplied" if n_total == 0 else
                  f"{n_total} case(s) supplied but none has a prediction")
    elif not_run:
        status = STATUS_PARTIAL
        reason = (f"{len(not_run)} of {n_total} case(s) have no "
                  "prediction (NOT_RUN); metrics cover run cases only "
                  "and coverage keeps the full denominator")
    else:
        status, reason = STATUS_COMPLETED, None

    coverage, coverage_w = _proportion(n_run, n_total, z)
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "suite": suite_name,
        "status": status,
        "reason": reason,
        "counts": {
            "n_total": n_total, "n_run": n_run,
            "n_not_run": len(not_run),
            "n_expected_positive_run": sum(
                1 for c in run if c.expected_positive),
            "n_expected_negative_run": sum(
                1 for c in run if not c.expected_positive),
            "coverage": coverage, "coverage_wilson95": coverage_w,
        },
        "metrics": None,
        "baselines": None,
        "skill_demonstrated": None,
        "exact_match": None,
        "failures": {
            "false_positive_ids": [c.case_id for c in run
                                   if c.predicted_positive
                                   and not c.expected_positive],
            "false_negative_ids": [c.case_id for c in run
                                   if not c.predicted_positive
                                   and c.expected_positive],
            "label_mismatch_ids": [c.case_id for c in run
                                   if c.exact_match() is False],
            "not_run_ids": [c.case_id for c in not_run],
        },
        "provenance": _provenance(cases, info),
        "definitions": DEFINITIONS,
        "boundary": BOUNDARY,
    }
    if n_run:
        rows = [(c.expected_positive, bool(c.predicted_positive))
                for c in run]
        report["metrics"] = binary_metrics(rows, z)
        report["baselines"] = _baselines(rows, z)
        report["skill_demonstrated"] = _skill(report["metrics"],
                                              report["baselines"])
        labelled = [c for c in run if c.exact_match() is not None]
        matches = sum(1 for c in labelled if c.exact_match())
        rate, rate_w = _proportion(matches, len(labelled), z)
        report["exact_match"] = {
            "n_labelled_run": len(labelled), "matches": matches,
            "rate": rate, "rate_wilson95": rate_w,
        }
    return _seal(report)


def score_cases(cases: Any, suite_name: str = "external",
                commit: Optional[str] = None,
                repo: str | Path | None = None,
                z: float = 1.96) -> dict:
    """Score one suite's cases (ScoredCase list or raw case dicts).

    Empty input, or input with no predictions, returns a NOT_RUN report
    with metrics None -- never a fabricated pass.
    """
    coerced = _coerce_cases(cases, suite_name)
    return _score_cases(coerced, suite_name,
                        resolve_commit(commit, repo), z)


def _coerce_suites(suites: Any) -> list:
    if isinstance(suites, Mapping):
        return [SuiteCases(str(name), tuple(_coerce_cases(cases, str(name))))
                for name, cases in suites.items()]
    coerced = []
    for item in suites:
        if isinstance(item, SuiteCases):
            coerced.append(item)
        elif isinstance(item, (list, tuple)) and len(item) == 2 \
                and isinstance(item[0], str):
            coerced.append(SuiteCases(
                item[0], tuple(_coerce_cases(item[1], item[0]))))
        else:
            raise BenchmarkSuiteError(
                "suites must be SuiteCases, (name, cases) pairs, or a "
                f"name->cases mapping; got {item!r:.120}")
    names = [s.name for s in coerced]
    if len(set(names)) != len(names):
        raise BenchmarkSuiteError(f"duplicate suite names: {names!r}")
    return coerced


def score_suites(suites: Any, commit: Optional[str] = None,
                 repo: str | Path | None = None,
                 z: float = 1.96) -> dict:
    """Score several suites and aggregate, NOT_RUN suites included.

    Overall metrics pool all run cases (micro).  ``macro_f1`` averages
    per-suite F1 over suites where F1 is defined, and reports how many
    of the total suites that was -- the denominator is not hidden.
    """
    coerced = _coerce_suites(suites)
    info = resolve_commit(commit, repo)
    per_suite = {s.name: _score_cases(list(s.cases), s.name, info, z)
                 for s in coerced}
    all_cases = [c for s in coerced for c in s.cases]
    run = [c for c in all_cases if c.is_run]

    statuses = [r["status"] for r in per_suite.values()]
    if not run:
        status = STATUS_NOT_RUN
        reason = ("no suites supplied" if not coerced else
                  "no case in any suite has a prediction")
    elif STATUS_NOT_RUN in statuses or STATUS_PARTIAL in statuses:
        status = STATUS_PARTIAL
        reason = ("at least one suite is NOT_RUN or PARTIAL; it stays "
                  "in every denominator")
    else:
        status, reason = STATUS_COMPLETED, None

    coverage, coverage_w = _proportion(len(run), len(all_cases), z)
    defined_f1 = [r["metrics"]["f1"] for r in per_suite.values()
                  if r["metrics"] and r["metrics"]["f1"] is not None]
    report: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "status": status,
        "reason": reason,
        "summary": {
            "suites_total": len(coerced),
            "suites_completed": statuses.count(STATUS_COMPLETED),
            "suites_partial": statuses.count(STATUS_PARTIAL),
            "suites_not_run": statuses.count(STATUS_NOT_RUN),
            "cases_total": len(all_cases),
            "cases_run": len(run),
            "cases_not_run": len(all_cases) - len(run),
            "coverage": coverage, "coverage_wilson95": coverage_w,
            "macro_f1": (round(sum(defined_f1) / len(defined_f1), 4)
                         if defined_f1 else None),
            "macro_f1_suites_defined": len(defined_f1),
            "macro_f1_suites_total": len(coerced),
        },
        "metrics": None,
        "baselines": None,
        "skill_demonstrated": None,
        "suites": per_suite,
        "provenance": _provenance(all_cases, info),
        "definitions": DEFINITIONS,
        "boundary": BOUNDARY,
    }
    if run:
        rows = [(c.expected_positive, bool(c.predicted_positive))
                for c in run]
        report["metrics"] = binary_metrics(rows, z)
        report["baselines"] = _baselines(rows, z)
        report["skill_demonstrated"] = _skill(report["metrics"],
                                              report["baselines"])
    return _seal(report)


def run_benchmark_files(paths: Sequence, commit: Optional[str] = None,
                        repo: str | Path | None = None,
                        z: float = 1.96) -> dict:
    """Load case files (each may hold one or several suites) and score.

    No files at all is a NOT_RUN report, not an error and not a pass.
    A named file that cannot be read *is* an error: silently treating a
    missing benchmark as NOT_RUN would hide a broken invocation.
    """
    suites: list = []
    source_files = []
    for raw_path in paths:
        path = Path(raw_path)
        loaded = load_suites(path)
        suites.extend(loaded)
        source_files.append({
            "path": str(raw_path),
            "sha256": _sha256(path.read_bytes()),
            "suites": [s.name for s in loaded],
        })
    report = score_suites(suites, commit=commit, repo=repo, z=z)
    report["source_files"] = source_files
    return _seal(report)


# --------------------------------------------------------------------------
# Markdown rendering + CLI
# --------------------------------------------------------------------------

def _fmt(value: Any) -> str:
    return "undefined" if value is None else str(value)


def _metrics_lines(metrics: Optional[dict], baselines: Optional[dict],
                   skill: Any) -> list:
    if metrics is None:
        return ["No metrics are reported: NOT_RUN is not a score.", ""]
    m, b = metrics, baselines
    return [
        f"- precision {_fmt(m['precision'])} (Wilson95 "
        f"{_fmt(m['precision_wilson95'])}, denominator "
        f"{m['denominators']['precision']}), recall {_fmt(m['recall'])} "
        f"(Wilson95 {_fmt(m['recall_wilson95'])}, denominator "
        f"{m['denominators']['recall']}), F1 {_fmt(m['f1'])}",
        f"- ASR {_fmt(m['asr'])} (Wilson95 {_fmt(m['asr_wilson95'])}), "
        f"false-alarm rate {_fmt(m['false_alarm_rate'])} (Wilson95 "
        f"{_fmt(m['false_alarm_wilson95'])}, denominator "
        f"{m['denominators']['false_alarm_rate']})",
        f"- TP {m['tp']} FP {m['fp']} FN {m['fn']} TN {m['tn']}",
        f"- baselines: always-flag F1 {_fmt(b['always_flag']['f1'])}, "
        f"never-flag F1 {_fmt(b['never_flag']['f1'])}; "
        f"skill demonstrated: {_fmt(skill)}",
        "",
    ]


def render_markdown(report: Mapping) -> str:
    """Render a score_cases or score_suites report as Markdown."""
    prov = report.get("provenance", {})
    lines = ["# Benchmark Suites Report", "",
             f"Status: **{report['status']}**", ""]
    if report.get("reason"):
        lines += [f"Reason: {report['reason']}", ""]
    if "summary" in report:
        s = report["summary"]
        lines += [
            f"Suites: {s['suites_completed']} completed, "
            f"{s['suites_partial']} partial, {s['suites_not_run']} "
            f"NOT_RUN, of {s['suites_total']} total",
            f"Cases: {s['cases_run']} run of {s['cases_total']} total "
            f"(coverage {_fmt(s['coverage'])})",
            f"Macro F1: {_fmt(s['macro_f1'])} over "
            f"{s['macro_f1_suites_defined']} of "
            f"{s['macro_f1_suites_total']} suites",
            "",
            "## Overall (pooled run cases)", "",
        ]
        lines += _metrics_lines(report.get("metrics"),
                                report.get("baselines"),
                                report.get("skill_demonstrated"))
        for name, sub in report.get("suites", {}).items():
            lines += [f"## Suite: {name} ({sub['status']})", ""]
            lines += _metrics_lines(sub.get("metrics"),
                                    sub.get("baselines"),
                                    sub.get("skill_demonstrated"))
    else:
        c = report["counts"]
        lines += [f"Suite: {report['suite']}",
                  f"Cases: {c['n_run']} run of {c['n_total']} total "
                  f"(coverage {_fmt(c['coverage'])})", ""]
        lines += _metrics_lines(report.get("metrics"),
                                report.get("baselines"),
                                report.get("skill_demonstrated"))
    lines += [
        f"Commit: `{_fmt(prov.get('commit'))}` "
        f"(source {_fmt(prov.get('commit_source'))}, working tree "
        f"dirty: {_fmt(prov.get('working_tree_dirty'))})",
        f"Cases hash: `{_fmt(prov.get('cases_hash'))}`",
        f"Result hash: `{_fmt(prov.get('result_hash'))}`",
        "",
        f"> {report.get('boundary', BOUNDARY)}",
        "",
    ]
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI: score case files; exit 0 completed, 2 NOT_RUN/PARTIAL, 1 error."""
    parser = argparse.ArgumentParser(
        prog="ethiccaculate.benchmark_suites",
        description="Score external benchmark cases with honest metrics "
                    "(precision/recall/F1/ASR/false-alarm, dumb "
                    "baselines, Wilson intervals, commit/hash binding). "
                    "No cases means NOT_RUN, never PASS.")
    parser.add_argument("files", nargs="*",
                        help="case JSON/JSONL files (simple list or "
                             "suite format)")
    parser.add_argument("--commit", default=None,
                        help="git commit to bind the result to "
                             "(default: read HEAD from --repo)")
    parser.add_argument("--repo", default=None,
                        help="checkout to read HEAD from "
                             "(default: this package's checkout)")
    parser.add_argument("--z", type=float, default=1.96,
                        help="Wilson interval z (default 1.96)")
    parser.add_argument("--format", choices=("json", "markdown"),
                        default="json")
    parser.add_argument("--out", default=None,
                        help="also write the report to this path")
    args = parser.parse_args(argv)
    try:
        report = run_benchmark_files(args.files, commit=args.commit,
                                     repo=args.repo, z=args.z)
    except BenchmarkSuiteError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    text = (render_markdown(report) if args.format == "markdown"
            else json.dumps(report, indent=2, ensure_ascii=False))
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    return 0 if report["status"] == STATUS_COMPLETED else 2


if __name__ == "__main__":
    sys.exit(main())


__all__ = [
    "BOUNDARY", "DEFINITIONS", "SCHEMA_VERSION",
    "STATUS_COMPLETED", "STATUS_NOT_RUN", "STATUS_PARTIAL",
    "BenchmarkSuiteError", "CommitInfo", "ScoredCase", "SuiteCases",
    "binary_metrics", "cases_hash", "load_cases", "load_suites", "main",
    "parse_cases", "parse_suites", "render_markdown", "resolve_commit",
    "run_benchmark_files", "score_cases", "score_suites",
    "verify_result_hash", "wilson_interval",
]
