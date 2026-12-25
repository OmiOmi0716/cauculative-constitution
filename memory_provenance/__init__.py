"""Memory provenance engine (v0.4 prototype).

Heuristic, stdlib-only. Records where a memory came from, how it was
derived, and what depends on it, so errors can be located and their
downstream impact invalidated. Not a proof of correctness: classification
is rule-based and confidence is an uncalibrated design parameter.
"""
from .core import (
    EDGE_TYPES, ERROR_CATEGORIES, VALIDITY_STATES, MemoryGraph, MemoryRecord,
    SourceRegistry, classify_error, root_cause_attribution,
)
from .metrics import classification_metrics, dumb_baselines, evaluate_cases
from .encoding import encoding_consistency_report

__all__ = [
    "EDGE_TYPES", "ERROR_CATEGORIES", "VALIDITY_STATES", "MemoryGraph",
    "MemoryRecord", "SourceRegistry", "classify_error",
    "root_cause_attribution", "classification_metrics", "dumb_baselines",
    "evaluate_cases", "encoding_consistency_report",
]
