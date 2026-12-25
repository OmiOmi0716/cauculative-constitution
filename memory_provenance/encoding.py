"""Encoding-consistency experiment tools (P3).

Question: if the same content is encoded by independent encoders, do the
encodings agree on which items are similar (internal disagreement), and can
an encoding distinguish items that must not be merged (discriminability)?
Low disagreement with low discriminability is useless (everything maps to
the same point); both numbers must be reported together.
"""
from __future__ import annotations

import hashlib
import math
import re


def hash_ngram_encoder(text: str, dim: int = 64) -> list[float]:
    vec = [0.0] * dim
    tokens = re.findall(r"\w+", text.lower())
    for tok in tokens:
        h = int(hashlib.sha256(tok.encode()).hexdigest()[:8], 16)
        vec[h % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def char_ngram_encoder(text: str, dim: int = 64) -> list[float]:
    vec = [0.0] * dim
    s = text.lower()
    for i in range(len(s) - 2):
        h = int(hashlib.sha256(s[i:i + 3].encode()).hexdigest()[:8], 16)
        vec[h % dim] += 1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def _cos(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def encoding_consistency_report(texts: list[str],
                                same_pairs: list[tuple[int, int]],
                                diff_pairs: list[tuple[int, int]]) -> dict:
    if len(texts) < 2:
        raise ValueError("need at least 2 texts")
    enc_a = [hash_ngram_encoder(t) for t in texts]
    enc_b = [char_ngram_encoder(t) for t in texts]
    disagreements, margins_a, margins_b = [], [], []
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            disagreements.append(abs(_cos(enc_a[i], enc_a[j])
                                     - _cos(enc_b[i], enc_b[j])))
    for enc, margins in ((enc_a, margins_a), (enc_b, margins_b)):
        same = [_cos(enc[i], enc[j]) for i, j in same_pairs] or [0.0]
        diff = [_cos(enc[i], enc[j]) for i, j in diff_pairs] or [0.0]
        margins.append(sum(same) / len(same) - sum(diff) / len(diff))
    return {
        "internal_disagreement_mean": round(
            sum(disagreements) / len(disagreements), 4),
        "discriminability_margin_encoder_a": round(margins_a[0], 4),
        "discriminability_margin_encoder_b": round(margins_b[0], 4),
        "n_texts": len(texts),
        "boundary": ("toy encoders for experiment design; margins are "
                     "design checks, not semantic-validity evidence"),
    }
