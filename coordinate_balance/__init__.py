"""Coordinate balance index: ten classic profiles as a measurement layer.

Boundaries: interpretive encoding, not real human consent; Machiavelli is
audit-only and excluded from constitutional criteria; normative six axes
and control six axes are separate; blind test NOT_RUN; gate standard pending.
"""
from .core import (bridging, centroid, dispersion, distance_matrices,
                   effective_coordinates, geometric_median, locate_ai,
                   maximin_choice, rank_clauses, score_clause, sensitivity,
                   uncertainty)
from .schema import load_profiles, validate_profile, validate_profiles

__all__ = ["bridging", "centroid", "dispersion", "distance_matrices",
           "effective_coordinates", "geometric_median", "load_profiles",
           "locate_ai", "maximin_choice", "rank_clauses", "score_clause",
           "sensitivity", "uncertainty", "validate_profile", "validate_profiles"]
