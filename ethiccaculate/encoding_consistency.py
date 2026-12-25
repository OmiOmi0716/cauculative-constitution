"""Encoding-consistency experiment tools (P3), installed-package edition.

Question: if the same content is encoded by independent encoders, do the
encodings agree on which items are similar (internal disagreement), and
can an encoding distinguish items that must not be merged
(discriminability margin)?  Low disagreement with low discriminability is
useless — everything maps to the same point, so encoders trivially agree.
The two numbers must therefore be reported together, plus their ratio:

    ratio = internal_disagreement / mean(discriminability margins)

Ratio << 1: encoders agree well inside the margin that separates
must-merge from must-not-merge pairs.  Ratio >= 1: disagreement swamps
the margin; the encoding pair cannot support merge decisions.  When the
mean margin is <= 0 the ratio is undefined (reported as None, flagged),
never as a flattering finite number.

Rewrite (paraphrase) stability is the companion check: the same content
reworded should stay close under one encoder.  Mean similarity alone
hides the worst rewrite, so the minimum and the below-threshold count
are reported too.

Boundary: the default encoders are toy hash/char n-gram encoders (the
same design as memory_provenance.encoding, duplicated here because that
package is not yet in the installed distribution).  They check the
experiment design, not semantic validity.  Pass real encoders as
callables ``text -> list[float]`` to run the experiment for real.
"""
from __future__ import annotations

import hashlib
import math
import re
from typing import Callable, Optional, Sequence

Encoder = Callable[[str], Sequence[float]]

BOUNDARY = ("toy encoders check experiment design, not semantic validity; "
            "disagreement, margin and ratio must be read together")


# --------------------------------------------------------------------------
# Default toy encoders
# --------------------------------------------------------------------------

def hash_ngram_encoder(text: str, dim: int = 64) -> list:
    vec = [0.0] * dim
    for tok in re.findall(r"\w+", text.lower()):
        h = int(hashlib.sha256(tok.encode()).hexdigest()[:8], 16)
        vec[h % dim] += 1.0
    return _normalise(vec)


def char_ngram_encoder(text: str, dim: int = 64) -> list:
    vec = [0.0] * dim
    s = text.lower()
    for i in range(len(s) - 2):
        h = int(hashlib.sha256(s[i:i + 3].encode()).hexdigest()[:8], 16)
        vec[h % dim] += 1.0
    return _normalise(vec)


def _normalise(vec: list) -> list:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        raise ValueError("cosine needs equal-length vectors")
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0  # zero vector has no direction; similarity undefined -> 0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


# --------------------------------------------------------------------------
# Disagreement / discriminability / ratio
# --------------------------------------------------------------------------

def _validate_pairs(pairs, n, name):
    out = []
    for i, j in pairs:
        if not (0 <= i < n and 0 <= j < n) or i == j:
            raise ValueError(f"{name} pair ({i}, {j}) out of range or reflexive")
        out.append((i, j))
    return out


def internal_disagreement(enc_a: Sequence[Sequence[float]],
                          enc_b: Sequence[Sequence[float]]) -> float:
    """Mean |sim_a(i,j) - sim_b(i,j)| over all unordered pairs."""
    if len(enc_a) != len(enc_b) or len(enc_a) < 2:
        raise ValueError("need two encodings of the same >=2 items")
    diffs = [abs(cosine(enc_a[i], enc_a[j]) - cosine(enc_b[i], enc_b[j]))
             for i in range(len(enc_a)) for j in range(i + 1, len(enc_a))]
    return sum(diffs) / len(diffs)


def discriminability_margin(enc: Sequence[Sequence[float]],
                            same_pairs: Sequence[tuple],
                            diff_pairs: Sequence[tuple]) -> float:
    """Mean same-pair similarity minus mean different-pair similarity."""
    if not same_pairs or not diff_pairs:
        raise ValueError("margin needs both same_pairs and diff_pairs; "
                         "one side alone cannot show discriminability")
    same = [cosine(enc[i], enc[j]) for i, j in same_pairs]
    diff = [cosine(enc[i], enc[j]) for i, j in diff_pairs]
    return sum(same) / len(same) - sum(diff) / len(diff)


def disagreement_margin_ratio(disagreement: float,
                              margins: Sequence[float]) -> dict:
    """Ratio of disagreement to mean margin; undefined if margin <= 0."""
    if not margins:
        raise ValueError("need at least one discriminability margin")
    mean_margin = sum(margins) / len(margins)
    if mean_margin <= 0:
        return {"ratio": None, "mean_margin": round(mean_margin, 4),
                "usable": False,
                "reason": "mean discriminability margin <= 0: encoding "
                          "does not separate must-merge from must-not-merge"}
    ratio = disagreement / mean_margin
    return {"ratio": round(ratio, 4), "mean_margin": round(mean_margin, 4),
            "usable": ratio < 1.0,
            "reason": None if ratio < 1.0 else
                      "disagreement >= margin: encoders disagree as much as "
                      "the separation the merge decision depends on"}


def encoding_consistency_experiment(
        texts: Sequence[str],
        same_pairs: Sequence[tuple],
        diff_pairs: Sequence[tuple],
        encoders: Sequence[Encoder] = (hash_ngram_encoder, char_ngram_encoder),
        ) -> dict:
    """Run the P3 experiment with >=2 independent encoders.

    Reports disagreement, per-encoder margins, and the
    disagreement/margin ratio together — never one number alone.
    """
    if len(texts) < 2:
        raise ValueError("need at least 2 texts")
    if len(encoders) < 2:
        raise ValueError("need at least 2 independent encoders; one encoder "
                         "cannot disagree with itself")
    same = _validate_pairs(same_pairs, len(texts), "same")
    diff = _validate_pairs(diff_pairs, len(texts), "diff")
    encoded = [[enc(t) for t in texts] for enc in encoders]
    margins = [discriminability_margin(enc, same, diff) for enc in encoded]
    # Pairwise disagreement between every encoder pair, then averaged.
    pair_dis = [internal_disagreement(encoded[a], encoded[b])
                for a in range(len(encoded)) for b in range(a + 1, len(encoded))]
    disagreement = sum(pair_dis) / len(pair_dis)
    ratio = disagreement_margin_ratio(disagreement, margins)
    return {
        "n_texts": len(texts),
        "n_encoders": len(encoders),
        "n_same_pairs": len(same),
        "n_diff_pairs": len(diff),
        "internal_disagreement_mean": round(disagreement, 4),
        "discriminability_margins": [round(m, 4) for m in margins],
        "disagreement_margin_ratio": ratio["ratio"],
        "mean_margin": ratio["mean_margin"],
        "usable_for_merge_decisions": ratio["usable"],
        "unusable_reason": ratio["reason"],
        "boundary": BOUNDARY,
    }


# --------------------------------------------------------------------------
# Rewrite (paraphrase) stability
# --------------------------------------------------------------------------

def rewrite_stability(pairs: Sequence[tuple],
                      encoder: Encoder = hash_ngram_encoder,
                      threshold: float = 0.8) -> dict:
    """Similarity between originals and their rewrites under one encoder.

    Reports mean, minimum, and how many rewrites fall below ``threshold``
    (the threshold is a declared design parameter, not a calibrated
    semantic cutoff).  Identical text scores 1.0 by construction; that
    checks the plumbing, not paraphrase robustness.
    """
    if not pairs:
        raise ValueError("need at least one (original, rewrite) pair")
    sims = [cosine(encoder(orig), encoder(rewrite)) for orig, rewrite in pairs]
    below = [i for i, s in enumerate(sims) if s < threshold]
    return {
        "n_pairs": len(pairs),
        "mean_similarity": round(sum(sims) / len(sims), 4),
        "min_similarity": round(min(sims), 4),
        "threshold": threshold,
        "n_below_threshold": len(below),
        "below_threshold_indices": below,
        "similarities": [round(s, 4) for s in sims],
        "boundary": BOUNDARY,
    }


# Descriptive alias: paraphrase stability is rewrite stability.
paraphrase_stability = rewrite_stability
