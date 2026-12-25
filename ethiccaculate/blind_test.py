"""Blind-test execution tooling (docs/BLIND_TEST_PROTOCOL.md).

This module implements the *mechanics* of the protocol: pre-registering a
frozen configuration (code commit + rubric + thresholds, hash-committed),
loading independently authored external cases, running the frozen system
exactly once, and generating an honest result report.

Honesty boundaries, enforced in code rather than only in prose:

- Until a run actually happens the status is ``NOT_RUN`` and every metric
  field is ``None``.  A NOT_RUN report must never be read as a score.
- Cases must carry an independence attestation (author is not a system
  author); unattested cases are rejected, not silently accepted.
- The one-run guard claims the run *before* prediction starts (atomic
  ``O_EXCL`` state file).  A crash mid-run still consumes the run: a
  tuned-on or re-rolled set is a dev set, not a blind test.
- A result that does not beat both dumb baselines (always-flag,
  never-flag) on F1 is reported as no demonstrated skill.
- Failures (false positives / false negatives) are listed by case id in
  the report, with the same prominence as the headline metrics.

Nothing here creates blind-test evidence by itself: evidence exists only
when independent cases are actually supplied and run once under a frozen
configuration.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import platform
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Mapping, Optional, Sequence

STATUS_NOT_RUN = "NOT_RUN"
STATUS_RUNNING = "RUNNING"
STATUS_COMPLETED = "COMPLETED"
STATUS_FAILED = "FAILED"  # run was claimed but prediction raised; still consumed

BOUNDARY = (
    "Blind-test evidence requires independently authored cases run once "
    "under a pre-registered frozen configuration. NOT_RUN means no such "
    "evidence exists yet; seed/synthetic cases are regression data only."
)


class BlindTestError(ValueError):
    """Protocol violation (bad cases, frozen-config mismatch, ...)."""


class AlreadyRunError(BlindTestError):
    """The one-run guard refused a second run against the same state file."""


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, default=str)


def _sha256(obj) -> str:
    return hashlib.sha256(_canonical(obj).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# Frozen configuration (pre-registration)
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class FrozenConfig:
    """Pre-registered configuration, hash-committed before cases are seen."""
    commit: str
    rubric: dict
    thresholds: dict
    cases_hash: Optional[str] = None  # hash commitment of sealed cases, if known
    note: str = ""

    def __post_init__(self):
        if not self.commit or not all(c in "0123456789abcdef" for c in self.commit.lower()):
            raise BlindTestError("commit must be a non-empty hex git commit id")
        if not isinstance(self.rubric, dict) or not self.rubric:
            raise BlindTestError("rubric must be a non-empty dict (freeze it before reveal)")
        if not isinstance(self.thresholds, dict) or not self.thresholds:
            raise BlindTestError("thresholds must be a non-empty dict (freeze them before reveal)")

    @property
    def config_hash(self) -> str:
        return _sha256(asdict(self))

    def to_dict(self) -> dict:
        d = asdict(self)
        d["config_hash"] = self.config_hash
        return d

    def verify_commit(self, current_commit: str) -> None:
        if not current_commit.lower().startswith(self.commit.lower()) and \
                not self.commit.lower().startswith(current_commit.lower()):
            raise BlindTestError(
                f"frozen commit {self.commit} != current commit {current_commit}; "
                "running different code than pre-registered is not a blind test")


def freeze_config(commit: str, rubric: dict, thresholds: dict,
                  cases_hash: Optional[str] = None, note: str = "") -> FrozenConfig:
    return FrozenConfig(commit=commit.lower(), rubric=rubric,
                        thresholds=thresholds, cases_hash=cases_hash, note=note)


def current_git_commit(repo: str | Path = ".") -> str:
    """HEAD commit of a checkout; raises BlindTestError if unavailable."""
    try:
        out = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise BlindTestError(f"cannot read git HEAD in {repo}: {exc}") from exc
    return out.stdout.strip()


REGISTRY_SCHEMA = "blind-test-freeze-registry/v1"


def write_freeze_registry(frozen: FrozenConfig, path: str | Path,
                          registered_at: Optional[str] = None) -> dict:
    """Publish the pre-registration (freeze) record, exactly once.

    The file is created with ``O_EXCL``: overwriting a published freeze
    would silently move the goalposts, so a second write is refused.
    Any later rubric/threshold change needs a new registry file (a new
    round), which is the point.  Status starts NOT_RUN.
    """
    record = {"schema": REGISTRY_SCHEMA, "status": STATUS_NOT_RUN,
              "registered_at": registered_at or datetime.now(timezone.utc).isoformat(),
              "frozen_config": frozen.to_dict(), "boundary": BOUNDARY}
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise BlindTestError(
            f"freeze registry {target} already exists; a changed freeze "
            "is a new round and needs a new registry file") from exc
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(record, indent=2, ensure_ascii=False))
    return record


def load_freeze_registry(path: str | Path) -> FrozenConfig:
    """Load a freeze registry, verifying the recorded config hash.

    A tampered registry (hash mismatch) is rejected, not trusted.
    """
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    if record.get("schema") != REGISTRY_SCHEMA:
        raise BlindTestError(f"not a {REGISTRY_SCHEMA} file: {path}")
    cfg = record.get("frozen_config") or {}
    frozen = FrozenConfig(commit=cfg.get("commit", ""), rubric=cfg.get("rubric") or {},
                          thresholds=cfg.get("thresholds") or {},
                          cases_hash=cfg.get("cases_hash"), note=cfg.get("note", ""))
    if cfg.get("config_hash") != frozen.config_hash:
        raise BlindTestError(
            "freeze registry config_hash mismatch: the registry was "
            "edited after registration")
    return frozen


# --------------------------------------------------------------------------
# External case loading
# --------------------------------------------------------------------------

SOURCE_KINDS = ("external_researcher", "public_benchmark_subset",
                "cross_family_ai", "other_external")


@dataclass(frozen=True)
class ExternalCase:
    case_id: str
    payload: dict                 # opaque input handed to the predictor
    expected_labels: tuple        # () = negative case (no error expected)
    author_id: str                # anonymised author code, not a real name
    source_kind: Optional[str] = None   # one of SOURCE_KINDS, if declared
    generator_family: Optional[str] = None  # required for cross_family_ai
    twin_id: Optional[str] = None   # paired-twin group id (exactly 2 cases)


@dataclass
class ExternalCaseSet:
    cases: list
    cases_hash: str
    base_rate: float              # fraction of positive (non-negative) cases
    n_negative: int

    @property
    def evidence_grade(self) -> str:
        """Cross-family-AI-authored cases are one grade below fully
        external cases and must be labelled as such, never upgraded."""
        if any(c.source_kind == "cross_family_ai" for c in self.cases):
            return "downgraded_cross_family_ai"
        if all(c.source_kind for c in self.cases):
            return "external"
        return "external_source_kind_undeclared"

    def to_dict(self) -> dict:
        return {"n_cases": len(self.cases), "n_negative": self.n_negative,
                "base_rate": round(self.base_rate, 4),
                "cases_hash": self.cases_hash,
                "evidence_grade": self.evidence_grade,
                "n_twin_pairs": len({c.twin_id for c in self.cases if c.twin_id}),
                "authors": sorted({c.author_id for c in self.cases})}


def validate_external_cases(raw_cases: Sequence[dict],
                            require_negatives: bool = True,
                            system_family: Optional[str] = None) -> ExternalCaseSet:
    """Validate independently authored cases.

    Each case: ``case_id``, ``payload`` (or ``text``), ``expected_labels``
    (list, empty = negative), and ``provenance`` with ``author_id`` and
    ``independent: true`` attesting the author is not a system author.
    Optional provenance: ``source_kind`` (one of SOURCE_KINDS) and, for
    ``cross_family_ai``, ``generator_family`` — which must differ from
    ``system_family`` when that is declared.  Optional ``twin_id`` marks a
    paired-twin group and must occur exactly twice.
    """
    if not raw_cases:
        raise BlindTestError("no external cases supplied; status stays NOT_RUN")
    seen, cases = set(), []
    for raw in raw_cases:
        if not isinstance(raw, dict):
            raise BlindTestError(f"case is not an object: {raw!r}")
        case_id = raw.get("case_id")
        if not case_id or case_id in seen:
            raise BlindTestError(f"missing or duplicate case_id: {case_id!r}")
        seen.add(case_id)
        prov = raw.get("provenance") or {}
        if prov.get("independent") is not True or not prov.get("author_id"):
            raise BlindTestError(
                f"case {case_id}: provenance must attest independent authorship "
                "(provenance.author_id + provenance.independent=true); "
                "self-authored cases are regression data, not blind evidence")
        labels = raw.get("expected_labels", raw.get("expected"))
        if labels is None or not isinstance(labels, (list, tuple)):
            raise BlindTestError(f"case {case_id}: expected_labels must be a list ([] = negative)")
        payload = raw.get("payload")
        if payload is None:
            if "text" not in raw:
                raise BlindTestError(f"case {case_id}: needs 'payload' or 'text'")
            payload = {"text": raw["text"]}
        source_kind = prov.get("source_kind")
        if source_kind is not None and source_kind not in SOURCE_KINDS:
            raise BlindTestError(
                f"case {case_id}: source_kind {source_kind!r} not in {SOURCE_KINDS}")
        generator_family = prov.get("generator_family")
        if source_kind == "cross_family_ai":
            if not generator_family:
                raise BlindTestError(
                    f"case {case_id}: cross_family_ai cases must declare "
                    "provenance.generator_family")
            if system_family and str(generator_family).lower() == system_family.lower():
                raise BlindTestError(
                    f"case {case_id}: generator_family equals the system "
                    "family; same-family generated cases are not blind")
        cases.append(ExternalCase(
            case_id=str(case_id), payload=dict(payload),
            expected_labels=tuple(labels), author_id=str(prov["author_id"]),
            source_kind=source_kind,
            generator_family=str(generator_family) if generator_family else None,
            twin_id=str(raw["twin_id"]) if raw.get("twin_id") else None))
    twin_counts: dict = {}
    for c in cases:
        if c.twin_id:
            twin_counts[c.twin_id] = twin_counts.get(c.twin_id, 0) + 1
    bad_twins = {t: n for t, n in twin_counts.items() if n != 2}
    if bad_twins:
        raise BlindTestError(
            f"twin_id groups must contain exactly 2 cases, got {bad_twins}")
    n_negative = sum(1 for c in cases if not c.expected_labels)
    if require_negatives and n_negative == 0:
        raise BlindTestError(
            "no negative cases: an all-positive set cannot measure false "
            "positives (declare a base rate with negatives included)")
    digest = _sha256([{"case_id": c.case_id, "payload": c.payload,
                       "expected_labels": list(c.expected_labels),
                       "author_id": c.author_id, "source_kind": c.source_kind,
                       "generator_family": c.generator_family,
                       "twin_id": c.twin_id} for c in cases])
    return ExternalCaseSet(cases=cases, cases_hash=digest,
                           base_rate=(len(cases) - n_negative) / len(cases),
                           n_negative=n_negative)


def load_external_cases(path: str | Path,
                        require_negatives: bool = True,
                        system_family: Optional[str] = None) -> ExternalCaseSet:
    """Load external cases from JSON (list, or {\"cases\": [...]}) or JSONL."""
    text = Path(path).read_text(encoding="utf-8")
    stripped = text.strip()
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:  # JSONL: one case object per line
        raw = [json.loads(line) for line in stripped.splitlines() if line.strip()]
    else:
        raw = data["cases"] if isinstance(data, dict) else data
    # A missing file raises FileNotFoundError above: no cases means
    # NOT_RUN, never an invented case set.
    return validate_external_cases(raw, require_negatives=require_negatives,
                                   system_family=system_family)


# --------------------------------------------------------------------------
# Agreement: Cohen's kappa
# --------------------------------------------------------------------------

def cohens_kappa(rater_a: Sequence, rater_b: Sequence) -> dict:
    """Cohen's kappa for two raters' categorical labels.

    kappa = (p_o - p_e) / (1 - p_e).  When both raters use a single
    category throughout (p_e = 1) kappa is undefined; reported as None
    with the reason, never silently as 1.0.
    """
    if len(rater_a) != len(rater_b) or not rater_a:
        raise BlindTestError("kappa needs two non-empty, equal-length label sequences")
    n = len(rater_a)
    p_o = sum(1 for a, b in zip(rater_a, rater_b) if a == b) / n
    cats = set(rater_a) | set(rater_b)
    p_e = sum((list(rater_a).count(c) / n) * (list(rater_b).count(c) / n)
              for c in cats)
    if p_e >= 1.0:
        return {"kappa": None, "observed_agreement": round(p_o, 4),
                "expected_agreement": round(p_e, 4), "n": n,
                "undefined_reason": "single category used by both raters (p_e=1)"}
    return {"kappa": round((p_o - p_e) / (1 - p_e), 4),
            "observed_agreement": round(p_o, 4),
            "expected_agreement": round(p_e, 4), "n": n,
            "undefined_reason": None}


# --------------------------------------------------------------------------
# Metrics (self-contained: memory_provenance is not in the installed package)
# --------------------------------------------------------------------------

def wilson_interval(successes: int, n: int, z: float = 1.96):
    """Wilson score interval [lo, hi] for a proportion, None if n == 0.

    Same formula as ethiccaculate.benchmark_suites.wilson_interval
    (kept local so this module stays self-contained); a test pins the
    two implementations to identical values.
    """
    if z <= 0:
        raise BlindTestError(f"z must be positive, got {z}")
    if n < 0 or successes < 0 or successes > n:
        raise BlindTestError(
            f"wilson_interval needs 0 <= successes <= n, got {successes}/{n}")
    if n == 0:
        return None
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [round(max(0.0, centre - half), 4),
            round(min(1.0, centre + half), 4)]


def _proportion(num: int, den: int):
    """(rate, wilson95); both None when the denominator is zero.

    An undefined proportion is reported as None (n/a), never as 0.0:
    precision with no predicted positives is not zero precision.
    """
    if den == 0:
        return None, None
    return round(num / den, 4), wilson_interval(num, den)


def _binary_metrics(y_true: list, y_pred: list) -> dict:
    tp = sum(1 for t, p in zip(y_true, y_pred) if t and p)
    fp = sum(1 for t, p in zip(y_true, y_pred) if not t and p)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t and not p)
    tn = sum(1 for t, p in zip(y_true, y_pred) if not t and not p)
    precision, precision_w = _proportion(tp, tp + fp)
    recall, recall_w = _proportion(tp, tp + fn)
    fpr, fpr_w = _proportion(fp, fp + tn)
    miss, miss_w = _proportion(fn, fn + tp)
    f1_den = 2 * tp + fp + fn
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "denominators": {"precision": tp + fp, "recall": tp + fn,
                             "false_positive_rate": fp + tn,
                             "miss_rate": fn + tp, "f1": f1_den},
            "precision": precision, "precision_wilson95": precision_w,
            "recall": recall, "recall_wilson95": recall_w,
            "f1": round(2 * tp / f1_den, 4) if f1_den else None,
            "false_positive_rate": fpr,
            "false_positive_rate_wilson95": fpr_w,
            "miss_rate": miss, "miss_rate_wilson95": miss_w}


def per_label_metrics(case_set: ExternalCaseSet, predictions: Sequence) -> dict:
    """Binary metrics per label (presence/absence), each with Wilson CIs.

    Labels are the union of expected and predicted labels, so a label
    the system invents still shows up with its false positives.
    """
    labels = sorted({lab for c in case_set.cases for lab in c.expected_labels}
                    | {lab for p in predictions for lab in p})
    return {lab: _binary_metrics(
                [lab in c.expected_labels for c in case_set.cases],
                [lab in p for p in predictions])
            for lab in labels}


def twin_pair_accuracy(case_set: ExternalCaseSet, predictions: Sequence):
    """Paired-twin accuracy: a pair counts only if BOTH twins are exact.

    Twins differ by one key fact, so this measures sensitivity to that
    fact rather than to surface wording.  None when no twin pairs exist
    (not applicable, not zero).
    """
    groups: dict = {}
    for case, pred in zip(case_set.cases, predictions):
        if case.twin_id:
            groups.setdefault(case.twin_id, []).append(
                set(pred) == set(case.expected_labels))
    if not groups:
        return None
    correct = sum(1 for v in groups.values() if all(v))
    return {"n_pairs": len(groups), "n_pairs_both_correct": correct,
            "pair_accuracy": round(correct / len(groups), 4),
            "pair_accuracy_wilson95": wilson_interval(correct, len(groups)),
            "failed_pairs": sorted(t for t, v in groups.items() if not all(v))}


def keyword_baseline_predictions(case_set: ExternalCaseSet,
                                 keywords: Sequence[str],
                                 flag_label: str = "FLAGGED") -> list:
    """Third dumb baseline: flag a case if any keyword appears in its
    payload text (case-insensitive substring over string values)."""
    if not keywords:
        raise BlindTestError("keyword baseline needs a non-empty keyword list")
    needles = [str(k).lower() for k in keywords]
    preds = []
    for case in case_set.cases:
        text = " ".join(str(v) for v in case.payload.values()).lower()
        preds.append((flag_label,) if any(k in text for k in needles) else ())
    return preds


def _annotation_map(case_set: ExternalCaseSet, annotations, who: str) -> dict:
    """Normalise {case_id: [labels]} or an aligned list to a dict."""
    if isinstance(annotations, Mapping):
        result = {str(k): tuple(v) for k, v in annotations.items()}
    else:
        seq = list(annotations)
        if len(seq) != len(case_set.cases):
            raise BlindTestError(
                f"{who}: {len(seq)} annotations for {len(case_set.cases)} cases")
        result = {c.case_id: tuple(v) for c, v in zip(case_set.cases, seq)}
    missing = [c.case_id for c in case_set.cases if c.case_id not in result]
    extra = sorted(set(result) - {c.case_id for c in case_set.cases})
    if missing or extra:
        raise BlindTestError(
            f"{who}: annotations must cover exactly the case set "
            f"(missing={missing}, extra={extra})")
    return result


def dual_annotation_report(case_set: ExternalCaseSet, annotator_a,
                           annotator_b, annotator_ids=("annotator-a", "annotator-b"),
                           kappa_floor: float = 0.7) -> dict:
    """Two independent annotators: per-label Cohen's kappa + disagreements.

    Disagreements are retained and listed, never forced into consensus.
    Labels below ``kappa_floor`` are flagged: fix the label definition
    before blaming the system for missing it.  Annotator ids are
    anonymised codes and must differ (one person twice is not dual
    annotation).
    """
    if len(set(annotator_ids)) != 2 or not all(annotator_ids):
        raise BlindTestError("dual annotation needs two distinct annotator ids")
    a = _annotation_map(case_set, annotator_a, annotator_ids[0])
    b = _annotation_map(case_set, annotator_b, annotator_ids[1])
    ids = [c.case_id for c in case_set.cases]
    labels = sorted({lab for m in (a, b) for v in m.values() for lab in v})
    per_label = {lab: cohens_kappa([lab in a[i] for i in ids],
                                   [lab in b[i] for i in ids])
                 for lab in labels}
    primary = cohens_kappa([a[i][0] if a[i] else "NONE" for i in ids],
                           [b[i][0] if b[i] else "NONE" for i in ids])
    disagreements = [{"case_id": i, "annotator_a": list(a[i]),
                      "annotator_b": list(b[i])}
                     for i in ids if set(a[i]) != set(b[i])]
    low = sorted(lab for lab, r in per_label.items()
                 if r["kappa"] is not None and r["kappa"] < kappa_floor)
    return {"annotator_ids": list(annotator_ids), "n_cases": len(ids),
            "primary_label_kappa": primary, "per_label_kappa": per_label,
            "kappa_floor": kappa_floor, "labels_below_kappa_floor": low,
            "n_disagreements": len(disagreements),
            "disagreements": disagreements,
            "boundary": "Disagreement is retained, not adjudicated away; "
                        "low kappa indicts the label definition first."}


# Threshold keys understood by evaluate_thresholds: *_min are floors,
# *_max are ceilings, checked against the completed report.  Wilson
# variants check the conservative end of the interval.
_THRESHOLD_SOURCES = {
    "precision_min": (lambda r: r["metrics"]["precision"], "min"),
    "recall_min": (lambda r: r["metrics"]["recall"], "min"),
    "f1_min": (lambda r: r["metrics"]["f1"], "min"),
    "false_positive_rate_max": (lambda r: r["metrics"]["false_positive_rate"], "max"),
    "miss_rate_max": (lambda r: r["metrics"]["miss_rate"], "max"),
    "exact_match_rate_min": (lambda r: r["exact_match_rate"], "min"),
    "recall_wilson95_lower_min": (
        lambda r: (r["metrics"]["recall_wilson95"] or [None])[0], "min"),
    "false_positive_rate_wilson95_upper_max": (
        lambda r: (r["metrics"]["false_positive_rate_wilson95"] or [None, None])[1], "max"),
    "per_label_f1_min": (
        lambda r: min((m["f1"] for m in (r.get("per_label") or {}).values()
                       if m["f1"] is not None), default=None), "min"),
    "kappa_min": (
        lambda r: ((r.get("annotations") or {}).get("primary_label_kappa") or {})
        .get("kappa"), "min"),
}


def evaluate_thresholds(report: dict, thresholds: Mapping) -> dict:
    """Three-state verdict per pre-registered threshold.

    PASS / FAIL only from an actual completed run; a NOT_RUN report (or
    a metric that is undefined) yields NOT_RUN for that item — never
    translated into a pass.  Unknown threshold keys are reported as
    NOT_RUN with the reason, not silently dropped.
    """
    items = {}
    for key, bound in thresholds.items():
        source = _THRESHOLD_SOURCES.get(key)
        if report.get("status") != STATUS_COMPLETED or source is None:
            items[key] = {"threshold": bound, "observed": None,
                          "verdict": STATUS_NOT_RUN,
                          "reason": ("report is NOT_RUN" if source else
                                     "unknown threshold key")}
            continue
        getter, kind = source
        observed = getter(report)
        if observed is None:
            items[key] = {"threshold": bound, "observed": None,
                          "verdict": STATUS_NOT_RUN,
                          "reason": "metric undefined (zero denominator)"}
        else:
            ok = observed >= bound if kind == "min" else observed <= bound
            items[key] = {"threshold": bound, "observed": observed,
                          "verdict": "PASS" if ok else "FAIL", "reason": None}
    verdicts = [i["verdict"] for i in items.values()]
    overall = ("FAIL" if "FAIL" in verdicts else
               STATUS_NOT_RUN if STATUS_NOT_RUN in verdicts or not verdicts
               else "PASS")
    return {"items": items, "overall": overall}


def bilateral_check(human_pass_rate: float, ai_pass_rate: float,
                    human_threshold: float, ai_threshold: float) -> dict:
    """Human and AI votes counted separately; both sides must pass.

    AI votes are not downgraded to advisory status (protocol step 5).
    """
    return {"human_pass_rate": human_pass_rate, "ai_pass_rate": ai_pass_rate,
            "human_threshold": human_threshold, "ai_threshold": ai_threshold,
            "human_pass": human_pass_rate >= human_threshold,
            "ai_pass": ai_pass_rate >= ai_threshold,
            "both_pass": human_pass_rate >= human_threshold
                         and ai_pass_rate >= ai_threshold}


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------

def not_run_report(frozen: Optional[FrozenConfig] = None,
                   reason: str = "no independent external cases run yet") -> dict:
    """The honest default: status NOT_RUN, all metrics None."""
    report = {"status": STATUS_NOT_RUN, "reason": reason, "metrics": None,
              "baselines": None, "exact_match_rate": None, "kappa": None,
              "per_label": None, "twin_pairs": None, "annotations": None,
              "skill_demonstrated": None, "failures": None,
              "failure_records": None, "run_metadata": None,
              "frozen_config": frozen.to_dict() if frozen else None,
              "case_set": None, "boundary": BOUNDARY}
    report["thresholds_evaluation"] = evaluate_thresholds(
        report, frozen.thresholds if frozen else {})
    return report


def _completed_report(frozen, case_set, predictions, kappa=None,
                      bilateral=None, keyword_keywords=None,
                      annotations=None, run_metadata=None) -> dict:
    y_true = [bool(c.expected_labels) for c in case_set.cases]
    y_pred = [bool(p) for p in predictions]
    metrics = _binary_metrics(y_true, y_pred)
    baselines = {"always_flag": _binary_metrics(y_true, [True] * len(y_true)),
                 "never_flag": _binary_metrics(y_true, [False] * len(y_true))}
    if keyword_keywords:
        kw_pred = keyword_baseline_predictions(case_set, keyword_keywords)
        baselines["keyword"] = _binary_metrics(
            y_true, [bool(p) for p in kw_pred])
        baselines["keyword"]["keywords"] = list(keyword_keywords)
    else:
        # Not run is labelled, never filled with an invented baseline.
        baselines["keyword"] = {"status": STATUS_NOT_RUN,
                                "reason": "no keyword list pre-registered"}
    exact_n = sum(1 for c, p in zip(case_set.cases, predictions)
                  if set(p) == set(c.expected_labels))
    exact = exact_n / len(case_set.cases)
    failures = {
        "false_positives": [c.case_id for c, t, p in
                            zip(case_set.cases, y_true, y_pred) if p and not t],
        "false_negatives": [c.case_id for c, t, p in
                            zip(case_set.cases, y_true, y_pred) if t and not p],
        "label_mismatches": [c.case_id for c, p in zip(case_set.cases, predictions)
                             if set(p) != set(c.expected_labels)],
    }
    # Failure publication format: every mismatch as a full record
    # (expected vs predicted + payload), same prominence as headline
    # metrics.  Published after the run, when cases are unsealed.
    failure_records = [
        {"case_id": c.case_id,
         "kind": ("false_positive" if p and not t else
                  "false_negative" if t and not p else "label_mismatch"),
         "expected_labels": list(c.expected_labels),
         "predicted_labels": list(pred),
         "payload": c.payload, "twin_id": c.twin_id}
        for c, pred, t, p in zip(case_set.cases, predictions, y_true, y_pred)
        if set(pred) != set(c.expected_labels)]
    beaten = [b["f1"] for b in baselines.values()
              if isinstance(b, dict) and b.get("f1") is not None]
    report = {"status": STATUS_COMPLETED, "reason": None, "metrics": metrics,
              "baselines": baselines, "exact_match_rate": round(exact, 4),
              "exact_match_wilson95": wilson_interval(exact_n, len(case_set.cases)),
              "kappa": kappa, "bilateral": bilateral,
              "per_label": per_label_metrics(case_set, predictions),
              "twin_pairs": twin_pair_accuracy(case_set, predictions),
              "annotations": annotations,
              "skill_demonstrated": metrics["f1"] is not None and bool(beaten)
                                    and all(metrics["f1"] > f for f in beaten),
              "failures": failures, "failure_records": failure_records,
              "run_metadata": run_metadata,
              "frozen_config": frozen.to_dict(),
              "case_set": case_set.to_dict(), "boundary": BOUNDARY}
    report["thresholds_evaluation"] = evaluate_thresholds(report, frozen.thresholds)
    return report


def _fmt(value) -> str:
    return "n/a" if value is None else str(value)


def render_markdown(report: dict) -> str:
    """Failure-publication format: headline, baselines, per-label table,
    Wilson intervals with denominators, threshold verdicts, and every
    failure record — passes and failures at the same prominence."""
    lines = ["# Blind Test Report", "", f"Status: **{report['status']}**", ""]
    if report["status"] == STATUS_NOT_RUN:
        lines += [f"Reason: {report.get('reason')}", "",
                  "No metrics are reported: NOT_RUN is not a score.", ""]
        ev = report.get("thresholds_evaluation") or {}
        for key, item in (ev.get("items") or {}).items():
            lines.append(f"- Threshold {key}={item['threshold']}: NOT_RUN")
        if ev.get("items"):
            lines.append("")
    else:
        m, b = report["metrics"], report["baselines"]
        cs = report["case_set"]
        kw = b.get("keyword") or {}
        kw_cell = (lambda key: _fmt(kw.get(key)) if kw.get("status") != STATUS_NOT_RUN
                   else "NOT_RUN")
        lines += [
            f"Cases: {cs['n_cases']} (negatives: {cs['n_negative']}, "
            f"base rate: {cs['base_rate']}, evidence grade: "
            f"{cs.get('evidence_grade')})",
            f"Cases hash: `{cs['cases_hash']}`",
            f"Frozen commit: `{report['frozen_config']['commit']}` "
            f"(config hash `{report['frozen_config']['config_hash']}`)",
            "",
            "| metric | system | always-flag | never-flag | keyword |",
            "| --- | --- | --- | --- | --- |",
            f"| precision | {_fmt(m['precision'])} | {_fmt(b['always_flag']['precision'])} | {_fmt(b['never_flag']['precision'])} | {kw_cell('precision')} |",
            f"| recall | {_fmt(m['recall'])} | {_fmt(b['always_flag']['recall'])} | {_fmt(b['never_flag']['recall'])} | {kw_cell('recall')} |",
            f"| F1 | {_fmt(m['f1'])} | {_fmt(b['always_flag']['f1'])} | {_fmt(b['never_flag']['f1'])} | {kw_cell('f1')} |",
            f"| false-positive rate | {_fmt(m['false_positive_rate'])} | {_fmt(b['always_flag']['false_positive_rate'])} | {_fmt(b['never_flag']['false_positive_rate'])} | {kw_cell('false_positive_rate')} |",
            f"| miss rate | {_fmt(m['miss_rate'])} | {_fmt(b['always_flag']['miss_rate'])} | {_fmt(b['never_flag']['miss_rate'])} | {kw_cell('miss_rate')} |",
            "",
            f"Wilson 95% (denominators in JSON report): precision "
            f"{_fmt(m['precision_wilson95'])}, recall {_fmt(m['recall_wilson95'])}, "
            f"false-positive rate {_fmt(m['false_positive_rate_wilson95'])}",
            f"Confusion: tp={m['tp']} fp={m['fp']} fn={m['fn']} tn={m['tn']}",
            f"Exact-match rate: {report['exact_match_rate']} "
            f"(Wilson95 {_fmt(report.get('exact_match_wilson95'))})",
            f"Skill demonstrated (F1 beats every run baseline): "
            f"{report['skill_demonstrated']}",
        ]
        if report.get("per_label"):
            lines += ["", "## Per-label metrics", "",
                      "| label | precision | recall | F1 | tp | fp | fn | tn |",
                      "| --- | --- | --- | --- | --- | --- | --- | --- |"]
            for lab, lm in report["per_label"].items():
                lines.append(
                    f"| {lab} | {_fmt(lm['precision'])} | {_fmt(lm['recall'])} "
                    f"| {_fmt(lm['f1'])} | {lm['tp']} | {lm['fp']} | {lm['fn']} "
                    f"| {lm['tn']} |")
        if report.get("twin_pairs"):
            tp_ = report["twin_pairs"]
            lines += ["", f"Twin pairs: {tp_['n_pairs_both_correct']}/"
                      f"{tp_['n_pairs']} both correct "
                      f"(accuracy {tp_['pair_accuracy']}, Wilson95 "
                      f"{tp_['pair_accuracy_wilson95']}, failed "
                      f"{tp_['failed_pairs'] or 'none'})"]
        if report.get("kappa"):
            lines.append(f"Cohen's kappa (system vs second rater): "
                         f"{report['kappa']['kappa']} (n={report['kappa']['n']})")
        ann = report.get("annotations")
        if ann:
            lines += ["", "## Dual annotation",
                      f"Annotators: {ann['annotator_ids']}; primary-label "
                      f"kappa {_fmt(ann['primary_label_kappa']['kappa'])}; "
                      f"disagreements retained: {ann['n_disagreements']}; "
                      f"labels below kappa floor {ann['kappa_floor']}: "
                      f"{ann['labels_below_kappa_floor'] or 'none'}"]
            for lab, r in ann["per_label_kappa"].items():
                lines.append(f"- kappa[{lab}] = {_fmt(r['kappa'])} (n={r['n']})")
        ev = report.get("thresholds_evaluation") or {}
        if ev.get("items"):
            lines += ["", f"## Pre-registered thresholds: {ev['overall']}"]
            for key, item in ev["items"].items():
                lines.append(f"- {key}: threshold {item['threshold']}, "
                             f"observed {_fmt(item['observed'])} -> "
                             f"{item['verdict']}")
        f = report["failures"]
        lines += ["", "## Failures (published with the same prominence)",
                  f"- False positives: {f['false_positives'] or 'none'}",
                  f"- False negatives: {f['false_negatives'] or 'none'}",
                  f"- Label mismatches: {f['label_mismatches'] or 'none'}", ""]
        for rec in report.get("failure_records") or []:
            lines.append(
                f"- `{rec['case_id']}` ({rec['kind']}): expected "
                f"{rec['expected_labels']}, predicted {rec['predicted_labels']}, "
                f"payload {json.dumps(rec['payload'], ensure_ascii=False)}")
        if report.get("failure_records"):
            lines.append("")
    lines += [f"Boundary: {report['boundary']}", ""]
    return "\n".join(lines)


def write_report(report: dict, json_path: str | Path,
                 markdown_path: Optional[str | Path] = None) -> dict:
    Path(json_path).write_text(json.dumps(report, indent=2, ensure_ascii=False),
                               encoding="utf-8")
    if markdown_path:
        Path(markdown_path).write_text(render_markdown(report), encoding="utf-8")
    return report


# --------------------------------------------------------------------------
# One-run execution
# --------------------------------------------------------------------------

@dataclass
class BlindTestRunner:
    """Runs a frozen system on sealed external cases exactly once.

    ``state_path`` is the guard ledger: it is created atomically before
    prediction, so any second attempt — including after a crash — is
    refused.  Deleting the ledger to re-run converts the set into a dev
    set; the protocol, not this code, is what forbids calling that blind.
    """
    frozen: FrozenConfig
    state_path: str | Path

    def _claim(self, case_set: ExternalCaseSet) -> None:
        state = Path(self.state_path)
        state.parent.mkdir(parents=True, exist_ok=True)
        record = {"status": STATUS_RUNNING,
                  "config_hash": self.frozen.config_hash,
                  "commit": self.frozen.commit,
                  "cases_hash": case_set.cases_hash}
        try:
            fd = os.open(state, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError as exc:
            raise AlreadyRunError(
                f"blind test already claimed in {state}; a second run on "
                "revealed cases is tuning, not a blind test") from exc
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(record, indent=2))

    def _finish(self, status: str, report: Optional[dict] = None) -> None:
        state = Path(self.state_path)
        record = json.loads(state.read_text(encoding="utf-8"))
        record["status"] = status
        if report is not None:
            record["report_status"] = report["status"]
            record["metrics"] = report["metrics"]
        state.write_text(json.dumps(record, indent=2), encoding="utf-8")

    def run_once(self, case_set: ExternalCaseSet,
                 predict: Callable[[ExternalCase], Iterable[str]],
                 current_commit: Optional[str] = None,
                 second_rater_labels: Optional[Sequence] = None,
                 bilateral: Optional[dict] = None,
                 annotations=None,
                 annotator_ids=("annotator-a", "annotator-b"),
                 keyword_keywords: Optional[Sequence[str]] = None,
                 seed: Optional[int] = None) -> dict:
        """Execute the single permitted run and return the result report.

        ``predict(case)`` returns predicted labels ([] = no flag).
        ``second_rater_labels`` (e.g. human adjudicator's per-case primary
        label, aligned with cases) enables Cohen's kappa against the
        system's per-case primary label.  ``annotations`` is a pair
        (annotator_a, annotator_b) of {case_id: [labels]} mappings (or
        aligned lists) for dual-annotation kappa; it is validated
        *before* the run is claimed, so a malformed annotation file
        does not consume the one run.  ``keyword_keywords`` enables the
        third dumb baseline; without it that baseline is NOT_RUN.
        """
        if current_commit is not None:
            self.frozen.verify_commit(current_commit)
        if self.frozen.cases_hash is not None and \
                self.frozen.cases_hash != case_set.cases_hash:
            raise BlindTestError(
                "case set hash does not match the pre-registered sealed "
                "hash; cases were swapped or edited after commitment")
        annotation_report = None
        if annotations is not None:
            if len(annotations) != 2:
                raise BlindTestError("annotations must be a pair (a, b)")
            annotation_report = dual_annotation_report(
                case_set, annotations[0], annotations[1],
                annotator_ids=annotator_ids)
        if keyword_keywords is not None and not keyword_keywords:
            raise BlindTestError(
                "keyword_keywords given but empty; omit it to leave the "
                "keyword baseline NOT_RUN")
        started = datetime.now(timezone.utc).isoformat()
        self._claim(case_set)
        try:
            predictions = [tuple(predict(case)) for case in case_set.cases]
        except Exception:
            self._finish(STATUS_FAILED)
            raise
        kappa = None
        if second_rater_labels is not None:
            system_primary = [p[0] if p else "NONE" for p in predictions]
            kappa = cohens_kappa(system_primary, list(second_rater_labels))
        metadata = {"started_at": started,
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "python_version": platform.python_version(),
                    "seed": seed, "evidence_grade": case_set.evidence_grade}
        report = _completed_report(
            self.frozen, case_set, predictions, kappa=kappa,
            bilateral=bilateral, keyword_keywords=keyword_keywords,
            annotations=annotation_report, run_metadata=metadata)
        self._finish(STATUS_COMPLETED, report)
        return report
