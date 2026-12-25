#!/usr/bin/env python3
"""Benchmark report + homepage score-wall generator (stdlib only).

Reads benchmarks/registry.json plus each entry's result JSON and renders:

  benchmarks/REPORT.md               human-readable report
  docs/assets/benchmark-wall.svg     black/gold score wall for the homepage
                                     (palette matches docs/assets/banner.svg)

Honesty rules, enforced here rather than by convention:

- Every number is read verbatim from a result JSON named in the registry.
  Nothing is computed, averaged, rounded up, or estimated by this tool
  (formatting trims trailing zeros only).
- An entry with no result file, a missing/null/non-numeric metric, or a
  result whose status is NOT_RUN renders as NOT_RUN -- never as 0, never
  as a blank that could be read as a score, and with a warning recorded
  in the report.
- A registered cases file that is missing or unparseable is a hard
  error: the tool refuses to render a wall it cannot verify.
- If a result's summary.case_count disagrees with the registered cases
  file, the mismatch is reported as a warning next to the number.

Usage:
  python3 tools/benchmark_report.py           # render report + wall
  python3 tools/benchmark_report.py --check   # validate; fail if outputs stale
"""
from __future__ import annotations

import argparse
import html
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = ROOT / "benchmarks" / "registry.json"
DEFAULT_REPORT = ROOT / "benchmarks" / "REPORT.md"
DEFAULT_WALL = ROOT / "docs" / "assets" / "benchmark-wall.svg"

NOT_RUN = "NOT_RUN"

# Palette copied from docs/assets/banner.svg (black/gold homepage banner).
BG0, BG1 = "#05070f", "#0d1430"
GOLD, GOLD_BRIGHT, GOLD_PALE = "#c9a227", "#ffd76a", "#f5d97a"
CARD, INK, MUTED = "#0a0f22", "#e8ecff", "#8a93b8"


class RegistryError(Exception):
    pass


def _dig(data, dotted: str):
    """Follow a dotted path through dicts (and numeric list indices)."""
    cur = data
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None, False
    return cur, True


def _is_number(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def fmt_number(value) -> str:
    """Verbatim value, trailing zeros trimmed (1.0 stays '1.0', not '1')."""
    if isinstance(value, int):
        return str(value)
    text = f"{value:.6f}".rstrip("0")
    return text + "0" if text.endswith(".") else text


def _count_cases(path: Path, entry_id: str) -> int:
    if not path.exists():
        raise RegistryError(f"{entry_id}: registered cases file missing: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RegistryError(f"{entry_id}: cannot parse cases file {path}: {exc}") from exc
    cases = data.get("cases") if isinstance(data, dict) else data
    if not isinstance(cases, list):
        raise RegistryError(f"{entry_id}: no 'cases' list in {path}")
    return len(cases)


def load_registry(path: Path) -> dict:
    try:
        registry = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RegistryError(f"cannot read registry {path}: {exc}") from exc
    entries = registry.get("entries")
    if not isinstance(entries, list) or not entries:
        raise RegistryError("registry has no entries list")
    seen = set()
    for entry in entries:
        for key in ("id", "name", "kind"):
            if not entry.get(key):
                raise RegistryError(f"registry entry missing {key!r}: {entry!r}")
        if entry["id"] in seen:
            raise RegistryError(f"duplicate registry id: {entry['id']}")
        seen.add(entry["id"])
    return registry


def resolve_entry(entry: dict, root: Path = ROOT) -> dict:
    """Resolve one registry entry to display data; never invents a score."""
    warnings: list[str] = []
    case_count = None
    if entry.get("cases_path"):
        case_count = _count_cases(root / entry["cases_path"], entry["id"])

    metric = None
    extras: list[tuple[str, str]] = []
    result_path = entry.get("result_path")
    if not result_path:
        warnings.append("no result file registered")
    elif not (root / result_path).exists():
        warnings.append(f"registered result file missing: {result_path}")
    else:
        try:
            result = json.loads((root / result_path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            warnings.append(f"result file unparseable: {exc}")
            result = None
        if result is not None:
            if isinstance(result, dict) and result.get("status") == NOT_RUN:
                warnings.append("result status is NOT_RUN")
            elif not entry.get("metric_path"):
                warnings.append("result present but no metric_path registered")
            else:
                value, found = _dig(result, entry["metric_path"])
                if not found or value is None:
                    warnings.append(f"metric {entry['metric_path']} absent/null in result")
                elif not _is_number(value):
                    warnings.append(f"metric {entry['metric_path']} is not numeric: {value!r}")
                else:
                    metric = value
            if metric is not None:
                summary_count, found = _dig(result, "summary.case_count")
                if found and case_count is not None and summary_count != case_count:
                    warnings.append(
                        f"result summary.case_count={summary_count} but registered "
                        f"cases file has {case_count} cases")
                for extra in entry.get("extra_metrics", []):
                    value, found = _dig(result, extra["path"])
                    if found and _is_number(value):
                        extras.append((extra["label"], fmt_number(value)))
                    else:
                        warnings.append(f"extra metric {extra['path']} absent/non-numeric")
    return {
        "id": entry["id"], "name": entry["name"], "kind": entry["kind"],
        "cases_path": entry.get("cases_path"), "result_path": result_path,
        "metric_label": entry.get("metric_label") or "—",
        "metric": metric, "status": "RUN" if metric is not None else NOT_RUN,
        "case_count": case_count, "extras": extras, "warnings": warnings,
        "boundary": entry.get("boundary", ""),
    }


def resolve_all(registry: dict, root: Path = ROOT) -> list[dict]:
    return [resolve_entry(entry, root) for entry in registry["entries"]]


# --------------------------------------------------------------------------
# Markdown report
# --------------------------------------------------------------------------

def render_report(registry: dict, rows: list[dict]) -> str:
    run = [r for r in rows if r["status"] == "RUN"]
    not_run = [r for r in rows if r["status"] == NOT_RUN]
    out = [
        "# Benchmark 報告 · 跑分牆數據來源",
        "",
        "> 本檔由 `tools/benchmark_report.py` 從 `benchmarks/registry.json` 與各套件的",
        "> 結果 JSON 自動產生，**不要手改數字**。重跑：`python3 tools/benchmark_report.py`。",
        "> 首頁跑分牆：`docs/assets/benchmark-wall.svg`（同一份數據、同一次產生）。",
        "",
        "## 邊界（先講清楚）",
        "",
        f"- {registry.get('boundary', '')}",
        "- 每個數字都是從 registry 指定的結果 JSON **原樣讀出**；產生器不計算、不平均、不估計。",
        "- `NOT_RUN` 表示沒有已登記的結果檔／指標缺失，**不是 0 分、不是通過**；缺口明標，不補假分。",
        "- mini／external-derived 是子集，不是完整外部 benchmark 的成績；自製 seed 不是外部資料集。",
        "",
        f"## 總覽（{len(rows)} 套：已跑 {len(run)}、NOT_RUN {len(not_run)}）",
        "",
        "| 套件 | 類型 | 案例數 | 指標 | 數值 | 狀態 |",
        "|---|---|---:|---|---:|---|",
    ]
    for r in rows:
        cases = "—" if r["case_count"] is None else str(r["case_count"])
        value = fmt_number(r["metric"]) if r["metric"] is not None else NOT_RUN
        out.append(f"| {r['name']} | {r['kind']} | {cases} | {r['metric_label']} "
                   f"| {value} | {r['status']} |")
    out += ["", "## 逐套明細", ""]
    for r in rows:
        out.append(f"### {r['name']}（`{r['id']}`）")
        out.append("")
        out.append(f"- 狀態：**{r['status']}**"
                   + (f"，{r['metric_label']} = **{fmt_number(r['metric'])}**"
                      if r["metric"] is not None else "（無分數，不以 0 代替）"))
        out.append(f"- 案例檔：`{r['cases_path']}`（{r['case_count']} 例，產生器實數）"
                   if r["cases_path"] else "- 案例檔：未登記")
        out.append(f"- 結果檔：`{r['result_path']}`" if r["result_path"]
                   else "- 結果檔：未登記")
        for label, value in r["extras"]:
            out.append(f"- {label} = {value}")
        if r["boundary"]:
            out.append(f"- 邊界：{r['boundary']}")
        for warning in r["warnings"]:
            out.append(f"- ⚠️ {warning}")
        out.append("")
    out += [
        "## NOT_RUN 清單",
        "",
    ]
    if not_run:
        out += [f"- **{r['name']}**：{'; '.join(r['warnings']) or 'no result'}"
                for r in not_run]
    else:
        out.append("- （無）")
    out += [
        "",
        "NOT_RUN 套件在跑分牆上以灰色虛線磚明標，不與已跑分數混排成排行榜。",
        "",
    ]
    return "\n".join(out)


# --------------------------------------------------------------------------
# SVG score wall (black/gold, matching docs/assets/banner.svg)
# --------------------------------------------------------------------------

def _text_width(text: str, size: float, mono: bool = False) -> float:
    factor = 0.60 if mono else 0.55
    return sum(size if ord(ch) > 0x2E7F else size * factor for ch in text)


def _wrap(text: str, size: float, max_width: float) -> list[str]:
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if current and _text_width(trial, size) > max_width:
            lines.append(current)
            current = word
        else:
            current = trial
    if current:
        lines.append(current)
    return lines


def render_wall(rows: list[dict]) -> str:
    cols = 4
    width, margin, gap = 1280, 48, 18
    tile_w = (width - 2 * margin - (cols - 1) * gap) / cols
    tile_h, header_h, footer_h = 168, 158, 96
    n_rows = math.ceil(len(rows) / cols)
    height = header_h + n_rows * tile_h + (n_rows - 1) * gap + footer_h
    run = sum(1 for r in rows if r["status"] == "RUN")
    not_run = len(rows) - run

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img">',
        "<title>Benchmark wall — scores read verbatim from result JSON; "
        "NOT_RUN tiles have no score</title>",
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{BG0}"/><stop offset=".5" stop-color="{BG1}"/>'
        f'<stop offset="1" stop-color="{BG0}"/></linearGradient>'
        '<radialGradient id="glow"><stop offset="0" stop-color="#ffd76a" '
        'stop-opacity=".35"/><stop offset="1" stop-color="#ffd76a" '
        'stop-opacity="0"/></radialGradient></defs>',
        f'<rect width="{width}" height="{height}" fill="url(#bg)"/>',
        f'<ellipse cx="{width // 2}" cy="86" rx="460" ry="120" fill="url(#glow)"/>',
        f'<rect x="14" y="14" width="{width - 28}" height="{height - 28}" fill="none" '
        f'stroke="{GOLD}" stroke-width="3"/>',
        f'<rect x="26" y="26" width="{width - 52}" height="{height - 52}" fill="none" '
        f'stroke="{GOLD}" stroke-opacity=".45"/>',
        f'<text x="{width // 2}" y="82" font-size="44" font-weight="800" fill="{GOLD_PALE}" '
        'text-anchor="middle" font-family="Georgia,serif" letter-spacing="2">'
        "Benchmark Wall</text>",
        f'<text x="{width // 2}" y="120" font-size="20" fill="#ffffff" '
        'text-anchor="middle" font-family="sans-serif">'
        f"跑 分 牆 · 已跑 {run} 套 · NOT_RUN {not_run} 套（明標，不補假分）</text>",
    ]

    for i, r in enumerate(rows):
        x = margin + (i % cols) * (tile_w + gap)
        y = header_h + (i // cols) * (tile_h + gap)
        cx = x + tile_w / 2
        is_run = r["status"] == "RUN"
        stroke = GOLD if is_run else MUTED
        dash = "" if is_run else ' stroke-dasharray="6 5"'
        parts.append(
            f'<rect x="{x:.0f}" y="{y}" width="{tile_w:.0f}" height="{tile_h}" rx="14" '
            f'fill="{CARD}" stroke="{stroke}" stroke-opacity="{".85" if is_run else ".7"}" '
            f'stroke-width="1.6"{dash}/>')
        parts.append(
            f'<text x="{cx:.0f}" y="{y + 30}" font-size="12.5" fill="{GOLD if is_run else MUTED}" '
            'text-anchor="middle" font-family="sans-serif" letter-spacing="1.5">'
            f'{html.escape(r["kind"].upper())}</text>')
        name_lines = _wrap(r["name"], 18, tile_w - 24)[:2]
        for j, line in enumerate(name_lines):
            parts.append(
                f'<text x="{cx:.0f}" y="{y + 58 + j * 22}" font-size="18" font-weight="700" '
                f'fill="{INK}" text-anchor="middle" font-family="sans-serif">'
                f"{html.escape(line)}</text>")
        metric_y = y + 58 + len(name_lines) * 22 + 34
        if is_run:
            value = fmt_number(r["metric"])
            parts.append(
                f'<text x="{cx:.0f}" y="{metric_y}" font-size="38" font-weight="800" '
                f'fill="{GOLD_BRIGHT}" text-anchor="middle" font-family="monospace">'
                f"{value}</text>")
        else:
            parts.append(
                f'<text x="{cx:.0f}" y="{metric_y}" font-size="34" font-weight="800" '
                f'fill="{MUTED}" text-anchor="middle" font-family="monospace">'
                f"{NOT_RUN}</text>")
        cases = "n=—" if r["case_count"] is None else f"n={r['case_count']}"
        sub = f"{r['metric_label']} · {cases}" if is_run else f"尚無結果檔 · {cases}"
        if _text_width(sub, 13, mono=True) > tile_w - 20:
            sub = cases
        parts.append(
            f'<text x="{cx:.0f}" y="{y + tile_h - 16}" font-size="13" fill="{MUTED}" '
            'text-anchor="middle" font-family="monospace">'
            f"{html.escape(sub)}</text>")

    footer_y = height - 58
    parts += [
        f'<text x="{width // 2}" y="{footer_y}" font-size="16" fill="#cdd6ff" '
        'text-anchor="middle" font-family="sans-serif">'
        "數字原樣讀自 benchmarks/registry.json 指定的結果 JSON · 產生器不計算、不估計</text>",
        f'<text x="{width // 2}" y="{footer_y + 26}" font-size="14" fill="{MUTED}" '
        'text-anchor="middle" font-family="sans-serif">'
        "NOT_RUN 不是 0 分 · mini 是子集非完整外部 benchmark · 明細見 benchmarks/REPORT.md</text>",
        "</svg>",
    ]
    return "\n".join(parts) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--report-out", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--wall-out", type=Path, default=DEFAULT_WALL)
    parser.add_argument("--check", action="store_true",
                        help="validate only; fail if outputs are missing or stale")
    args = parser.parse_args(argv)

    try:
        registry = load_registry(args.registry)
        rows = resolve_all(registry)
    except RegistryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    report = render_report(registry, rows)
    wall = render_wall(rows)
    run = sum(1 for r in rows if r["status"] == "RUN")
    summary = f"{len(rows)} suites: {run} RUN, {len(rows) - run} NOT_RUN"
    for r in rows:
        for warning in r["warnings"]:
            print(f"warning [{r['id']}]: {warning}", file=sys.stderr)

    if args.check:
        stale = []
        for path, content in ((args.report_out, report), (args.wall_out, wall)):
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(str(path))
        if stale:
            print(f"stale outputs: {', '.join(stale)} "
                  f"(rerun: python3 tools/benchmark_report.py)", file=sys.stderr)
            return 1
        print(f"ok: {summary}; outputs up to date")
        return 0

    for path, content in ((args.report_out, report), (args.wall_out, wall)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
