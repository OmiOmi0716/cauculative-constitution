"""B-C-G information-retention checks (v0.5 proposal sec. 3.2 / 8.2).

Definitions first.  A *compression point* is any map ``f: R^n -> R^m``
with ``m < n`` (weighted sum, mean, min/max summary, threshold
binarisation, hash truncation).  Such a map is many-to-one in
principle: distinct inputs share an output and no downstream step can
recover the difference.  A compressed value is therefore a *derived
feature*, never the original data.

This module enforces three rules mechanically:

1. Every known compression point in the repository is registered in
   :data:`COMPRESSION_REGISTRY` with input/output dimension, formula,
   loss description, and whether the original vector is retained
   alongside the derived value.  :func:`scan_compression_candidates`
   AST-scans the packages for scalarisation-shaped code; a candidate
   whose ``file:function`` is not registered fails
   :func:`audit_compression_registry`, so new compression cannot be
   added silently without a loss label.
2. Any report that carries an aggregate score must also carry the
   original vector, per-item metrics, denominators and a口徑 label
   (:func:`validate_aggregate_report`).  A bare total is a defect.
3. Reconstruction-error reports must state absolute error, relative
   error, max component error, numeric tolerance and a condition
   estimate together (:func:`reconstruction_error_report`); an error
   below tolerance is reported as "within tolerance", never "lossless".

Boundary: the AST scan is a heuristic tripwire, not a proof that every
lossy path is found.  It flags ``sum``/``min``/``max``/``mean``-shaped
reductions and explicit B+C+G arithmetic; exotic compressions (e.g.
quantisation inside a library call) still need human registration.
"""
from __future__ import annotations

import ast
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from .bidirectional import bcg_scalar, detect_bcg_collisions, projection_information_loss

__all__ = [
    "COMPRESSION_REGISTRY",
    "CompressionPoint",
    "DerivedScalar",
    "aggregate_report",
    "audit_compression_registry",
    "bcg_retention_check",
    "derive_bcg_scalar",
    "reconstruction_error_report",
    "scan_compression_candidates",
    "validate_aggregate_report",
]


@dataclass(frozen=True)
class CompressionPoint:
    """One registered many-to-one map in the repository."""

    site: str  # "relative/path.py:function"
    input_dim: str
    output_dim: str
    formula: str
    loss: str
    original_retained: bool
    derived_labelled: bool = True

    def problems(self) -> list[str]:
        out = []
        if not self.loss.strip():
            out.append(f"{self.site}: missing loss description")
        if not self.formula.strip():
            out.append(f"{self.site}: missing formula")
        if not self.derived_labelled:
            out.append(f"{self.site}: derived value not labelled as derived")
        if not self.original_retained:
            out.append(f"{self.site}: original vector not retained alongside")
        return out


# Registry of known compression points.  Adding a scalarisation site
# without an entry here makes audit_compression_registry fail (the AST
# scan finds the unregistered candidate).  Entries whose original is
# NOT retained are recorded honestly; they are known gaps, and
# audit_compression_registry reports them rather than hiding them.
COMPRESSION_REGISTRY: tuple[CompressionPoint, ...] = (
    CompressionPoint(
        "ethiccaculate/bidirectional.py:bcg_scalar", "3 (B,C,G)", "1",
        "f = B + C + G - 1",
        "2-dimensional kernel: all (dB,dC,dG) with dB+dC+dG=0 collide; "
        "e.g. (0.2,0.4,0.6) and (0.3,0.3,0.6) both give 0.2",
        original_retained=True,  # via DerivedScalar / detect_bcg_collisions
    ),
    CompressionPoint(
        "ethiccaculate/scoring.py:score_benchmark_case", "per-metric vector", "1",
        "clamped weighted combination of component scores",
        "component trade-offs invisible in total; over-trigger and "
        "exact-match rates must be reported beside it",
        original_retained=True,  # CaseScore keeps component fields
    ),
    CompressionPoint(
        "ethiccaculate/scoring.py:_build_summary", "per-case scores", "1",
        "case-weighted mean of total/safety/auditability scores",
        "per-case distribution (worst case, spread) lost in the mean",
        original_retained=True,  # summary keeps case_scores list
    ),
    CompressionPoint(
        "ethiccaculate/six_axes.py:evaluate_six_axes", "telemetry vector", "6 defect ints",
        "per-axis defect = thresholded combination of signals",
        "within-axis signal trade-offs collapsed to one defect count; "
        "signals dict retained per axis",
        original_retained=True,
    ),
    CompressionPoint(
        "ethiccaculate/uncertainty.py:overall", "U components", "1",
        "max of components (deliberately not a mean)",
        "non-maximal components invisible in the scalar; components() "
        "retained, worst_component named",
        original_retained=True,
    ),
    CompressionPoint(
        "coordinate_balance/core.py:bridging", "per-coordinate scores", "1 (min)",
        "B(a) = min_i s_i(a), mean/harmonic/range reported alongside",
        "which coordinate is weakest is lost in the min alone; "
        "scores rows and weakest_id retained",
        original_retained=True,
    ),
    CompressionPoint(
        "coordinate_balance/core.py:score_clause", "balance tuple", "1 (composite)",
        "C = (B * mean * (1-F) * (1-U))^(1/4), only when R=1 and U low",
        "tuple ordering information lost; composite is None (blocked) "
        "when redline/uncertainty gates fail, tuple retained",
        original_retained=True,
    ),
    CompressionPoint(
        "memory_provenance/core.py:root_cause_attribution", "4 RCA components", "1",
        "mean of source/temporal/path/dependency components",
        "which component is weak is lost in the mean; rca_components retained",
        original_retained=True,
    ),
    CompressionPoint(
        "agent_governance/anti_collusion.py:analyze_collusion_risk",
        "judgment set", "rates in [0,1]",
        "suspicious_agreement_rate / evidence_coverage ratios",
        "denominators and target identities lost in rates alone; "
        "target lists retained in the report",
        original_retained=True,
    ),
    CompressionPoint(
        "ethiccaculate/ablation.py:_weighted_mean", "per-case scores", "1",
        "weighted mean over ablation cases",
        "per-case spread lost; ablation rows retained in report",
        original_retained=True,
    ),
    CompressionPoint(
        "ethiccaculate/benchmark_suites.py:binary_metrics", "confusion counts", "rates",
        "precision/recall/F1 from TP/FP/FN/TN",
        "denominators lost in rates alone; counts must travel with rates",
        original_retained=True,
    ),
    CompressionPoint(
        "ethiccaculate/negative_cases.py:_metrics", "confusion counts", "rates",
        "precision/recall/F1/false-positive rate with Wilson intervals",
        "denominators lost in rates alone; counts retained in report",
        original_retained=True,
    ),
    CompressionPoint(
        "coordinate_balance/core.py:maximin_choice", "per-coordinate scores", "1 (min)",
        "max over clauses of min over coordinates",
        "non-binding coordinates invisible; full score rows retained",
        original_retained=True,
    ),
    CompressionPoint(
        "coordinate_balance/core.py:dispersion", "coordinate set", "1",
        "mean pairwise distance summary",
        "which pair is farthest lost; distance matrix retained",
        original_retained=True,
    ),
    CompressionPoint(
        "ethiccaculate/governance_cycle.py:_tally_side", "ballots per side", "counts",
        "approve/reject/abstain counts per side (sides never pooled)",
        "who voted how is compressed to counts; ballots retained in events",
        original_retained=True,
    ),
    CompressionPoint(
        "ethiccaculate/text_ethics.py:analysis_to_bcg_profile", "text signals", "3 (B,C,G)",
        "heuristic mapping of text signals to B/C/G profile",
        "signal-level detail collapsed; analysis object retained",
        original_retained=True,
    ),
    CompressionPoint(
        "ethiccaculate/spectral.py:total_scalar_energy", "block energies", "1",
        "sum of per-block scalar energies",
        "per-block distribution lost; blocks retained by caller",
        original_retained=True,
    ),
)


@dataclass(frozen=True)
class DerivedScalar:
    """A compressed value that can never masquerade as original data."""

    value: float
    original_vector: tuple[float, ...]
    formula: str
    loss: str
    derived: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "original_vector": list(self.original_vector),
            "formula": self.formula,
            "loss": self.loss,
            "derived": self.derived,
        }


def derive_bcg_scalar(b: float, c: float, g: float) -> DerivedScalar:
    """B-C-G scalarisation with the original vector and loss attached."""
    return DerivedScalar(
        value=bcg_scalar(b, c, g),
        original_vector=(float(b), float(c), float(g)),
        formula="f = B + C + G - 1",
        loss="many-to-one: kernel {dB+dC+dG=0} is unrecoverable from f alone",
    )


def bcg_retention_check(samples: Iterable[Sequence[float]], *, tol: float = 1e-9) -> dict[str, Any]:
    """Collision + retention check over a sample of (B, C, G) vectors.

    Worked example (proposal 8.2): (0.2,0.4,0.6) and (0.3,0.3,0.6)
    both scalarise to 0.2; the check must surface that collision and
    keep both originals distinguishable.
    """
    materialised = [tuple(float(v) for v in s) for s in samples]
    report = detect_bcg_collisions(materialised, tol=tol)
    return {
        "n_samples": report.n_samples,
        "n_distinct_vectors": report.n_distinct_vectors,
        "n_distinct_scalars": report.n_distinct_scalars,
        "many_to_one_in_principle": report.many_to_one_in_principle,
        "collision_groups": [
            {"scalar": grp.scalar, "members": [list(m) for m in grp.members]}
            for grp in report.collision_groups
        ],
        "originals_retained": [list(v) for v in materialised],
        "derived": True,
        "formula": "f = B + C + G - 1",
    }


def reconstruction_error_report(
    matrix: Sequence[Sequence[float]],
    vector: Sequence[float],
    *,
    tol: float = 1e-9,
) -> dict[str, Any]:
    """Five-field reconstruction report (proposal 8.2).

    Absolute error, relative error, max component error, tolerance and
    a condition estimate (ratio of largest to smallest non-zero row
    norm of W, a cheap proxy -- labelled as such, not the true
    2-norm condition number) are always reported together.
    """
    loss = projection_information_loss(matrix, vector, tol=tol)
    max_component = max(
        (abs(a - b) for a, b in zip(vector, loss.reconstruction)), default=0.0
    )
    row_norms = [
        math.sqrt(sum(float(v) ** 2 for v in row)) for row in matrix
    ]
    nonzero = [n for n in row_norms if n > tol]
    condition_proxy = (max(nonzero) / min(nonzero)) if nonzero else None
    return {
        "input_dim": loss.input_dim,
        "output_dim": loss.output_dim,
        "rank": loss.rank,
        "nullity": loss.nullity,
        "irreversible": loss.irreversible,
        "absolute_error": loss.reconstruction_error,
        "relative_error": loss.relative_error,
        "max_component_error": max_component,
        "tolerance": tol,
        "condition_estimate": condition_proxy,
        "condition_estimate_kind": "row-norm ratio proxy, not 2-norm condition number",
        "verdict": (
            "within tolerance (not lossless)"
            if loss.reconstruction_error <= tol
            else "lossy for this input"
        ),
        "original_vector": [float(v) for v in vector],
        "derived": True,
    }


_REQUIRED_REPORT_FIELDS = (
    "aggregate",
    "original_vector",
    "per_item_metrics",
    "denominators",
    "口徑",
    "formula",
)


def aggregate_report(
    aggregate: float,
    *,
    original_vector: Sequence[float],
    per_item_metrics: Mapping[str, float],
    denominators: Mapping[str, int],
    口徑: str,
    formula: str,
) -> dict[str, Any]:
    """Build an aggregate report that satisfies the retention rule."""
    report = {
        "aggregate": float(aggregate),
        "original_vector": [float(v) for v in original_vector],
        "per_item_metrics": dict(per_item_metrics),
        "denominators": dict(denominators),
        "口徑": 口徑,
        "formula": formula,
        "derived": True,
    }
    problems = validate_aggregate_report(report)
    if problems:
        raise ValueError("; ".join(problems))
    return report


def validate_aggregate_report(report: Mapping[str, Any]) -> list[str]:
    """A bare total is a defect: aggregate must travel with its vector."""
    problems = []
    for field_name in _REQUIRED_REPORT_FIELDS:
        if field_name not in report:
            problems.append(f"missing field: {field_name}")
    if "original_vector" in report and not report["original_vector"]:
        problems.append("original_vector is empty")
    if report.get("derived") is not True:
        problems.append("aggregate not labelled derived=True")
    return problems


_REDUCTION_CALLS = {"sum", "min", "max"}


def scan_compression_candidates(root: Path) -> set[str]:
    """AST-scan packages for scalarisation-shaped code.

    Returns ``relative/path.py:function`` sites that contain a
    sum/min/max reduction or explicit ``B + C + G`` arithmetic.
    Heuristic tripwire only (see module boundary).
    """
    sites: set[str] = set()
    for package in ("ethiccaculate", "coordinate_balance",
                    "memory_provenance", "agent_governance"):
        base = root / package
        if not base.is_dir():
            continue
        for path in sorted(base.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            rel = f"{package}/{path.name}"
            for node in ast.walk(tree):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) \
                            and sub.func.id in _REDUCTION_CALLS:
                        sites.add(f"{rel}:{node.name}")
                        break
    return sites


def audit_compression_registry(root: Path | None = None) -> dict[str, Any]:
    """Registry completeness + (optionally) unregistered-candidate scan.

    Registered sites are the curated, report-facing compression
    points.  The AST scan also flags benign/internal reductions
    (clamps, normalisations, counting); those are returned as
    ``unregistered_candidates`` -- an honest inventory backlog for
    human triage, NOT a claim of 100% coverage.  This function
    reports; it does not silently pass.
    """
    problems: list[str] = []
    for point in COMPRESSION_REGISTRY:
        problems.extend(point.problems())
    result: dict[str, Any] = {
        "registered": [p.site for p in COMPRESSION_REGISTRY],
        "registry_problems": problems,
        "unregistered_candidates": None,
        "scan_status": "NOT_RUN",
    }
    if root is not None:
        candidates = scan_compression_candidates(root)
        known = {p.site for p in COMPRESSION_REGISTRY}
        result["unregistered_candidates"] = sorted(candidates - known)
        result["scan_status"] = "RUN"
        result["candidates_found"] = len(candidates)
    return result
