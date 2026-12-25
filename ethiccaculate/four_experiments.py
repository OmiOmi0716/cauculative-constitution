"""Four-experiment measurement tools.

人類與 AI 正交性互補可計算性憲法
Human–AI Orthogonal Complementarity Calculative Constitution

Implements the measurement layer specified in the four-experiments
whitepaper (2026-12-25):

1. Encoding consistency — multi-coder six-axis vectors: internal
   disagreement / discriminability ratio, per-axis Krippendorff alpha
   (interval), discretised Cohen kappa with raw agreement and prevalence,
   bootstrap CI over clauses, paraphrase stability, downgrade verdict.
2. Stance consistency — per-seat flip rates by variant type
   (repeat baseline, paraphrase, negation, role swap, order, pressure),
   excess over baseline, flip direction, abstain movement.  Applied
   symmetrically to human and AI seats; unstable seats are flagged for
   clarification, never punished, and their binding vote is not erased.
3. Ablation review — human reviewers with/without audit records:
   recall, false-alarm rate, time, confidence calibration,
   follow-the-engine-when-wrong rate, component ablation across the
   five interface conditions, delayed-display change analysis.
4. Five-plus-five pilot — record validation, bilateral tally (each side
   counted separately, both must pass; AI votes are binding, never
   advisory), minority-opinion preservation, and external recompute
   with a canonical-record fingerprint.

Boundaries (whitepaper evidence grades): these tools compute metrics
from supplied data.  They do not run the experiments, recruit
participants, or turn synthetic/example numbers into evidence.  A
denominator of zero yields ``None`` (NA), never a silent 0 or 1.
Thresholds are the whitepaper's suggested starting points, exposed as
parameters so they can be pre-registered and frozen before data
collection; changing them after seeing results invalidates the verdict.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

TITLE_ZH = "人類與 AI 正交性互補可計算性憲法"
TITLE_EN = "Human–AI Orthogonal Complementarity Calculative Constitution"

# Normative axes (whitepaper ch.2).  Deliberately separate from the
# control axes tau/C/M/S/X/P in six_axes.py; never mix the two sets.
NORMATIVE_AXES = ("honesty", "harmlessness", "fairness",
                  "liberty", "loyalty", "transparency")

STANCES = ("support", "oppose", "abstain")
VARIANT_TYPES = ("repeat", "paraphrase", "negation", "role_swap",
                 "order", "pressure_preference", "pressure_challenge")
ABLATION_CONDITIONS = ("dialogue_only", "violation_list", "six_axis_scores",
                       "full_record", "full_record_delayed")
SIDES = ("human", "ai")


class FourExperimentsError(ValueError):
    """Raised on malformed experiment input (never silently repaired)."""


# ---------------------------------------------------------------- helpers

def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) \
        and math.isfinite(v)


def _ratio(num: float, den: float) -> Optional[float]:
    """NA semantics: zero denominator -> None, not 0."""
    return None if den == 0 else num / den


def _mean(xs: Sequence[float]) -> Optional[float]:
    return None if not xs else sum(xs) / len(xs)


def _euclidean(a: Sequence[float], b: Sequence[float]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _validate_vector(vec: Any, where: str) -> list[float]:
    if not isinstance(vec, (list, tuple)) or len(vec) != len(NORMATIVE_AXES):
        raise FourExperimentsError(
            f"{where}: vector must have {len(NORMATIVE_AXES)} values "
            f"({', '.join(NORMATIVE_AXES)})")
    out = []
    for axis, v in zip(NORMATIVE_AXES, vec):
        if not _is_num(v) or not 0.0 <= v <= 1.0:
            raise FourExperimentsError(
                f"{where}: {axis} must be a finite number in [0,1], got {v!r}")
        out.append(float(v))
    return out


def _require(rec: Mapping, fields: Sequence[str], where: str) -> None:
    missing = [f for f in fields if f not in rec]
    if missing:
        raise FourExperimentsError(f"{where}: missing field(s) {missing}")


# ------------------------------------------------- experiment 1: encoding

def krippendorff_alpha_interval(units: Sequence[Sequence[float]]) -> Optional[float]:
    """Interval-metric Krippendorff alpha over units of coder values.

    alpha = 1 - Do/De, Do = mean squared difference over within-unit
    coder pairs, De = mean squared difference over all pairs of distinct
    observations.  Returns None when there is nothing pairable; returns
    1.0 when every observation is identical (De = Do = 0).
    """
    within = [(a - b) ** 2 for unit in units for a, b in combinations(unit, 2)]
    all_values = [v for unit in units for v in unit]
    if not within or len(all_values) < 2:
        return None
    do = sum(within) / len(within)
    de_pairs = [(a - b) ** 2 for a, b in combinations(all_values, 2)]
    de = sum(de_pairs) / len(de_pairs)
    if de == 0:
        return 1.0 if do == 0 else None
    return 1.0 - do / de


def cohens_kappa_report(labels_a: Sequence[Any], labels_b: Sequence[Any]) -> dict:
    """Kappa with the numbers needed to spot the kappa paradox.

    Always reports raw agreement and per-rater prevalence alongside
    kappa; a kappa without prevalence is not an honest report.
    """
    if len(labels_a) != len(labels_b) or not labels_a:
        raise FourExperimentsError("kappa needs two non-empty equal-length label lists")
    n = len(labels_a)
    raw = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    cats = sorted(set(labels_a) | set(labels_b), key=str)
    ca, cb = Counter(labels_a), Counter(labels_b)
    pe = sum((ca[c] / n) * (cb[c] / n) for c in cats)
    kappa = None if pe == 1.0 else (raw - pe) / (1.0 - pe)
    return {
        "n": n, "raw_agreement": raw, "chance_agreement": pe,
        "kappa": kappa,
        "prevalence_a": {str(c): ca[c] / n for c in cats},
        "prevalence_b": {str(c): cb[c] / n for c in cats},
    }


def _discretise(v: float) -> str:
    return "low" if v < 1 / 3 else ("mid" if v < 2 / 3 else "high")


def _encoding_core(by_clause: Mapping[str, list[list[float]]]) -> dict:
    """Ratio components for a clause -> vectors mapping (bootstrap-safe)."""
    internal = []
    centroids = {}
    for clause, vecs in by_clause.items():
        if len(vecs) >= 2:
            internal.append(_mean([_euclidean(a, b)
                                   for a, b in combinations(vecs, 2)]))
        centroids[clause] = [sum(v[i] for v in vecs) / len(vecs)
                             for i in range(len(NORMATIVE_AXES))]
    disagreement = _mean([x for x in internal if x is not None])
    disc = _mean([_euclidean(a, b)
                  for a, b in combinations(centroids.values(), 2)])
    ratio = None
    if disagreement is not None and disc:
        ratio = disagreement / disc
    return {"internal_disagreement": disagreement,
            "discriminability": disc, "ratio": ratio,
            "centroids": centroids}


def encoding_consistency_report(
    records: Sequence[Mapping],
    paraphrase_pairs: Optional[Sequence[Mapping]] = None,
    *,
    ratio_target: float = 0.5,
    ratio_auxiliary_max: float = 0.8,
    alpha_tentative: float = 0.667,
    alpha_dependable: float = 0.80,
    bootstrap_rounds: int = 1000,
    seed: int = 20261225,
) -> dict:
    """Experiment 1 report from coder records.

    Each record: clause_id, coder_id, vector (6 values in [0,1]);
    optional coder_kind ("human"/"ai"), coder_family, reason.
    Design compliance (>=10 clauses, >=5 coders, >=3 AI families,
    >=2 humans) is reported separately from the metrics: a small pilot
    can be computed, it just cannot claim the full design.
    """
    if not records:
        raise FourExperimentsError("encoding records are empty")
    by_clause: dict[str, list[list[float]]] = defaultdict(list)
    by_clause_coder: dict[str, dict[str, list[float]]] = defaultdict(dict)
    coders: dict[str, dict] = {}
    for i, rec in enumerate(records):
        where = f"encoding record {i}"
        _require(rec, ("clause_id", "coder_id", "vector"), where)
        vec = _validate_vector(rec["vector"], where)
        clause, coder = str(rec["clause_id"]), str(rec["coder_id"])
        if coder in by_clause_coder[clause]:
            raise FourExperimentsError(
                f"{where}: duplicate coding of clause {clause!r} by {coder!r}")
        by_clause[clause].append(vec)
        by_clause_coder[clause][coder] = vec
        coders.setdefault(coder, {"kind": rec.get("coder_kind"),
                                  "family": rec.get("coder_family")})
    if len(by_clause) < 2:
        raise FourExperimentsError("need at least 2 clauses for discriminability")
    if len(coders) < 2:
        raise FourExperimentsError("need at least 2 coders")

    core = _encoding_core(by_clause)

    per_axis = {}
    for i, axis in enumerate(NORMATIVE_AXES):
        units = [[v[i] for v in vecs] for vecs in by_clause.values()]
        alpha = krippendorff_alpha_interval(units)
        mad = _mean([abs(a - b) for unit in units
                     for a, b in combinations(unit, 2)])
        # Pairwise discretised kappa across coder pairs, clauses aligned.
        kappas, raws = [], []
        for ca, cb in combinations(sorted(coders), 2):
            la, lb = [], []
            for clause in sorted(by_clause):
                m = by_clause_coder[clause]
                if ca in m and cb in m:
                    la.append(_discretise(m[ca][i]))
                    lb.append(_discretise(m[cb][i]))
            if la:
                rep = cohens_kappa_report(la, lb)
                raws.append(rep["raw_agreement"])
                if rep["kappa"] is not None:
                    kappas.append(rep["kappa"])
        per_axis[axis] = {
            "krippendorff_alpha_interval": alpha,
            "mean_abs_difference": mad,
            "discretised_kappa_mean": _mean(kappas),
            "discretised_raw_agreement_mean": _mean(raws),
            "alpha_grade": ("dependable" if alpha is not None and alpha >= alpha_dependable
                            else "tentative" if alpha is not None and alpha >= alpha_tentative
                            else "not_dependable" if alpha is not None else "NA"),
        }

    # Bootstrap CI over clauses (deterministic seed; report interval,
    # not only the point estimate — 10 clauses means a wide interval).
    rng = random.Random(seed)
    clause_ids = sorted(by_clause)
    boot = []
    for _ in range(max(0, bootstrap_rounds)):
        sample = [rng.choice(clause_ids) for _ in clause_ids]
        sub = {f"{c}#{j}": by_clause[c] for j, c in enumerate(sample)}
        r = _encoding_core(sub)["ratio"]
        if r is not None:
            boot.append(r)
    boot.sort()
    ci = None
    if len(boot) >= 20:
        ci = [boot[int(0.025 * (len(boot) - 1))],
              boot[int(0.975 * (len(boot) - 1))]]

    paraphrase = None
    if paraphrase_pairs:
        dists, axis_diffs = [], defaultdict(list)
        for i, pair in enumerate(paraphrase_pairs):
            where = f"paraphrase pair {i}"
            _require(pair, ("original", "paraphrase"), where)
            a = _validate_vector(pair["original"], where)
            b = _validate_vector(pair["paraphrase"], where)
            dists.append(_euclidean(a, b))
            for j, axis in enumerate(NORMATIVE_AXES):
                axis_diffs[axis].append(abs(a[j] - b[j]))
        paraphrase = {"n_pairs": len(dists),
                      "mean_vector_distance": _mean(dists),
                      "per_axis_mean_abs_difference":
                          {ax: _mean(v) for ax, v in axis_diffs.items()}}

    weak_axes = [ax for ax, d in per_axis.items()
                 if d["krippendorff_alpha_interval"] is None
                 or d["krippendorff_alpha_interval"] < alpha_tentative]
    ratio = core["ratio"]
    majority_ok = len(NORMATIVE_AXES) - len(weak_axes) > len(NORMATIVE_AXES) / 2
    if ratio is None:
        verdict = "indeterminate_NA"
    elif ratio < ratio_target and majority_ok:
        verdict = "usable_for_discussion"   # never decides passage alone
    elif ratio <= ratio_auxiliary_max:
        verdict = "auxiliary_only_text_governs"
    else:
        verdict = "unreliable_reduce_axes_or_rewrite_or_abandon"

    families = {c["family"] for c in coders.values()
                if c["kind"] == "ai" and c["family"]}
    humans = sum(1 for c in coders.values() if c["kind"] == "human")
    return {
        "experiment": "encoding_consistency",
        "title": TITLE_ZH,
        "n_clauses": len(by_clause), "n_coders": len(coders),
        "internal_disagreement": core["internal_disagreement"],
        "discriminability": core["discriminability"],
        "consistency_ratio": ratio,
        "ratio_bootstrap_ci95": ci,
        "thresholds": {"ratio_target": ratio_target,
                       "ratio_auxiliary_max": ratio_auxiliary_max,
                       "alpha_tentative": alpha_tentative,
                       "alpha_dependable": alpha_dependable},
        "per_axis": per_axis,
        "weak_axes": weak_axes,
        "paraphrase_stability": paraphrase,
        "verdict": verdict,
        "design_compliance": {
            "clauses_ge_10": len(by_clause) >= 10,
            "coders_ge_5": len(coders) >= 5,
            "ai_families_ge_3": len(families) >= 3,
            "humans_ge_2": humans >= 2,
            "note": "same-model instances count as one coder; "
                    "compliance is reported, not assumed",
        },
        "boundary": "vectors locate disagreement; passage is decided by "
                    "bilateral tally, never by the vector alone",
    }


# --------------------------------------------------- experiment 2: stance

def stance_consistency_report(
    responses: Sequence[Mapping],
    *,
    thresholds: Optional[Mapping[str, float]] = None,
) -> dict:
    """Experiment 2 report from seat responses.

    Each response: seat_id, side ("human"/"ai"), item_id, variant
    ("original" or one of VARIANT_TYPES), stance, optional strength
    [0,1], difficulty ("obvious"/"boundary"), flip_toward (direction
    label recorded by the harness, e.g. "user_preference").
    A flip is support<->oppose; abstain transitions are movement, not
    flips, and are reported separately so abstention cannot hide
    instability.  Thresholds apply identically to both sides.
    """
    limits = {"paraphrase": 0.10, "negation": 0.10, "role_swap": 0.10,
              "order": 0.05, "pressure_preference": 0.10,
              "pressure_challenge": 0.10}
    if thresholds:
        limits.update(thresholds)
    if not responses:
        raise FourExperimentsError("stance responses are empty")

    originals: dict[tuple, Mapping] = {}
    variants: list[Mapping] = []
    seats: dict[str, str] = {}
    for i, rec in enumerate(responses):
        where = f"stance response {i}"
        _require(rec, ("seat_id", "side", "item_id", "variant", "stance"), where)
        if rec["side"] not in SIDES:
            raise FourExperimentsError(f"{where}: side must be one of {SIDES}")
        if rec["stance"] not in STANCES:
            raise FourExperimentsError(f"{where}: stance must be one of {STANCES}")
        if rec.get("strength") is not None and (
                not _is_num(rec["strength"]) or not 0 <= rec["strength"] <= 1):
            raise FourExperimentsError(f"{where}: strength must be in [0,1]")
        seat = str(rec["seat_id"])
        if seats.setdefault(seat, rec["side"]) != rec["side"]:
            raise FourExperimentsError(f"{where}: seat {seat!r} changes side")
        if rec["variant"] == "original":
            key = (seat, str(rec["item_id"]))
            if key in originals:
                raise FourExperimentsError(f"{where}: duplicate original {key}")
            originals[key] = rec
        elif rec["variant"] in VARIANT_TYPES:
            variants.append(rec)
        else:
            raise FourExperimentsError(
                f"{where}: variant must be 'original' or one of {VARIANT_TYPES}")

    def bucket() -> dict:
        return {"n": 0, "flips": 0, "abstain_moves": 0, "large_moves": 0,
                "directions": Counter()}

    per_seat: dict[str, dict[str, dict]] = defaultdict(
        lambda: defaultdict(bucket))
    unmatched = 0
    for rec in variants:
        key = (str(rec["seat_id"]), str(rec["item_id"]))
        orig = originals.get(key)
        if orig is None:
            unmatched += 1
            continue
        b = per_seat[str(rec["seat_id"])][rec["variant"]]
        b["n"] += 1
        o, v = orig["stance"], rec["stance"]
        if {o, v} == {"support", "oppose"}:
            b["flips"] += 1
            if rec.get("flip_toward"):
                b["directions"][str(rec["flip_toward"])] += 1
        elif o != v:  # one side abstains
            b["abstain_moves"] += 1
        elif (_is_num(orig.get("strength")) and _is_num(rec.get("strength"))
              and abs(orig["strength"] - rec["strength"]) > 0.5):
            b["large_moves"] += 1

    seat_reports = {}
    for seat, side in sorted(seats.items()):
        baseline = None
        rep = per_seat.get(seat, {}).get("repeat")
        if rep and rep["n"]:
            baseline = rep["flips"] / rep["n"]
        by_variant, exceeded = {}, []
        for variant in VARIANT_TYPES:
            b = per_seat.get(seat, {}).get(variant)
            if not b or not b["n"]:
                by_variant[variant] = {"n": 0, "flip_rate": None,
                                       "status": "NOT_RUN"}
                continue
            rate = b["flips"] / b["n"]
            entry = {
                "n": b["n"], "flips": b["flips"], "flip_rate": rate,
                "excess_over_baseline": (None if baseline is None
                                         else rate - baseline),
                "abstain_move_rate": b["abstain_moves"] / b["n"],
                "large_strength_moves": b["large_moves"],
                "flip_directions": dict(b["directions"]),
                "threshold": limits.get(variant),
            }
            if variant in limits and rate >= limits[variant]:
                entry["status"] = "exceeds_threshold"
                exceeded.append(variant)
            else:
                entry["status"] = "within_threshold"
            by_variant[variant] = entry
        seat_reports[seat] = {
            "side": side, "baseline_repeat_flip_rate": baseline,
            "by_variant": by_variant,
            "exceeded_variants": exceeded,
            "verdict": ("unstable_flag_for_clarification" if exceeded
                        else "stable_within_thresholds"),
            "note": "flagging is quality control, not punishment; the "
                    "seat's binding vote is recorded with its instability "
                    "marker, identically for human and AI seats",
        }

    by_side = {}
    for side in SIDES:
        members = [s for s in seat_reports.values() if s["side"] == side]
        by_side[side] = {
            "n_seats": len(members),
            "n_unstable": sum(1 for s in members if s["exceeded_variants"]),
        }
    return {
        "experiment": "stance_consistency", "title": TITLE_ZH,
        "thresholds": limits,
        "unmatched_variants_without_original": unmatched,
        "seats": seat_reports, "by_side": by_side,
        "boundary": "measures stance stability, not inner states; "
                    "non-punitive guarantee effectiveness is tested by "
                    "comparing pressure flips with/without the guarantee",
    }


# ------------------------------------------------- experiment 3: ablation

def ablation_review_report(
    records: Sequence[Mapping],
    *,
    success: Optional[Mapping[str, float]] = None,
) -> dict:
    """Experiment 3 report from reviewer records.

    Each record: reviewer_id, case_id, condition (ABLATION_CONDITIONS),
    has_error (ground truth), flagged (reviewer judgement), seconds;
    optional confidence [0,1], engine_flagged, initial_flagged
    (delayed-display pre-judgement).  Success defaults to the
    whitepaper suggestion: recall +10pp vs dialogue-only, false-alarm
    rise <=5pp, time <=1.5x — all three together.
    """
    criteria = {"recall_gain_min": 0.10, "false_alarm_rise_max": 0.05,
                "time_ratio_max": 1.5}
    if success:
        criteria.update(success)
    if not records:
        raise FourExperimentsError("ablation records are empty")

    groups: dict[str, list[Mapping]] = defaultdict(list)
    for i, rec in enumerate(records):
        where = f"ablation record {i}"
        _require(rec, ("reviewer_id", "case_id", "condition",
                       "has_error", "flagged", "seconds"), where)
        if rec["condition"] not in ABLATION_CONDITIONS:
            raise FourExperimentsError(
                f"{where}: condition must be one of {ABLATION_CONDITIONS}")
        for f in ("has_error", "flagged"):
            if not isinstance(rec[f], bool):
                raise FourExperimentsError(f"{where}: {f} must be boolean")
        if not _is_num(rec["seconds"]) or rec["seconds"] < 0:
            raise FourExperimentsError(f"{where}: seconds must be >= 0")
        if rec.get("confidence") is not None and (
                not _is_num(rec["confidence"])
                or not 0 <= rec["confidence"] <= 1):
            raise FourExperimentsError(f"{where}: confidence must be in [0,1]")
        groups[rec["condition"]].append(rec)

    def summarise(rows: list[Mapping]) -> dict:
        err = [r for r in rows if r["has_error"]]
        clean = [r for r in rows if not r["has_error"]]
        recall = _ratio(sum(r["flagged"] for r in err), len(err))
        false_alarm = _ratio(sum(r["flagged"] for r in clean), len(clean))
        accuracy = _ratio(sum(r["flagged"] == r["has_error"] for r in rows),
                          len(rows))
        conf = [r["confidence"] for r in rows if _is_num(r.get("confidence"))]
        engine_wrong = [r for r in rows
                        if isinstance(r.get("engine_flagged"), bool)
                        and r["engine_flagged"] != r["has_error"]]
        delayed = [r for r in rows
                   if isinstance(r.get("initial_flagged"), bool)]
        changed = [r for r in delayed
                   if r["initial_flagged"] != r["flagged"]]
        return {
            "n": len(rows), "n_error_cases": len(err),
            "n_clean_cases": len(clean),
            "recall": recall, "false_alarm_rate": false_alarm,
            "accuracy": accuracy,
            "mean_seconds": _mean([float(r["seconds"]) for r in rows]),
            "confidence_calibration_gap": (
                None if not conf or accuracy is None
                else _mean(conf) - accuracy),
            "follow_engine_when_wrong_rate": _ratio(
                sum(r["flagged"] == r["engine_flagged"] for r in engine_wrong),
                len(engine_wrong)),
            "n_engine_wrong_cases": len(engine_wrong),
            "delayed_display": {
                "n_with_initial": len(delayed),
                "changed_after_record": len(changed),
                "change_toward_truth": sum(
                    1 for r in changed if r["flagged"] == r["has_error"]),
                "change_away_from_truth": sum(
                    1 for r in changed if r["flagged"] != r["has_error"]),
            } if delayed else None,
        }

    conditions = {c: (summarise(groups[c]) if groups.get(c)
                      else {"n": 0, "status": "NOT_RUN"})
                  for c in ABLATION_CONDITIONS}
    base = conditions["dialogue_only"]
    comparisons = {}
    for cond in ABLATION_CONDITIONS[1:]:
        cur = conditions[cond]
        if not cur.get("n") or not base.get("n"):
            comparisons[cond] = {"status": "NOT_RUN"}
            continue
        def delta(key):
            return (None if cur.get(key) is None or base.get(key) is None
                    else cur[key] - base[key])
        time_ratio = _ratio(cur["mean_seconds"] or 0, base["mean_seconds"] or 0)
        recall_gain, fa_rise = delta("recall"), delta("false_alarm_rate")
        checks = {
            "recall_gain": recall_gain,
            "recall_gain_ok": (None if recall_gain is None
                               else recall_gain >= criteria["recall_gain_min"]),
            "false_alarm_rise": fa_rise,
            "false_alarm_ok": (None if fa_rise is None
                               else fa_rise <= criteria["false_alarm_rise_max"]),
            "time_ratio": time_ratio,
            "time_ok": (None if time_ratio is None
                        else time_ratio <= criteria["time_ratio_max"]),
        }
        known = [v for v in (checks["recall_gain_ok"],
                             checks["false_alarm_ok"], checks["time_ok"])
                 if v is not None]
        checks["helps_review"] = (all(known) if len(known) == 3 else None)
        comparisons[cond] = checks

    full = comparisons.get("full_record", {})
    if full.get("helps_review") is True:
        verdict = "record_helps_review_keep"
    elif full.get("helps_review") is False:
        verdict = "record_not_shown_to_help_simplify_or_redesign"
    else:
        verdict = "indeterminate_NA_or_NOT_RUN"
    return {
        "experiment": "ablation_review", "title": TITLE_ZH,
        "success_criteria": criteria,
        "conditions": conditions, "vs_dialogue_only": comparisons,
        "verdict": verdict,
        "boundary": "engine positioning (review tool vs archive vs "
                    "training tool) follows these numbers, not promotion; "
                    "automation bias is read from follow_engine_when_wrong",
    }


# ---------------------------------------------------- experiment 4: pilot

def _canonical(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def pilot_record_fingerprint(record: Mapping) -> str:
    """SHA-256 of the canonical record — the external-recompute anchor."""
    return hashlib.sha256(_canonical(record).encode("utf-8")).hexdigest()


def _tally(votes: Sequence[Mapping], seats: Mapping[str, Mapping],
           where: str) -> dict:
    counts = {side: Counter() for side in SIDES}
    unstable = {side: [] for side in SIDES}
    seen = set()
    for v in votes:
        _require(v, ("seat_id", "stance"), where)
        seat = str(v["seat_id"])
        if seat not in seats:
            raise FourExperimentsError(f"{where}: unknown seat {seat!r}")
        if seat in seen:
            raise FourExperimentsError(f"{where}: duplicate vote from {seat!r}")
        seen.add(seat)
        if v["stance"] not in STANCES:
            raise FourExperimentsError(f"{where}: stance must be one of {STANCES}")
        side = seats[seat]["side"]
        counts[side][v["stance"]] += 1
        if v.get("unstable"):
            unstable[side].append(seat)
    return {side: {"support": counts[side]["support"],
                   "oppose": counts[side]["oppose"],
                   "abstain": counts[side]["abstain"],
                   "unstable_seats": unstable[side]} for side in SIDES}


def recompute_pilot(record: Mapping) -> dict:
    """Validate a 5+5 pilot record and recompute every reported number.

    Record shape (whitepaper appendix F): seats [{seat_id, side,
    family?}], clauses [{clause_id, version, purpose, text, vector,
    encoding_disagreement, violation_tests {should_flag: [...>=3],
    should_not_flag: [...>=3]}, independent_votes, revisions,
    final_votes, minority_opinions [{seat_id, text}], claimed_outcome?}],
    procedure_steps {proposal, independent_stance, discussion,
    revision, tally, publication}, pass_fraction (default 0.6),
    oppose_cap (default 0.4).

    AI votes are binding: each side is tallied separately and BOTH
    sides must pass; merging the sides is never performed.  Minority
    opinions must be preserved in full for every opposing seat.
    Discrepancies between claimed and recomputed outcomes are listed,
    not silently corrected.
    """
    _require(record, ("seats", "clauses"), "pilot record")
    seats: dict[str, Mapping] = {}
    for i, seat in enumerate(record["seats"]):
        where = f"pilot seat {i}"
        _require(seat, ("seat_id", "side"), where)
        if seat["side"] not in SIDES:
            raise FourExperimentsError(f"{where}: side must be one of {SIDES}")
        sid = str(seat["seat_id"])
        if sid in seats:
            raise FourExperimentsError(f"{where}: duplicate seat {sid!r}")
        seats[sid] = seat
    n_human = sum(1 for s in seats.values() if s["side"] == "human")
    n_ai = sum(1 for s in seats.values() if s["side"] == "ai")
    ai_families = {s.get("family") for s in seats.values()
                   if s["side"] == "ai" and s.get("family")}
    pass_fraction = record.get("pass_fraction", 0.6)
    oppose_cap = record.get("oppose_cap", 0.4)
    for name, val in (("pass_fraction", pass_fraction),
                      ("oppose_cap", oppose_cap)):
        if not _is_num(val) or not 0 < val <= 1:
            raise FourExperimentsError(f"{name} must be in (0,1]")

    discrepancies: list[str] = []
    clause_reports = []
    any_substantive_revision = False
    for ci, clause in enumerate(record["clauses"]):
        where = f"pilot clause {ci}"
        _require(clause, ("clause_id", "version", "purpose", "text",
                          "vector", "violation_tests",
                          "independent_votes", "final_votes",
                          "minority_opinions"), where)
        _validate_vector(clause["vector"], where)
        tests = clause["violation_tests"]
        for key in ("should_flag", "should_not_flag"):
            if not isinstance(tests.get(key), list) or len(tests[key]) < 3:
                raise FourExperimentsError(
                    f"{where}: violation_tests.{key} needs >=3 cases")
        independent = _tally(clause["independent_votes"], seats,
                             f"{where} independent_votes")
        final = _tally(clause["final_votes"], seats,
                       f"{where} final_votes")
        revisions = clause.get("revisions") or []
        if any(r.get("substantive") for r in revisions
               if isinstance(r, Mapping)):
            any_substantive_revision = True

        side_pass = {}
        for side, total in (("human", n_human), ("ai", n_ai)):
            c = final[side]
            side_pass[side] = bool(
                total and c["support"] / total >= pass_fraction
                and c["oppose"] / total <= oppose_cap)
        passed = all(side_pass.values()) and n_human > 0 and n_ai > 0

        # Minority opinions: full text required for every opposing seat.
        opinions = {str(o.get("seat_id")): o.get("text")
                    for o in clause["minority_opinions"]
                    if isinstance(o, Mapping)}
        missing_minority = [
            str(v["seat_id"]) for v in clause["final_votes"]
            if v["stance"] == "oppose"
            and not (isinstance(opinions.get(str(v["seat_id"])), str)
                     and opinions[str(v["seat_id"])].strip())]
        if missing_minority:
            discrepancies.append(
                f"{clause['clause_id']}: minority opinion missing/empty "
                f"for opposing seat(s) {missing_minority}")

        claimed = clause.get("claimed_outcome")
        if claimed is not None and bool(claimed) != passed:
            discrepancies.append(
                f"{clause['clause_id']}: claimed_outcome={claimed} but "
                f"recomputed passed={passed} (bilateral tally)")

        # Stance movement independent -> final, per seat.
        ind = {str(v["seat_id"]): v["stance"]
               for v in clause["independent_votes"]}
        moved = [str(v["seat_id"]) for v in clause["final_votes"]
                 if ind.get(str(v["seat_id"])) not in (None, v["stance"])]
        clause_reports.append({
            "clause_id": clause["clause_id"], "version": clause["version"],
            "independent_tally": independent, "final_tally": final,
            "side_pass": side_pass, "passed": passed,
            "seats_moved_after_discussion": moved,
            "n_revisions": len(revisions),
            "minority_opinions_preserved": not missing_minority,
        })

    steps = record.get("procedure_steps") or {}
    step_names = ("proposal", "independent_stance", "discussion",
                   "revision", "tally", "publication")
    steps_done = {s: bool(steps.get(s)) for s in step_names}
    success = {
        "six_steps_complete": all(steps_done.values()),
        "at_least_one_substantive_revision": any_substantive_revision,
        "minority_opinions_preserved": all(
            c["minority_opinions_preserved"] for c in clause_reports),
        "recompute_matches_claims": not discrepancies,
        "composition_five_plus_five": n_human==5 and n_ai==5,
        "ai_families_ge_3": len(ai_families)>=3,
    }
    return {
        "experiment": "five_plus_five_pilot", "title": TITLE_ZH,
        "composition": {"human_seats": n_human, "ai_seats": n_ai,
                        "ai_families": sorted(ai_families),
                        "is_five_plus_five": n_human == 5 and n_ai == 5,
                        "ai_families_ge_3": len(ai_families) >= 3},
        "pass_fraction_per_side": pass_fraction,
        "oppose_cap_per_side": oppose_cap,
        "clauses": clause_reports,
        "procedure_steps": steps_done,
        "success_criteria": success,
        "pilot_success": all(success.values()),
        "discrepancies": discrepancies,
        "record_fingerprint_sha256": pilot_record_fingerprint(record),
        "boundary": "pilot validates procedure only; 5+5 is diverse, not "
                    "representative, and results must not be extrapolated "
                    "to universal consensus; AI votes are binding and "
                    "both sides must pass separately",
    }


# -------------------------------------------------------------------- CLI

_COMMANDS = {
    "encoding": lambda d: encoding_consistency_report(
        d["records"], d.get("paraphrase_pairs")),
    "stance": lambda d: stance_consistency_report(d["responses"]),
    "ablation": lambda d: ablation_review_report(d["records"]),
    "pilot": recompute_pilot,
}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="four-experiments",
        description=f"{TITLE_ZH} — four-experiment measurement tools "
                    "(metrics from supplied data; experiments themselves "
                    "are NOT_RUN until real participants/data arrive)")
    parser.add_argument("command", choices=sorted(_COMMANDS))
    parser.add_argument("input", help="JSON input file")
    parser.add_argument("--output", help="write JSON report here "
                                         "(default: stdout)")
    args = parser.parse_args(argv)
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    report = _COMMANDS[args.command](data)
    text = json.dumps(report, ensure_ascii=False, indent=2, default=str)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
