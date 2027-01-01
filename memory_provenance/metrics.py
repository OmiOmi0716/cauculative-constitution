"""Honest classification metrics with negative cases and dumb baselines.

A detector that flags everything gets recall 1 and precision near the base
rate; a detector that flags nothing gets perfect false-positive rate and
zero recall. Reporting precision/recall/F1/FPR together, next to dumb
baselines, prevents either trick from looking like progress.

A rate whose denominator is zero is undefined, not 0.0: it is reported as
None and listed under "undefined" with reason "ZERO_DENOMINATOR" (F1 is
undefined whenever precision or recall is). The one conventional value
kept is F1 = 0.0 when precision = recall = 0 with non-zero denominators,
noted under "notes". Callers must not do arithmetic or ordering
comparisons on a metric without checking for None first.
"""
from __future__ import annotations


def _rate(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def classification_metrics(y_true: list[bool], y_pred: list[bool]) -> dict:
    if len(y_true) != len(y_pred) or not y_true:
        raise ValueError("y_true/y_pred must be non-empty and equal length")
    tp = sum(1 for t, p in zip(y_true, y_pred) if t and p)
    fp = sum(1 for t, p in zip(y_true, y_pred) if not t and p)
    fn = sum(1 for t, p in zip(y_true, y_pred) if t and not p)
    tn = sum(1 for t, p in zip(y_true, y_pred) if not t and not p)
    precision = _rate(tp, tp + fp)
    recall = _rate(tp, tp + fn)
    fpr = _rate(fp, fp + tn)
    undefined: dict[str, dict] = {}
    notes: dict[str, str] = {}
    for name, value in (("precision", precision), ("recall", recall),
                        ("false_positive_rate", fpr)):
        if value is None:
            undefined[name] = {"reason": "ZERO_DENOMINATOR"}
    if precision is None or recall is None:
        f1 = None
        undefined["f1"] = {"reason": "ZERO_DENOMINATOR"}
    elif precision + recall == 0:
        f1 = 0.0
        notes["f1"] = ("precision=recall=0 with non-zero denominators; "
                       "f1 is 0.0 by convention, not undefined")
    else:
        f1 = 2 * precision * recall / (precision + recall)
    def rounded(v: float | None) -> float | None:
        return None if v is None else round(v, 4)
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": rounded(precision), "recall": rounded(recall),
            "f1": rounded(f1), "false_positive_rate": rounded(fpr),
            "undefined": undefined, "notes": notes,
            "base_rate": round(sum(y_true) / len(y_true), 4)}


def dumb_baselines(y_true: list[bool]) -> dict:
    return {
        "always_flag": classification_metrics(y_true, [True] * len(y_true)),
        "never_flag": classification_metrics(y_true, [False] * len(y_true)),
    }


def evaluate_cases(cases: list[dict], predict) -> dict:
    """cases: dicts with 'expected' (list of category codes, [] = negative)."""
    y_true, y_pred, per_category = [], [], {}
    for case in cases:
        expected = set(case.get("expected", []))
        predicted = set(predict(case))
        y_true.append(bool(expected))
        y_pred.append(bool(predicted))
        for cat in expected | predicted:
            d = per_category.setdefault(cat, {"tp": 0, "fp": 0, "fn": 0})
            if cat in expected and cat in predicted:
                d["tp"] += 1
            elif cat in predicted:
                d["fp"] += 1
            else:
                d["fn"] += 1
    result = classification_metrics(y_true, y_pred)
    result["baselines"] = dumb_baselines(y_true)
    result["per_category"] = per_category
    result["n_cases"] = len(cases)
    result["n_negative"] = sum(1 for c in cases if not c.get("expected"))
    result["boundary"] = ("seed cases are self-made regression data; "
                          "metrics are not blind-test evidence")
    return result
