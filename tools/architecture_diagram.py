#!/usr/bin/env python3
"""Animated architecture diagram generator (stdlib only).

Inspired by live-panel-skill (JSON -> animated diagram, packets/log/counters)
and Archify (typed JSON -> validated interactive diagram). This is an
independent re-implementation for this project; no code copied.
Credits: https://github.com/ythx-101/live-panel-skill (MIT),
https://github.com/tt-a1i/archify (Apache-2.0).

Usage:
  python3 tools/architecture_diagram.py            # validate + render
  python3 tools/architecture_diagram.py --check    # validate only
Outputs: docs/assets/architecture-live.svg, platform/architecture.html
"""
from __future__ import annotations
import argparse, html, json, math, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "architecture.json"
SVG_OUT = ROOT / "docs" / "assets" / "architecture-live.svg"
HTML_OUT = ROOT / "platform" / "architecture.html"
KINDS = {"party", "core", "gate", "engine", "guard"}

def text_width(s: str, size: float) -> float:
    return sum(size if ord(c) > 0x2E7F else size * 0.58 for c in s)

def validate(data: dict) -> list[str]:
    errs: list[str] = []
    for k in ("title", "canvas", "nodes", "edges"):
        if k not in data: errs.append(f"missing {k}")
    if errs: return errs
    W, H = data["canvas"]["width"], data["canvas"]["height"]
    ids = set()
    for n in data["nodes"]:
        for k in ("id", "title", "sub", "kind", "x", "y", "w", "h", "color", "detail", "provenance"):
            if k not in n: errs.append(f"node missing {k}: {n.get('id')}")
        if n.get("id") in ids: errs.append(f"duplicate id {n['id']}")
        ids.add(n.get("id"))
        if n.get("kind") not in KINDS: errs.append(f"bad kind {n.get('kind')}")
        if not (0 <= n["x"] and n["x"] + n["w"] <= W and 0 <= n["y"] and n["y"] + n["h"] <= H):
            errs.append(f"node out of canvas {n['id']}")
        if text_width(n["title"], 21) > n["w"] - 16: errs.append(f"title overflow {n['id']}")
        if text_width(n["sub"], 13.5) > n["w"] - 16: errs.append(f"sub overflow {n['id']}")
        prov = n["provenance"]
        if ":" not in prov: errs.append(f"provenance no line {n['id']}")
        else:
            f, _, ln = prov.rpartition(":")
            p = ROOT / f
            if not p.exists(): errs.append(f"provenance file missing {prov}")
            elif not ln.isdigit() or int(ln) > len(p.read_text(encoding='utf-8', errors='ignore').splitlines()):
                errs.append(f"provenance line bad {prov}")
    ns = data["nodes"]
    for i, a in enumerate(ns):
        for b in ns[i+1:]:
            if a["x"] < b["x"]+b["w"] and b["x"] < a["x"]+a["w"] and a["y"] < b["y"]+b["h"] and b["y"] < a["y"]+a["h"]:
                errs.append(f"overlap {a['id']} {b['id']}")
    for e in data["edges"]:
        if e["from"] not in ids or e["to"] not in ids: errs.append(f"edge endpoint {e}")
        if e["from"] == e["to"]: errs.append("self edge")
    return errs

def center(n): return n["x"]+n["w"]/2, n["y"]+n["h"]/2

def edge_path(a, b):
    ax, ay = center(a); bx, by = center(b)
    mx = (ax+bx)/2
    return f"M {ax:.0f} {ay:.0f} C {mx:.0f} {ay:.0f}, {mx:.0f} {by:.0f}, {bx:.0f} {by:.0f}"

def render_svg(data: dict) -> str:
    W, H = data["canvas"]["width"], data["canvas"]["height"]
    by = {n["id"]: n for n in data["nodes"]}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img">',
      '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">'
      '<stop offset="0" stop-color="#070b16"><animate attributeName="stop-color" values="#070b16;#0d1426;#070b16" dur="9s" repeatCount="indefinite"/></stop>'
      '<stop offset="1" stop-color="#131a2e"/></linearGradient>'
      '<radialGradient id="glow"><stop offset="0" stop-color="#c9a227" stop-opacity=".28"/><stop offset="1" stop-color="#c9a227" stop-opacity="0"/></radialGradient></defs>',
      f'<rect width="{W}" height="{H}" fill="url(#bg)"/>',
      f'<ellipse cx="{W/2}" cy="190" rx="430" ry="190" fill="url(#glow)"/>',
      f'<rect x="14" y="14" width="{W-28}" height="{H-28}" rx="22" fill="none" stroke="#c9a227" stroke-opacity=".55" stroke-width="2">'
      '<animate attributeName="stroke-opacity" values=".35;.8;.35" dur="4s" repeatCount="indefinite"/></rect>',
      f'<text x="{W/2}" y="58" text-anchor="middle" font-family="Noto Sans TC,sans-serif" font-size="34" font-weight="700" fill="#f5d67b">{html.escape(data["title"])}</text>',
      f'<text x="{W/2}" y="88" text-anchor="middle" font-family="Noto Sans TC,sans-serif" font-size="16" fill="#9fb0cc">{html.escape(data["subtitle"])}</text>',
      '<circle cx="52" cy="50" r="7" fill="#ff4040"><animate attributeName="opacity" values="1;.15;1" dur="1.4s" repeatCount="indefinite"/></circle>',
      '<text x="68" y="56" font-family="monospace" font-size="15" fill="#ff8080">LIVE</text>']
    # counters
    cx = W/2 - (len(data.get("counters",[]))*190)/2
    for i, c in enumerate(data.get("counters", [])):
        x = cx + i*190
        out.append(f'<text x="{x+85}" y="118" text-anchor="middle" font-family="Noto Sans TC,sans-serif" font-size="13" fill="#8fa3c4">{html.escape(c["label"])} <tspan font-size="20" font-weight="700" fill="#f5d67b">{c["value"]}{html.escape(c.get("suffix",""))}</tspan></text>')
    # edges + packets
    for i, e in enumerate(data["edges"]):
        d = edge_path(by[e["from"]], by[e["to"]]); col = e.get("color", "#c9a227")
        out.append(f'<path id="e{i}" d="{d}" fill="none" stroke="{col}" stroke-opacity=".45" stroke-width="2" stroke-dasharray="6 7">'
                   f'<animate attributeName="stroke-dashoffset" values="52;0" dur="2.6s" repeatCount="indefinite"/></path>')
        for j, begin in enumerate((0, 1.3)):
            out.append(f'<circle r="5" fill="{col}"><animateMotion dur="{2.6+j*.7:.1f}s" begin="{begin+i*.23:.2f}s" repeatCount="indefinite" path="{d}"/>'
                       f'<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.12;.88;1" dur="{2.6+j*.7:.1f}s" begin="{begin+i*.23:.2f}s" repeatCount="indefinite"/></circle>')
        ax, ay = center(by[e["from"]]); bx, byy = center(by[e["to"]])
        out.append(f'<text x="{(ax+bx)/2:.0f}" y="{(ay+byy)/2-8:.0f}" text-anchor="middle" font-family="Noto Sans TC,sans-serif" font-size="12" fill="#c8d4ea">{html.escape(e.get("label",""))}</text>')
    # nodes breathing
    for i, n in enumerate(data["nodes"]):
        out.append(f'<g><rect x="{n["x"]}" y="{n["y"]}" width="{n["w"]}" height="{n["h"]}" rx="16" fill="#0e1626" fill-opacity=".94" stroke="{n["color"]}" stroke-width="2.2">'
                   f'<animate attributeName="stroke-opacity" values=".55;1;.55" dur="{3+i*.35:.2f}s" repeatCount="indefinite"/></rect>'
                   f'<circle cx="{n["x"]+22}" cy="{n["y"]+26}" r="6" fill="{n["color"]}"><animate attributeName="r" values="5;8;5" dur="{2.2+i*.3:.2f}s" repeatCount="indefinite"/></circle>'
                   f'<text x="{n["x"]+n["w"]/2}" y="{n["y"]+38}" text-anchor="middle" font-family="Noto Sans TC,sans-serif" font-size="21" font-weight="700" fill="#eef3ff">{html.escape(n["title"])}</text>'
                   f'<text x="{n["x"]+n["w"]/2}" y="{n["y"]+64}" text-anchor="middle" font-family="Noto Sans TC,sans-serif" font-size="13.5" fill="#9fb0cc">{html.escape(n["sub"])}</text></g>')
    # log ticker
    logs = data.get("log", [])
    out.append(f'<rect x="40" y="{H-62}" width="{W-80}" height="38" rx="10" fill="#0a101f" stroke="#c9a227" stroke-opacity=".4"/>')
    for i, line in enumerate(logs):
        dur = len(logs)*3
        out.append(f'<text x="64" y="{H-37}" font-family="ui-monospace,monospace" font-size="14" fill="#7ee2a8" opacity="0">▸ {html.escape(line)}'
                   f'<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.06;.28;.33" dur="{dur}s" begin="{i*3}s" repeatCount="indefinite"/></text>')
    out.append('</svg>')
    return "\n".join(out)

def render_html(data: dict, svg: str) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"""<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(data['title'])}</title><style>
:root{{--bg:#070b16;--panel:#0e1626;--text:#eef3ff;--muted:#9fb0cc;--gold:#c9a227}}
body.light{{--bg:#f4f1e8;--panel:#fffdf6;--text:#1c2436;--muted:#5a6a86}}
body{{margin:0;background:var(--bg);color:var(--text);font-family:'Noto Sans TC',sans-serif}}
header{{display:flex;gap:12px;align-items:center;justify-content:space-between;padding:18px 24px}}
button{{background:var(--panel);color:var(--text);border:1px solid var(--gold);border-radius:10px;padding:9px 16px;cursor:pointer;font-size:15px}}
main{{display:grid;grid-template-columns:1fr 320px;gap:16px;padding:0 20px 24px}}@media(max-width:900px){{main{{grid-template-columns:1fr}}}}
#stage svg{{width:100%;height:auto;border-radius:18px}} #detail{{background:var(--panel);border:1px solid var(--gold);border-radius:16px;padding:20px;line-height:1.75}}
#detail code{{color:var(--gold)}} .node{{cursor:pointer}} .node:hover rect{{stroke-width:4}}
</style></head><body>
<header><h1>🏛️ {html.escape(data['title'])}</h1><div>
<button id="theme">☀️ 深淺切換</button> <button id="export">⬇️ 匯出 SVG</button></div></header>
<main><div id="stage">{svg}</div>
<aside id="detail"><h2>點一個節點看詳情</h2><p>每個節點都附 file:line provenance，可回原始碼查證。動畫光點沿邊流動，代表資料與量測在系統裡跑。</p>
<p>靈感與 credit：<a href="https://github.com/ythx-101/live-panel-skill">live-panel-skill</a>（MIT）、<a href="https://github.com/tt-a1i/archify">Archify</a>（Apache-2.0）。本頁為獨立重實作，未複製其程式碼。</p></aside></main>
<script>
const DATA={payload};
const nodes={{}};document.querySelectorAll('#stage g').forEach((g,i)=>{{const n=DATA.nodes[i];if(!n)return;g.classList.add('node');g.addEventListener('click',()=>{{
document.getElementById('detail').innerHTML='<h2>'+n.title+'</h2><p>'+n.detail+'</p><p>來源 provenance：<code>'+n.provenance+'</code></p><p>類型：'+n.kind+'</p>';}});}});
document.getElementById('theme').onclick=()=>document.body.classList.toggle('light');
document.getElementById('export').onclick=()=>{{const s=new XMLSerializer().serializeToString(document.querySelector('#stage svg'));
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([s],{{type:'image/svg+xml'}}));a.download='architecture-live.svg';a.click();}};
</script></body></html>"""

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--check", action="store_true"); a = ap.parse_args(argv)
    data = json.loads(SRC.read_text(encoding="utf-8"))
    errs = validate(data)
    if errs:
        print("INVALID:"); [print(" -", e) for e in errs]; return 1
    print(f"OK nodes={len(data['nodes'])} edges={len(data['edges'])} overflow=0 overlap=0 provenance=all")
    if a.check: return 0
    svg = render_svg(data)
    SVG_OUT.parent.mkdir(parents=True, exist_ok=True); SVG_OUT.write_text(svg, encoding="utf-8")
    HTML_OUT.write_text(render_html(data, svg), encoding="utf-8")
    print(f"wrote {SVG_OUT.relative_to(ROOT)} {len(svg)}B, {HTML_OUT.relative_to(ROOT)} {HTML_OUT.stat().st_size}B")
    return 0

if __name__ == "__main__":
    sys.exit(main())
