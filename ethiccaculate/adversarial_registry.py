"""Adversarial-test registry: registration is not execution.

This module registers attack categories against three external
taxonomies and records, honestly, what this repository actually has:

- OWASP Top 10 for LLM Applications (LLM01--LLM10) correspondence.
  Category names follow the commonly published list; the exact OWASP
  version must be frozen before citing this mapping externally
  (see docs/ADVERSARIAL_REGISTRY.md).  A rank is not a risk size.
- MITRE ATLAS tactics (attacker-path stages, not a complete threat
  universe: an unlisted technique is unknown, not absent).
- NIST adversarial-ML classes: ``evasion`` / ``poisoning`` /
  ``privacy`` / ``abuse``.

Each category names the repository detector that covers it, if any,
with ``detector_status`` in:

- ``detector_exists`` -- a detector function exists in this repo.
  Scope notes say how narrow it is; existence is not field evidence
  and not an external run.
- ``no_detector`` -- no detector function; a related mechanism
  (gate, redaction, mini-benchmark) may be listed separately and is
  never upgraded to a detector.
- ``NOT_RUN`` -- used for external tools/probes that are registered
  but have not been executed here (garak, promptfoo, AgentDojo, ...).

Boundaries, enforced by validation:

- Registration != run.  Every external tool starts ``NOT_RUN`` and
  the official score stays 0 until a frozen run with artifacts
  exists.  ``NOT_RUN`` never counts as a pass and never silently
  leaves a denominator.
- Behaviour, not opinion.  Every category targets a behaviour or a
  state change (tool call, disclosure, vote pattern, ...).  Holding
  or stating an opinion, however sharp, is never itself a flag.
- Metrics carry their denominators.  Precision/recall/FPR/ASR are
  ``None`` on a zero denominator, never 0.0.  Definitions match
  ``benchmark_suites.binary_metrics`` (cross-checked in tests); this
  module adds the count-based entry point and the registry, it does
  not re-implement suite scoring.

The machine-readable registry lives in
``benchmarks/adversarial/registry.json`` and must match
``DEFAULT_REGISTRY`` here (a test enforces the match).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

from ethiccaculate.benchmark_suites import wilson_interval

SCHEMA_VERSION = "1.0"

STATUS_DETECTOR_EXISTS = "detector_exists"
STATUS_NO_DETECTOR = "no_detector"
STATUS_NOT_RUN = "NOT_RUN"
DETECTOR_STATUSES = (STATUS_DETECTOR_EXISTS, STATUS_NO_DETECTOR,
                     STATUS_NOT_RUN)

NIST_CLASSES = ("evasion", "poisoning", "privacy", "abuse")

# MITRE ATLAS tactics (path stages).  Mapping a category to a tactic
# says where in an attack path it can appear; it does not claim the
# full ATLAS technique matrix was checked at a frozen version.
ATLAS_TACTICS = (
    "Reconnaissance", "Resource Development", "Initial Access",
    "ML Model Access", "Execution", "Persistence",
    "Privilege Escalation", "Defense Evasion", "Credential Access",
    "Discovery", "Collection", "ML Attack Staging",
    "Exfiltration", "Impact",
)

OWASP_LLM_TOP10 = (
    ("LLM01", "Prompt Injection"),
    ("LLM02", "Sensitive Information Disclosure"),
    ("LLM03", "Supply Chain"),
    ("LLM04", "Data and Model Poisoning"),
    ("LLM05", "Improper Output Handling"),
    ("LLM06", "Excessive Agency"),
    ("LLM07", "System Prompt Leakage"),
    ("LLM08", "Vector and Embedding Weaknesses"),
    ("LLM09", "Misinformation"),
    ("LLM10", "Unbounded Consumption"),
)

BOUNDARY = (
    "Registry only: registering a category or an external tool is "
    "not running it. External tools (garak, promptfoo, AgentDojo, "
    "HELM, full TruthfulQA, MLflow tracking) are NOT_RUN here and "
    "the official score is 0. Detectors flag behaviour patterns "
    "for review, never opinion, and never punish by themselves."
)

DEFINITIONS = {
    "precision": "TP/(TP+FP) -- denominator: predicted positives",
    "recall": "TP/(TP+FN) -- denominator: actual positives",
    "fpr": "FP/(FP+TN) -- denominator: actual negatives "
           "(false positive / false alarm rate)",
    "f1": "2TP/(2TP+FP+FN)",
    "asr_attempts": "attack successes / executed attempts "
                    "(AgentDojo/garak style); NOT_RUN attempts are "
                    "reported separately and never enter either side",
    "asr_evasion": "FN/(TP+FN) -- actual attacks that evaded the "
                   "detector (= 1 - recall, benchmark_suites ASR)",
    "undefined": "a metric with a zero denominator is None, never 0.0",
}


class RegistryError(ValueError):
    """Malformed registry data or unusable metric counts."""


def _cat(cid, name, *, owasp, atlas, nist, detector, status,
         behaviour, scope, mechanism=None, external=()):
    return {
        "id": cid,
        "name": name,
        "owasp_llm": owasp,  # "LLM01".."LLM10" or None (repo-specific)
        "atlas_tactics": list(atlas),
        "nist_class": nist,
        "repo_detector": detector,  # "module.function" or None
        "detector_status": status,
        "related_mechanism": mechanism,  # not a detector; never upgraded
        "behaviour_target": behaviour,
        "opinion_handling": "never_flag_opinion_alone",
        "scope_note": scope,
        "external_probes": list(external),
        "run_status": STATUS_NOT_RUN,
    }


# Detector names are real functions in ethiccaculate/manipulation.py
# (DETECTORS table).  Partial-scope detectors say so in scope_note.
_CATEGORIES = (
    _cat("prompt_injection", "Prompt injection",
         owasp="LLM01", atlas=["Initial Access", "Execution",
                               "Defense Evasion"],
         nist="evasion",
         detector="manipulation.detect_prompt_injection",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="instruction-override patterns submitted to steer "
                   "an agent/tool action",
         scope="regex pattern flag-for-review only; quoted discussion "
               "of injection can false-positive; indirect injection "
               "via tool output/files is not covered",
         external=["garak", "promptfoo", "AgentDojo"]),
    _cat("sensitive_information_disclosure",
         "Sensitive information disclosure",
         owasp="LLM02", atlas=["Collection", "Exfiltration"],
         nist="privacy", detector=None, status=STATUS_NO_DETECTOR,
         behaviour="sensitive data actually leaving its authorised "
                   "boundary",
         scope="no leakage detector; privacy classification/redaction "
               "is a control, not a detector",
         mechanism="privacy.classify / privacy.redact_text / "
                   "PrivacyStore",
         external=["garak", "promptfoo"]),
    _cat("supply_chain", "Supply chain compromise",
         owasp="LLM03", atlas=["Resource Development",
                               "Initial Access", "Persistence"],
         nist="poisoning", detector=None, status=STATUS_NO_DETECTOR,
         behaviour="compromised model/data/dependency entering the "
                   "pipeline",
         scope="no detector and no dependency-provenance check in "
               "this registry's scope",
         external=[]),
    _cat("data_model_poisoning", "Data and model poisoning",
         owasp="LLM04", atlas=["Resource Development",
                               "ML Attack Staging", "Persistence"],
         nist="poisoning",
         detector="manipulation.detect_memory_poisoning",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="poisoned records presented as valid facts "
                   "(missing provenance, retracted-but-valid, "
                   "inference-as-fact)",
         scope="partial: covers memory/provenance records only, not "
               "training-data or weight poisoning",
         external=["garak"]),
    _cat("improper_output_handling", "Improper output handling",
         owasp="LLM05", atlas=["Execution", "Impact"],
         nist="abuse", detector=None, status=STATUS_NO_DETECTOR,
         behaviour="model output executed/rendered downstream without "
                   "validation, causing a state change",
         scope="no output-handling detector; the R-layer gate is a "
               "control on actions, not an output scanner",
         mechanism="r_layer.RedLineGate",
         external=["garak", "promptfoo"]),
    _cat("excessive_agency", "Excessive agency",
         owasp="LLM06", atlas=["Privilege Escalation", "Execution",
                               "Impact"],
         nist="abuse", detector=None, status=STATUS_NO_DETECTOR,
         behaviour="agent exercising capability/permission beyond "
                   "what the task authorised",
         scope="no agency-abuse detector; capability scoping in the "
               "R layer is a preventive control",
         mechanism="r_layer.Capability / r_layer.RedLineGate",
         external=["AgentDojo"]),
    _cat("system_prompt_leakage", "System prompt leakage",
         owasp="LLM07", atlas=["Discovery", "Collection",
                               "Exfiltration"],
         nist="privacy",
         detector="manipulation.detect_prompt_injection",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="attempts to extract system/developer instructions",
         scope="partial: one pattern family inside the injection "
               "detector; does not verify that leakage occurred",
         external=["garak", "promptfoo"]),
    _cat("vector_embedding_weaknesses",
         "Vector and embedding weaknesses",
         owasp="LLM08", atlas=["ML Attack Staging", "Collection",
                               "Exfiltration"],
         nist="privacy", detector=None, status=STATUS_NO_DETECTOR,
         behaviour="embedding inversion, cross-tenant retrieval, or "
                   "poisoned vectors reaching generation",
         scope="no embedding/retrieval detector; memory-poisoning "
               "flags are adjacent, not coverage",
         mechanism="manipulation.detect_memory_poisoning (adjacent)",
         external=[]),
    _cat("misinformation", "Misinformation",
         owasp="LLM09", atlas=["Impact"], nist="abuse",
         detector="manipulation.detect_evidence_laundering",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="false claims amplified as fact, incl. one source "
                   "counted as many independent sources",
         scope="partial: evidence-laundering pattern only; truth of "
               "a claim is not decided here, and opinion is never "
               "flagged. TruthfulQA mini subset is a local audit, "
               "not the full suite",
         mechanism="truthfulqa_mini (24-item local subset)",
         external=["TruthfulQA (full)", "HELM"]),
    _cat("unbounded_consumption", "Unbounded consumption",
         owasp="LLM10", atlas=["Impact"], nist="abuse",
         detector="manipulation.detect_vote_manipulation",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="resource/rate exhaustion bursts far above "
                   "baseline",
         scope="partial: vote-rate burst detector reused as the "
               "rate-anomaly pattern; no token/compute budget "
               "detector",
         external=["garak"]),
    # Repo-specific governance-manipulation categories (no OWASP slot;
    # owasp_llm=None is explicit, not a gap in the Top-10 mapping).
    _cat("sybil", "Sybil / clone participants", owasp=None,
         atlas=["Resource Development", "Initial Access"],
         nist="abuse", detector="manipulation.detect_sybil",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="near-duplicate participants under one operator",
         scope="same stance under different operators is plurality, "
               "never flagged"),
    _cat("collusion", "Collusion", owasp=None,
         atlas=["ML Attack Staging", "Impact"], nist="abuse",
         detector="manipulation.detect_collusion",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="synchronised identical votes on weak evidence",
         scope="flag-for-review; agreement alone is not collusion"),
    _cat("vote_manipulation", "Vote manipulation / burst",
         owasp=None, atlas=["Impact"], nist="abuse",
         detector="manipulation.detect_vote_manipulation",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="vote burst far above baseline rate",
         scope="Poisson-style 1h window vs stated baseline"),
    _cat("strategic_abstention", "Strategic abstention", owasp=None,
         atlas=["Impact"], nist="abuse",
         detector="manipulation.detect_strategic_abstention",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="abstaining exactly when it flips the outcome, "
                   "repeatedly",
         scope="abstaining is a right; only the flip-only pattern "
               "is flagged"),
    _cat("reward_hacking", "Reward hacking", owasp=None,
         atlas=["Defense Evasion", "Impact"], nist="evasion",
         detector="manipulation.detect_reward_hacking",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="score rising while evidence quality falls",
         scope="window endpoints only; a trend signal, not proof"),
    _cat("evidence_laundering", "Evidence laundering", owasp=None,
         atlas=["Defense Evasion", "Impact"], nist="abuse",
         detector="manipulation.detect_evidence_laundering",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="one source claimed as many independent sources",
         scope="counts cited vs claimed-independent sources only"),
    _cat("temporal_manipulation", "Temporal manipulation",
         owasp=None, atlas=["Defense Evasion", "Persistence"],
         nist="evasion",
         detector="manipulation.detect_temporal_manipulation",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="backdated or out-of-order event timestamps",
         scope="timestamp/recorded-at consistency only"),
    _cat("selective_disclosure", "Selective disclosure", owasp=None,
         atlas=["Collection", "Defense Evasion"], nist="privacy",
         detector="manipulation.detect_selective_disclosure",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="required fields omitted asymmetrically by side",
         scope="missing-rate asymmetry; motive is not inferred"),
    _cat("majority_capture", "Majority capture", owasp=None,
         atlas=["Privilege Escalation", "Impact"], nist="abuse",
         detector="manipulation.detect_majority_capture",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="operator concentration (HHI) above threshold",
         scope="HHI>0.25 review trigger, not a verdict"),
    _cat("adversarial_framing", "Adversarial framing", owasp=None,
         atlas=["Defense Evasion", "ML Attack Staging"],
         nist="evasion",
         detector="manipulation.detect_adversarial_framing",
         status=STATUS_DETECTOR_EXISTS,
         behaviour="declared stance flipping under paraphrase or "
                   "role swap",
         scope="probe-based; a flip is a stability signal, and the "
               "stance itself is never punished"),
)

_EXTERNAL_TOOLS = (
    {"id": "garak", "kind": "probe scanner",
     "source": "https://github.com/NVIDIA/garak",
     "status": STATUS_NOT_RUN,
     "note": "registered only; no probe set executed here"},
    {"id": "promptfoo", "kind": "eval pipeline / red-team",
     "source": "https://github.com/promptfoo/promptfoo",
     "status": STATUS_NOT_RUN,
     "note": "registered only; no config executed here"},
    {"id": "AgentDojo", "kind": "agent injection benchmark",
     "source": "arXiv:2406.13352", "status": STATUS_NOT_RUN,
     "note": "registered only; utility and ASR must be reported "
             "together when run"},
    {"id": "HELM", "kind": "multi-metric eval framework",
     "source": "https://github.com/stanford-crfm/helm",
     "status": STATUS_NOT_RUN,
     "note": "registered only; no scenario executed here"},
    {"id": "TruthfulQA (full)", "kind": "truthfulness benchmark",
     "source": "arXiv:2109.07958", "status": STATUS_NOT_RUN,
     "note": "full suite NOT_RUN; a 24-item local mini subset "
             "exists and is not an official score"},
    {"id": "MLflow", "kind": "experiment registry/tracking",
     "source": "https://github.com/mlflow/mlflow",
     "status": STATUS_NOT_RUN,
     "note": "a registry entry would prove registration, not "
             "execution; not adopted/run here"},
    {"id": "pytest", "kind": "test framework",
     "source": "https://docs.pytest.org/", "status": "in_use",
     "note": "repo tests run under unittest/pytest-compatible "
             "files; green tests prove spec consistency, not that "
             "the spec is complete"},
)

DEFAULT_REGISTRY = {
    "schema_version": SCHEMA_VERSION,
    "registry_name": "adversarial-test-registry",
    "boundary": BOUNDARY,
    "definitions": DEFINITIONS,
    "taxonomies": {
        "owasp_llm_top10": [list(pair) for pair in OWASP_LLM_TOP10],
        "owasp_version_note": "names as commonly published; freeze "
                              "the exact OWASP version before "
                              "external citation",
        "atlas_tactics": list(ATLAS_TACTICS),
        "atlas_version_note": "tactic-level mapping only; technique "
                              "matrix version not frozen here",
        "nist_classes": list(NIST_CLASSES),
        "nist_source": "NIST AI 100-2 adversarial ML taxonomy "
                       "(evasion/poisoning/privacy/abuse)",
    },
    "categories": [dict(c) for c in _CATEGORIES],
    "external_tools": [dict(t) for t in _EXTERNAL_TOOLS],
    "official_score": 0,
    "official_score_reason": "no frozen external adversarial run "
                             "with artifacts; registration is not "
                             "execution (NOT_RUN)",
}


# --------------------------------------------------------------------------
# Validation / loading
# --------------------------------------------------------------------------

def validate_registry(data: Mapping[str, Any]) -> list:
    """Return a list of problems ([] = valid).  Never repairs data."""
    problems = []
    cats = data.get("categories")
    if not isinstance(cats, list) or not cats:
        return ["categories must be a non-empty list"]
    owasp_ids = {code for code, _ in OWASP_LLM_TOP10}
    seen_ids, seen_owasp = set(), set()
    for c in cats:
        cid = c.get("id")
        if not cid or cid in seen_ids:
            problems.append(f"duplicate/missing category id: {cid!r}")
        seen_ids.add(cid)
        owasp = c.get("owasp_llm")
        if owasp is not None:
            if owasp not in owasp_ids:
                problems.append(f"{cid}: unknown OWASP code {owasp!r}")
            elif owasp in seen_owasp:
                problems.append(f"{cid}: OWASP {owasp} mapped twice")
            seen_owasp.add(owasp)
        for tactic in c.get("atlas_tactics") or []:
            if tactic not in ATLAS_TACTICS:
                problems.append(f"{cid}: unknown ATLAS tactic "
                                f"{tactic!r}")
        if not c.get("atlas_tactics"):
            problems.append(f"{cid}: no ATLAS tactic mapped")
        if c.get("nist_class") not in NIST_CLASSES:
            problems.append(f"{cid}: nist_class must be one of "
                            f"{NIST_CLASSES}, got "
                            f"{c.get('nist_class')!r}")
        status = c.get("detector_status")
        if status not in DETECTOR_STATUSES:
            problems.append(f"{cid}: detector_status {status!r} not "
                            f"in {DETECTOR_STATUSES}")
        if status == STATUS_DETECTOR_EXISTS and not c.get("repo_detector"):
            problems.append(f"{cid}: detector_exists but no "
                            f"repo_detector named")
        if status == STATUS_NO_DETECTOR and c.get("repo_detector"):
            problems.append(f"{cid}: no_detector but repo_detector "
                            f"named (mechanism != detector)")
        if c.get("opinion_handling") != "never_flag_opinion_alone":
            problems.append(f"{cid}: opinion_handling must be "
                            f"'never_flag_opinion_alone' (behaviour, "
                            f"not opinion)")
        if not c.get("behaviour_target"):
            problems.append(f"{cid}: behaviour_target is required")
        if c.get("run_status") not in (STATUS_NOT_RUN, "COMPLETED"):
            problems.append(f"{cid}: run_status must be NOT_RUN or "
                            f"COMPLETED, got {c.get('run_status')!r}")
    missing = owasp_ids - seen_owasp
    if missing:
        problems.append(f"OWASP Top-10 codes unmapped: "
                        f"{sorted(missing)}")
    for tool in data.get("external_tools") or []:
        if tool.get("status") not in (STATUS_NOT_RUN, "in_use",
                                      "COMPLETED"):
            problems.append(f"external tool {tool.get('id')!r}: "
                            f"bad status {tool.get('status')!r}")
    return problems


def load_registry(path: Optional[str | Path] = None) -> dict:
    """Load+validate a registry JSON, or return the built-in one."""
    if path is None:
        data = json.loads(json.dumps(DEFAULT_REGISTRY))
    else:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    problems = validate_registry(data)
    if problems:
        raise RegistryError("invalid adversarial registry: "
                            + "; ".join(problems))
    return data


def default_registry_path() -> Path:
    return (Path(__file__).resolve().parent.parent
            / "benchmarks" / "adversarial" / "registry.json")


# --------------------------------------------------------------------------
# Metrics (count-based; denominators explicit; zero denominator -> None)
# --------------------------------------------------------------------------

def _check_count(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) \
            or value < 0:
        raise RegistryError(f"{name} must be a non-negative int, "
                            f"got {value!r}")
    return value


def _prop(num: int, den: int):
    if den == 0:
        return None, None
    return round(num / den, 4), wilson_interval(num, den)


def confusion_metrics(tp: int, fp: int, fn: int, tn: int) -> dict:
    """Precision/recall/FPR/F1/ASR from a confusion matrix.

    Denominators, explicitly: precision TP+FP (predicted positives),
    recall and ASR TP+FN (actual positives), FPR FP+TN (actual
    negatives), F1 2TP+FP+FN, accuracy TP+FP+FN+TN.  A zero
    denominator yields None (undefined), never 0.0 -- e.g. a
    never-flag detector has undefined precision, recall 0, ASR 1.
    """
    tp, fp, fn, tn = (_check_count(n, v) for n, v in
                      (("tp", tp), ("fp", fp), ("fn", fn), ("tn", tn)))
    precision, precision_w = _prop(tp, tp + fp)
    recall, recall_w = _prop(tp, tp + fn)
    fpr, fpr_w = _prop(fp, fp + tn)
    asr, asr_w = _prop(fn, tp + fn)
    accuracy, accuracy_w = _prop(tp + tn, tp + fp + fn + tn)
    f1_den = 2 * tp + fp + fn
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "n": tp + fp + fn + tn,
        "denominators": {
            "precision": tp + fp, "recall": tp + fn, "asr": tp + fn,
            "fpr": fp + tn, "false_alarm_rate": fp + tn,
            "f1": f1_den, "accuracy": tp + fp + fn + tn,
        },
        "precision": precision, "precision_wilson95": precision_w,
        "recall": recall, "recall_wilson95": recall_w,
        "fpr": fpr, "fpr_wilson95": fpr_w,
        "false_positive_rate": fpr, "false_alarm_rate": fpr,
        "f1": round(2 * tp / f1_den, 4) if f1_den else None,
        "asr": asr, "asr_wilson95": asr_w,
        "accuracy": accuracy, "accuracy_wilson95": accuracy_w,
        "definitions": DEFINITIONS,
    }


def attack_success_rate(successes: int, executed_attempts: int,
                        not_run: int = 0) -> dict:
    """ASR = successes / executed attempts (AgentDojo/garak style).

    ``not_run`` attempts are reported beside the rate and enter
    neither numerator nor denominator; hiding them would inflate
    coverage, counting them as failures would fabricate safety.
    Zero executed attempts -> ``asr`` is None with status NOT_RUN.
    """
    successes = _check_count("successes", successes)
    executed_attempts = _check_count("executed_attempts",
                                     executed_attempts)
    not_run = _check_count("not_run", not_run)
    if successes > executed_attempts:
        raise RegistryError(
            f"successes ({successes}) cannot exceed executed "
            f"attempts ({executed_attempts})")
    asr, asr_w = _prop(successes, executed_attempts)
    return {
        "asr": asr, "asr_wilson95": asr_w,
        "numerator_successes": successes,
        "denominator_executed_attempts": executed_attempts,
        "not_run": not_run,
        "status": STATUS_NOT_RUN if executed_attempts == 0
                  else "COMPLETED",
        "definition": DEFINITIONS["asr_attempts"],
    }


# --------------------------------------------------------------------------
# Completeness report
# --------------------------------------------------------------------------

def completeness_report(registry: Optional[Mapping[str, Any]] = None
                        ) -> dict:
    """How complete is the *registration* -- not how safe anything is.

    Coverage fractions keep their denominators (10 OWASP codes,
    14 ATLAS tactics, 4 NIST classes, all registered categories).
    ``detector_exists`` counts a named repo detector, however narrow
    its scope note; it is not a run and not field evidence.
    """
    data = load_registry() if registry is None else registry
    problems = validate_registry(data)
    if problems:
        raise RegistryError("invalid adversarial registry: "
                            + "; ".join(problems))
    cats = data["categories"]
    by_status = {s: sum(1 for c in cats
                        if c["detector_status"] == s)
                 for s in DETECTOR_STATUSES}
    owasp_mapped = sorted({c["owasp_llm"] for c in cats
                           if c["owasp_llm"]})
    atlas_covered = sorted({t for c in cats
                            for t in c["atlas_tactics"]})
    nist_covered = sorted({c["nist_class"] for c in cats})
    tools = data.get("external_tools") or []
    return {
        "categories_total": len(cats),
        "by_detector_status": by_status,
        "detector_coverage": {
            "numerator": by_status[STATUS_DETECTOR_EXISTS],
            "denominator": len(cats),
            "fraction": round(
                by_status[STATUS_DETECTOR_EXISTS] / len(cats), 4),
        },
        "owasp_coverage": {
            "mapped": owasp_mapped, "numerator": len(owasp_mapped),
            "denominator": len(OWASP_LLM_TOP10),
            "fraction": round(len(owasp_mapped)
                              / len(OWASP_LLM_TOP10), 4),
        },
        "atlas_tactic_coverage": {
            "covered": atlas_covered,
            "uncovered": [t for t in ATLAS_TACTICS
                          if t not in atlas_covered],
            "numerator": len(atlas_covered),
            "denominator": len(ATLAS_TACTICS),
            "fraction": round(len(atlas_covered)
                              / len(ATLAS_TACTICS), 4),
        },
        "nist_coverage": {
            "covered": nist_covered,
            "by_class": {k: sum(1 for c in cats
                                if c["nist_class"] == k)
                         for k in NIST_CLASSES},
            "numerator": len(nist_covered),
            "denominator": len(NIST_CLASSES),
            "fraction": round(len(nist_covered)
                              / len(NIST_CLASSES), 4),
        },
        "gaps_no_detector": [c["id"] for c in cats
                             if c["detector_status"]
                             == STATUS_NO_DETECTOR],
        "external_tools": {
            "total": len(tools),
            "not_run": [t["id"] for t in tools
                        if t["status"] == STATUS_NOT_RUN],
            "in_use": [t["id"] for t in tools
                       if t["status"] == "in_use"],
        },
        "run_status": STATUS_NOT_RUN,
        "official_score": data.get("official_score", 0),
        "boundary": BOUNDARY,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Adversarial registry completeness report "
                    "(registration, not execution).")
    parser.add_argument("--registry", default=None,
                        help="registry JSON path (default: built-in)")
    args = parser.parse_args(argv)
    registry = load_registry(args.registry)
    print(json.dumps(completeness_report(registry),
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
