"""Model Cards and Datasheets generators (references 49-50).

Model Cards (arXiv:1810.03993) and Datasheets for Datasets
(arXiv:1803.09010) are disclosure formats: intended use, out-of-scope
use, evaluation conditions, per-group metrics, limitations, licence
-- bound to the artefact so numbers cannot be quoted away from their
conditions.

Honesty rules, enforced in code:

* A missing field renders as ``未填 (NOT_FILLED)``.  The generator
  never invents a use, a limitation, a licence or a number.
* Every metric carries its denominator.  A metric with no value
  renders ``NOT_RUN`` -- not 0, not an estimate.
* Completeness (whitepaper formula 5.10) counts only fields that are
  both filled *and* backed by an evidence reference:
  ``complete = |filled and evidenced| / |required|``.  Prose alone
  does not raise the score.
* Datasheet traceability (formula 5.11) is
  ``trace = N_traced / N_total``; unknown denominators give None.

``collect_repository_facts`` reads only what is actually in a
checkout -- file counts, the benchmark registry, the licence files
-- and ``repository_model_card`` / ``repository_datasheet`` build
cards from those facts, leaving everything the checkout does not
state as NOT_FILLED.  Counts are of files/registry entries, with
denominators; they measure disclosure surface, not model quality.
A complete card for a bad model is still a bad model: completeness
is disclosure quality, not a fairness or safety verdict.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

__all__ = [
    "NOT_FILLED",
    "Datasheet",
    "MetricEntry",
    "ModelCard",
    "collect_repository_facts",
    "render_datasheet",
    "render_model_card",
    "repository_datasheet",
    "repository_model_card",
]

SCHEMA_VERSION = "model_cards/1"
NOT_FILLED = "未填 (NOT_FILLED)"
NOT_RUN = "NOT_RUN"


@dataclass(frozen=True)
class MetricEntry:
    """One metric with its denominator.  ``value=None`` means the
    measurement was not run; it renders NOT_RUN, never 0."""

    name: str
    value: Optional[float] = None
    numerator: Optional[float] = None
    denominator: Optional[float] = None
    unit: str = ""
    note: str = ""

    def render(self) -> str:
        if self.value is None:
            shown = NOT_RUN
        else:
            shown = f"{self.value:g}{(' ' + self.unit) if self.unit else ''}"
        denom = ""
        if self.numerator is not None and self.denominator is not None:
            denom = f" ({self.numerator:g}/{self.denominator:g})"
        elif self.denominator is not None:
            denom = f" (denominator {self.denominator:g})"
        else:
            denom = " (denominator 未填)"
        note = f" -- {self.note}" if self.note else ""
        return f"{self.name}: {shown}{denom}{note}"


def _filled(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (tuple, list)):
        return len(value) > 0
    return True


def _render_field(label: str, value: Any) -> str:
    if not _filled(value):
        return f"- **{label}**: {NOT_FILLED}"
    if isinstance(value, (tuple, list)):
        items = "\n".join(f"  - {v}" for v in value)
        return f"- **{label}**:\n{items}"
    return f"- **{label}**: {value}"


def _completeness(required: Sequence[str], values: Mapping[str, Any],
                  evidence: Mapping[str, str]) -> tuple[float, int, int]:
    evidenced = sum(1 for name in required
                    if _filled(values.get(name)) and _filled(evidence.get(name)))
    return (evidenced / len(required) if required else 0.0,
            evidenced, len(required))


MODEL_CARD_REQUIRED = (
    "name", "version", "intended_use", "out_of_scope_use",
    "limitations", "ethical_considerations", "metrics",
    "not_run", "licence", "evaluation_data",
)

DATASHEET_REQUIRED = (
    "name", "motivation", "composition", "collection",
    "preprocessing", "intended_uses", "prohibited_uses",
    "distribution", "maintenance", "licence",
)


@dataclass(frozen=True)
class ModelCard:
    name: Optional[str] = None
    version: Optional[str] = None
    intended_use: Optional[str] = None
    out_of_scope_use: Optional[str] = None
    limitations: tuple[str, ...] = ()
    ethical_considerations: tuple[str, ...] = ()
    metrics: tuple[MetricEntry, ...] = ()
    not_run: tuple[str, ...] = ()
    licence: Optional[str] = None
    training_data: Optional[str] = None
    evaluation_data: Optional[str] = None
    fairness_notes: tuple[str, ...] = ()
    # field name -> evidence reference (path / URL / run id).  Only
    # filled+evidenced required fields count toward completeness.
    evidence: Mapping[str, str] = field(default_factory=dict)

    def _values(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in MODEL_CARD_REQUIRED}

    def completeness(self) -> tuple[float, int, int]:
        """(ratio, evidenced_fields, required_fields), formula 5.10."""
        return _completeness(MODEL_CARD_REQUIRED, self._values(), self.evidence)

    def missing_fields(self) -> tuple[str, ...]:
        return tuple(n for n in MODEL_CARD_REQUIRED
                     if not _filled(self._values()[n]))


@dataclass(frozen=True)
class Datasheet:
    name: Optional[str] = None
    motivation: Optional[str] = None
    composition: Optional[str] = None
    collection: Optional[str] = None
    preprocessing: Optional[str] = None
    intended_uses: tuple[str, ...] = ()
    prohibited_uses: tuple[str, ...] = ()
    distribution: Optional[str] = None
    maintenance: Optional[str] = None
    licence: Optional[str] = None
    record_count: Optional[int] = None
    traced_count: Optional[int] = None   # records with known source+licence
    privacy_notes: tuple[str, ...] = ()
    evidence: Mapping[str, str] = field(default_factory=dict)

    def _values(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in DATASHEET_REQUIRED}

    def completeness(self) -> tuple[float, int, int]:
        return _completeness(DATASHEET_REQUIRED, self._values(), self.evidence)

    def missing_fields(self) -> tuple[str, ...]:
        return tuple(n for n in DATASHEET_REQUIRED
                     if not _filled(self._values()[n]))

    def traceability(self) -> Optional[float]:
        """N_traced / N_total (formula 5.11); None if either count
        is unknown or the total is zero -- never assumed 1.0."""
        if self.record_count is None or self.traced_count is None \
                or self.record_count == 0:
            return None
        if not (0 <= self.traced_count <= self.record_count):
            raise ValueError("traced_count must be within [0, record_count]")
        return self.traced_count / self.record_count


def render_model_card(card: ModelCard) -> str:
    ratio, evidenced, required = card.completeness()
    lines = [
        f"# Model Card: {card.name or NOT_FILLED}",
        "",
        "> Disclosure document, not a quality verdict. Missing fields "
        f"are marked {NOT_FILLED}; unrun metrics are {NOT_RUN}. "
        "Nothing here is filled in by guesswork.",
        "",
        _render_field("Version", card.version),
        _render_field("Intended use 用途", card.intended_use),
        _render_field("Out-of-scope use 不適用情境", card.out_of_scope_use),
        _render_field("Training data", card.training_data),
        _render_field("Evaluation data", card.evaluation_data),
        _render_field("Licence 授權", card.licence),
        "",
        "## Metrics 指標（含分母）",
        "",
    ]
    if card.metrics:
        lines += [f"- {m.render()}" for m in card.metrics]
    else:
        lines.append(f"- {NOT_FILLED}")
    lines += ["", "## Limitations 限制", "",
              _render_field("Limitations", card.limitations),
              _render_field("Ethical considerations",
                            card.ethical_considerations),
              _render_field("Fairness notes", card.fairness_notes),
              "", f"## {NOT_RUN} 清單", ""]
    if card.not_run:
        lines += [f"- {item}: {NOT_RUN}" for item in card.not_run]
    else:
        lines.append(f"- {NOT_FILLED}（未申報不等於全部已跑）")
    lines += ["", "## Disclosure completeness 揭露完整度", "",
              f"- complete = {evidenced}/{required} = {ratio:.3f} "
              "(filled AND evidence-backed required fields; "
              "prose without evidence does not count)",
              f"- missing fields: "
              f"{', '.join(card.missing_fields()) or 'none'}",
              ""]
    return "\n".join(lines)


def render_datasheet(sheet: Datasheet) -> str:
    ratio, evidenced, required = sheet.completeness()
    trace = sheet.traceability()
    trace_shown = (f"{sheet.traced_count}/{sheet.record_count} = {trace:.3f}"
                   if trace is not None else NOT_FILLED)
    lines = [
        f"# Datasheet: {sheet.name or NOT_FILLED}",
        "",
        "> Disclosure document, not a data-quality verdict. Missing "
        f"fields are marked {NOT_FILLED}; nothing is filled in by "
        "guesswork.",
        "",
        _render_field("Motivation 動機", sheet.motivation),
        _render_field("Composition 組成", sheet.composition),
        _render_field("Collection 收集過程", sheet.collection),
        _render_field("Preprocessing 預處理", sheet.preprocessing),
        _render_field("Intended uses 預期用途", sheet.intended_uses),
        _render_field("Prohibited uses 禁止用途", sheet.prohibited_uses),
        _render_field("Distribution 發布方式", sheet.distribution),
        _render_field("Maintenance 維護", sheet.maintenance),
        _render_field("Licence 授權", sheet.licence),
        _render_field("Privacy notes", sheet.privacy_notes),
        "",
        "## Counts and traceability 數量與可追溯率",
        "",
        f"- record_count: {sheet.record_count if sheet.record_count is not None else NOT_FILLED}",
        f"- traced_count (known source + licence): "
        f"{sheet.traced_count if sheet.traced_count is not None else NOT_FILLED}",
        f"- trace = N_traced/N_total: {trace_shown}",
        "",
        "## Disclosure completeness 揭露完整度",
        "",
        f"- complete = {evidenced}/{required} = {ratio:.3f} "
        "(filled AND evidence-backed required fields)",
        f"- missing fields: {', '.join(sheet.missing_fields()) or 'none'}",
        "",
    ]
    return "\n".join(lines)


# ------------------------------------------------- repository-true numbers

def _count_files(root: Path, subdir: str, pattern: str) -> Optional[int]:
    base = root / subdir
    if not base.is_dir():
        return None
    return sum(1 for p in base.rglob(pattern)
               if "__pycache__" not in p.parts)


def collect_repository_facts(root: str | Path) -> dict[str, Any]:
    """Read only what a checkout actually contains.  Anything absent
    is None (rendered NOT_FILLED downstream), never estimated.

    Benchmark NOT_RUN entries are registry entries with no
    ``result_path`` -- the same rule benchmarks/REPORT.md uses.
    Licence strings are reported only when the licence files say so.
    """
    root = Path(root)
    facts: dict[str, Any] = {"root": str(root)}

    pyproject = root / "pyproject.toml"
    facts["project_name"] = facts["project_version"] = None
    facts["project_description"] = facts["code_licence"] = None
    if pyproject.is_file():
        text = pyproject.read_text(encoding="utf-8", errors="replace")
        for key, field_name in (("name", "project_name"),
                                ("version", "project_version"),
                                ("description", "project_description")):
            m = re.search(rf'^{key}\s*=\s*"([^"]*)"', text, re.M)
            if m:
                facts[field_name] = m.group(1)
        m = re.search(r'license\s*=\s*\{\s*text\s*=\s*"([^"]*)"', text)
        if m and (root / "LICENSE").is_file():
            facts["code_licence"] = m.group(1)
    docs_licence = root / "docs" / "LICENSE-CC-BY-4.0.md"
    facts["docs_licence"] = ("CC BY 4.0 (docs/LICENSE-CC-BY-4.0.md)"
                             if docs_licence.is_file() else None)

    facts["package_modules"] = _count_files(root, "ethiccaculate", "*.py")
    facts["test_files"] = _count_files(root, "tests", "test_*.py")
    facts["docs_files"] = _count_files(root, "docs", "*.md")

    facts["benchmark_entries"] = facts["benchmark_with_results"] = None
    facts["benchmark_not_run"] = None
    registry = root / "benchmarks" / "registry.json"
    if registry.is_file():
        try:
            entries = json.loads(registry.read_text(encoding="utf-8"))["entries"]
        except (ValueError, KeyError, TypeError):
            entries = None
        if isinstance(entries, list):
            with_results = [e for e in entries if e.get("result_path")]
            facts["benchmark_entries"] = len(entries)
            facts["benchmark_with_results"] = len(with_results)
            facts["benchmark_not_run"] = tuple(
                str(e.get("id") or e.get("name") or "?")
                for e in entries if not e.get("result_path"))
    return facts


def repository_model_card(root: str | Path, *,
                          intended_use: Optional[str] = None,
                          out_of_scope_use: Optional[str] = None,
                          limitations: Sequence[str] = (),
                          ) -> ModelCard:
    """A card whose numbers come from the checkout itself.  Use /
    scope / limitations are the caller's to state; left empty they
    render NOT_FILLED rather than being composed here."""
    f = collect_repository_facts(root)
    metrics: list[MetricEntry] = []
    if f["benchmark_entries"] is not None:
        metrics.append(MetricEntry(
            "benchmark suites with a registered result file",
            value=(f["benchmark_with_results"] / f["benchmark_entries"]
                   if f["benchmark_entries"] else None),
            numerator=f["benchmark_with_results"],
            denominator=f["benchmark_entries"],
            note="registry entries; NOT_RUN entries are listed below, "
                 "not scored as 0"))
    for label, key in (("package modules (ethiccaculate/*.py)",
                        "package_modules"),
                       ("test files (tests/test_*.py)", "test_files"),
                       ("docs files (docs/**/*.md)", "docs_files")):
        metrics.append(MetricEntry(label, value=f[key],
                                   denominator=f[key],
                                   note="file count in this checkout"))
    licence = f["code_licence"]
    if licence and f["docs_licence"]:
        licence = f"code {licence}; documentation {f['docs_licence']}"
    evidence = {}
    if f["project_name"]:
        evidence["name"] = "pyproject.toml"
    if f["project_version"]:
        evidence["version"] = "pyproject.toml"
    if metrics:
        evidence["metrics"] = "benchmarks/registry.json + file counts"
    if f["benchmark_not_run"] is not None:
        evidence["not_run"] = "benchmarks/registry.json"
    if licence:
        evidence["licence"] = "LICENSE / pyproject.toml"
    return ModelCard(
        name=f["project_name"], version=f["project_version"],
        intended_use=intended_use, out_of_scope_use=out_of_scope_use,
        limitations=tuple(limitations),
        metrics=tuple(metrics),
        not_run=tuple(f["benchmark_not_run"] or ()),
        licence=licence,
        evaluation_data=("benchmarks/registry.json entries"
                         if f["benchmark_entries"] is not None else None),
        evidence=evidence)


def repository_datasheet(root: str | Path, *,
                         name: Optional[str] = None,
                         motivation: Optional[str] = None,
                         ) -> Datasheet:
    """Datasheet for the checkout's benchmark registry as a dataset:
    composition from registry counts; provenance fields the registry
    does not state stay NOT_FILLED, and traceability stays unknown
    (per-record source/licence was not counted, so no ratio is
    claimed)."""
    f = collect_repository_facts(root)
    composition = None
    if f["benchmark_entries"] is not None:
        composition = (f"{f['benchmark_entries']} registered benchmark "
                       f"suites, {f['benchmark_with_results']} with a "
                       f"result file, "
                       f"{len(f['benchmark_not_run'] or ())} NOT_RUN "
                       f"(benchmarks/registry.json)")
    evidence = {}
    if composition:
        evidence["composition"] = "benchmarks/registry.json"
    if f["code_licence"]:
        evidence["licence"] = "LICENSE / pyproject.toml"
    return Datasheet(
        name=name or (f"{f['project_name']} benchmark registry"
                      if f["project_name"] else None),
        motivation=motivation, composition=composition,
        licence=f["code_licence"],
        record_count=f["benchmark_entries"],
        traced_count=None,  # not counted per record; do not invent
        evidence=evidence)
