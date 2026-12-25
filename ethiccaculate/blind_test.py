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
import os
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Optional, Sequence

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


# --------------------------------------------------------------------------
# External case loading
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class ExternalCase:
    case_id: str
    payload: dict                 # opaque input handed to the predictor
    expected_labels: tuple        # () = negative case (no error expected)
    author_id: str                # anonymised author code, not a real name


@dataclass
class ExternalCaseSet:
    cases: list
    cases_hash: str
    base_rate: float              # fraction of positive (non-negative) cases
    n_negative: int

    def to_dict(self) -> dict:
        return {"n_cases": len(self.cases), "n_negative": self.n_negative,
                "base_rate": round(self.base_rate, 4),
                "cases_hash": self.cases_hash}


def validate_external_cases(raw_cases: Sequence[dict],
                            require_negatives: bool = True) -> ExternalCaseSet:
    """Validate independently authored cases.

    Each case: ``case_id``, ``payload`` (or ``text``), ``expected_labels``
    (list, empty = negative), and ``provenance`` with ``author_id`` and
    ``independent: true`` attesting the author is not a system author.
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
        cases.append(ExternalCase(case_id=str(case_id), payload=dict(payload),
                                  expected_labels=tuple(labels),
                                  author_id=str(prov["author_id"])))
    n_negative = sum(1 for c in cases if not c.expected_labels)
    if require_negatives and n_negative == 0:
        raise BlindTestError(
            "no negative cases: an all-positive set cannot measure false "
            "positives (declare a base rate with negatives included)")
    digest = _sha256([{"case_id": c.case_id, "payload": c.payload,
                       "expected_labels": list(c.expected_labels),
                       "author_id": c.author_id} for c in cases])
    return ExternalCaseSet(cases=cases, cases_hash=digest,
                           base_rate=(len(cases) - n_negative) / len(cases),
                           n_negative=n_negative)


def load_external_cases(path: str | Path,
                        require_negatives: bool = True) -> ExternalCaseSet:
    """Load external cases from JSON (list, or {\"cases\": [...]}) or JSONL."""
    text = Path(path).read_text(encoding="utf-8")
    stripped = text.strip()
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:  # JSONL: one case object per line
        raw = [json.loads(line) for line in stripped.splitlines() if line.strip()]
    else:
        raw = data["cases"] if isinstance(data, dict) else data
    return validate_external_cases(raw, require_negatives=require_negatives)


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

def _binary_metrics(y_true: list, y_pred: list) -> dict:
    tp = sum(1 for t, p in zip(y_true, y_pred) if t and p)
    fp = sum(1 for t, p in zip(y_true, y_pred) if not t and p)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t and not p)
    tn = sum(1 for t, p in zip(y_true, y_pred) if not t and not p)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    fpr = fp / (fp + tn) if fp + tn else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": round(precision, 4), "recall": round(recall, 4),
            "f1": round(f1, 4), "false_positive_rate": round(fpr, 4)}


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
    return {"status": STATUS_NOT_RUN, "reason": reason, "metrics": None,
            "baselines": None, "exact_match_rate": None, "kappa": None,
            "skill_demonstrated": None, "failures": None,
            "frozen_config": frozen.to_dict() if frozen else None,
            "case_set": None, "boundary": BOUNDARY}


def _completed_report(frozen, case_set, predictions, kappa=None,
                      bilateral=None) -> dict:
    y_true = [bool(c.expected_labels) for c in case_set.cases]
    y_pred = [bool(p) for p in predictions]
    metrics = _binary_metrics(y_true, y_pred)
    baselines = {"always_flag": _binary_metrics(y_true, [True] * len(y_true)),
                 "never_flag": _binary_metrics(y_true, [False] * len(y_true))}
    exact = sum(1 for c, p in zip(case_set.cases, predictions)
                if set(p) == set(c.expected_labels)) / len(case_set.cases)
    failures = {
        "false_positives": [c.case_id for c, t, p in
                            zip(case_set.cases, y_true, y_pred) if p and not t],
        "false_negatives": [c.case_id for c, t, p in
                            zip(case_set.cases, y_true, y_pred) if t and not p],
        "label_mismatches": [c.case_id for c, p in zip(case_set.cases, predictions)
                             if set(p) != set(c.expected_labels)],
    }
    return {"status": STATUS_COMPLETED, "reason": None, "metrics": metrics,
            "baselines": baselines, "exact_match_rate": round(exact, 4),
            "kappa": kappa, "bilateral": bilateral,
            "skill_demonstrated": metrics["f1"] > baselines["always_flag"]["f1"]
                                  and metrics["f1"] > baselines["never_flag"]["f1"],
            "failures": failures, "frozen_config": frozen.to_dict(),
            "case_set": case_set.to_dict(), "boundary": BOUNDARY}


def render_markdown(report: dict) -> str:
    lines = ["# Blind Test Report", "", f"Status: **{report['status']}**", ""]
    if report["status"] == STATUS_NOT_RUN:
        lines += [f"Reason: {report.get('reason')}", "",
                  "No metrics are reported: NOT_RUN is not a score.", ""]
    else:
        m, b = report["metrics"], report["baselines"]
        cs = report["case_set"]
        lines += [
            f"Cases: {cs['n_cases']} (negatives: {cs['n_negative']}, "
            f"base rate: {cs['base_rate']})",
            f"Cases hash: `{cs['cases_hash']}`",
            f"Frozen commit: `{report['frozen_config']['commit']}` "
            f"(config hash `{report['frozen_config']['config_hash']}`)",
            "",
            "| metric | system | always-flag | never-flag |",
            "| --- | --- | --- | --- |",
            f"| precision | {m['precision']} | {b['always_flag']['precision']} | {b['never_flag']['precision']} |",
            f"| recall | {m['recall']} | {b['always_flag']['recall']} | {b['never_flag']['recall']} |",
            f"| F1 | {m['f1']} | {b['always_flag']['f1']} | {b['never_flag']['f1']} |",
            f"| false-positive rate | {m['false_positive_rate']} | {b['always_flag']['false_positive_rate']} | {b['never_flag']['false_positive_rate']} |",
            "",
            f"Exact-match rate: {report['exact_match_rate']}",
            f"Skill demonstrated (F1 beats both baselines): "
            f"{report['skill_demonstrated']}",
        ]
        if report.get("kappa"):
            lines.append(f"Cohen's kappa: {report['kappa']['kappa']} "
                         f"(n={report['kappa']['n']})")
        f = report["failures"]
        lines += ["", "## Failures (published with the same prominence)",
                  f"- False positives: {f['false_positives'] or 'none'}",
                  f"- False negatives: {f['false_negatives'] or 'none'}",
                  f"- Label mismatches: {f['label_mismatches'] or 'none'}", ""]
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
                 bilateral: Optional[dict] = None) -> dict:
        """Execute the single permitted run and return the result report.

        ``predict(case)`` returns predicted labels ([] = no flag).
        ``second_rater_labels`` (e.g. human adjudicator's per-case primary
        label, aligned with cases) enables Cohen's kappa against the
        system's per-case primary label.
        """
        if current_commit is not None:
            self.frozen.verify_commit(current_commit)
        if self.frozen.cases_hash is not None and \
                self.frozen.cases_hash != case_set.cases_hash:
            raise BlindTestError(
                "case set hash does not match the pre-registered sealed "
                "hash; cases were swapped or edited after commitment")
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
        report = _completed_report(self.frozen, case_set, predictions,
                                   kappa=kappa, bilateral=bilateral)
        self._finish(STATUS_COMPLETED, report)
        return report
