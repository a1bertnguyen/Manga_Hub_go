"""Generate a SIMPLE, clean, easy-to-present 10-slide 16:9 Presentation Deck for MangaHub:
  1. Editable PowerPoint (.pptx) with big readable fonts, simple diagrams, real TUI screenshots,
     and Vietnamese speaker notes on every slide so any team member can present smoothly.
  2. Matching PDF (.pdf) rendered via Headless Chrome/Edge for projector-safe presenting.

Run with:
  uv run --with python-pptx --with pillow --with pymupdf python scripts/generate_slides.py
"""
from __future__ import annotations

import base64
from html import escape
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from docx import Document
from docx.shared import Inches as DocxInches, Pt as DocxPt, RGBColor as DocxRGB
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt
import pymupdf

from generate_report import REPORT_DATE, find_browser

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "mangahub-main" / "MangaHub-main"
DOCS = MODULE / "docs"
IMAGES = DOCS / "images"
EVIDENCE = DOCS / "verification"

SIMPLE_MEMBERS = [
    (
        "NGUYEN MINH QUAN",
        "ITITIU22130",
        "Catalog Server (gRPC) & Alerts (UDP)",
        "Built the Catalog gRPC service, 54-title dataset, chapter release flow, and UDP alert broadcasting.",
    ),
    (
        "NGUYEN QUANG MINH",
        "ITITWE23049",
        "Backend Server, Login (JWT) & Sync/Chat",
        "Built the Gin backend, login security (JWT + bcrypt), SQLite storage, TCP sync hub, and WebSocket chat.",
    ),
    (
        "NGUYEN NHUT HUY",
        "ITITIU24023",
        "Terminal UI (TUI) & Testing",
        "Built the interactive Go terminal UI, background sync workers, Postman API tests, and documentation.",
    ),
]

# Palette
C_NAVY_DARK = RGBColor(0x0D, 0x21, 0x36)
C_NAVY = RGBColor(0x14, 0x35, 0x50)
C_TEAL = RGBColor(0x0D, 0x6E, 0x7A)
C_MINT = RGBColor(0x2D, 0xD4, 0xBF)
C_MINT_SOFT = RGBColor(0xE6, 0xF7, 0xF5)
C_AMBER = RGBColor(0xB4, 0x53, 0x09)
C_AMBER_BG = RGBColor(0xFF, 0xFB, 0xEB)
C_SLATE = RGBColor(0x1E, 0x29, 0x3B)
C_MUTED = RGBColor(0x47, 0x55, 0x69)
C_BORDER = RGBColor(0xCB, 0xD5, 0xE1)
C_LIGHT = RGBColor(0xF8, 0xFA, 0xFC)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
C_GREEN_BG = RGBColor(0xDC, 0xFC, 0xE7)
C_GREEN_TXT = RGBColor(0x16, 0x65, 0x34)
C_RED_TXT = RGBColor(0xB9, 0x1C, 0x1C)
C_RED_BG = RGBColor(0xFF, 0xF5, 0xF5)


def svg_simple_architecture() -> str:
    """Super clean, projector-friendly 3-process architecture diagram."""
    return """
<svg viewBox="0 0 880 330" width="100%" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <marker id="sa-navy" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#143550"/>
    </marker>
    <marker id="sa-teal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#0d6e7a"/>
    </marker>
    <marker id="sa-amber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#b45309"/>
    </marker>
  </defs>

  <!-- Step 1: TUI Clients -->
  <rect x="16" y="14" width="230" height="300" rx="12" fill="#f1f5f9" stroke="#143550" stroke-width="2"/>
  <rect x="16" y="14" width="230" height="38" rx="12" fill="#143550"/>
  <rect x="16" y="38" width="230" height="14" fill="#143550"/>
  <text x="131" y="39" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="700" fill="#ffffff">1. Terminal App (cmd/tui)</text>

  <rect x="34" y="72" width="194" height="62" rx="8" fill="#ffffff" stroke="#0d6e7a" stroke-width="1.5"/>
  <text x="131" y="97" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" fill="#0f2942">User A — Screen 1</text>
  <text x="131" y="117" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#475569">Search · Library · Chat · Alerts</text>

  <rect x="34" y="152" width="194" height="62" rx="8" fill="#ffffff" stroke="#0d6e7a" stroke-width="1.5"/>
  <text x="131" y="177" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" fill="#0f2942">User A — Screen 2</text>
  <text x="131" y="197" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#475569">Auto-syncs via TCP live</text>

  <rect x="34" y="232" width="194" height="62" rx="8" fill="#ffffff" stroke="#64748b" stroke-width="1.5" stroke-dasharray="5 3"/>
  <text x="131" y="257" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" fill="#334155">User B (Other Account)</text>
  <text x="131" y="277" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#64748b">Private library stays isolated</text>

  <!-- 4 Arrows between TUI and Backend -->
  <line x1="246" y1="82" x2="364" y2="82" stroke="#143550" stroke-width="2" marker-end="url(#sa-navy)" marker-start="url(#sa-navy)"/>
  <rect x="260" y="57" width="90" height="20" rx="4" fill="#e6eff6" stroke="#93b4cc"/>
  <text x="305" y="71" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#143550">HTTP :8080</text>

  <line x1="246" y1="142" x2="364" y2="142" stroke="#0d6e7a" stroke-width="2" marker-end="url(#sa-teal)" marker-start="url(#sa-teal)"/>
  <rect x="260" y="117" width="90" height="20" rx="4" fill="#e0f4f5" stroke="#8ad0d6"/>
  <text x="305" y="131" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#0d6e7a">TCP :9090</text>

  <line x1="246" y1="202" x2="364" y2="202" stroke="#b45309" stroke-width="2" marker-end="url(#sa-amber)" marker-start="url(#sa-amber)"/>
  <rect x="260" y="177" width="90" height="20" rx="4" fill="#fef3e2" stroke="#eab973"/>
  <text x="305" y="191" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#9a4a0c">UDP :9091</text>

  <line x1="246" y1="262" x2="364" y2="262" stroke="#0d6e7a" stroke-width="2" marker-end="url(#sa-teal)" marker-start="url(#sa-teal)"/>
  <rect x="255" y="237" width="100" height="20" rx="4" fill="#e0f4f5" stroke="#8ad0d6"/>
  <text x="305" y="251" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#0d6e7a">WebSocket /ws</text>

  <!-- Step 2: Backend Server -->
  <rect x="366" y="14" width="232" height="300" rx="12" fill="#effaf9" stroke="#0d6e7a" stroke-width="2"/>
  <rect x="366" y="14" width="232" height="38" rx="12" fill="#0d6e7a"/>
  <rect x="366" y="38" width="232" height="14" fill="#0d6e7a"/>
  <text x="482" y="39" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="700" fill="#ffffff">2. Backend (cmd/backend)</text>

  <rect x="384" y="70" width="196" height="130" rx="8" fill="#ffffff" stroke="#0d6e7a" stroke-width="1.3"/>
  <text x="482" y="94" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" font-weight="700" fill="#0f2942">Gin Gateway &amp; Live Hubs</text>
  <text x="482" y="116" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11.2" fill="#334155">• Login &amp; JWT check</text>
  <text x="482" y="136" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11.2" fill="#334155">• Personal library &amp; chapters</text>
  <text x="482" y="156" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11.2" fill="#334155">• TCP sync + UDP alerts</text>
  <text x="482" y="176" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11.2" fill="#334155">• WebSocket chat rooms</text>

  <rect x="384" y="218" width="196" height="78" rx="8" fill="#0f2942"/>
  <text x="482" y="244" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" font-weight="700" fill="#5eead4">SQLite: mangahub.db</text>
  <text x="482" y="264" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#e2e8f0">Accounts (bcrypt hashes)</text>
  <text x="482" y="282" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#e2e8f0">User Library · Chat History</text>

  <!-- Arrow Backend <-> Catalog -->
  <line x1="598" y1="158" x2="674" y2="158" stroke="#b45309" stroke-width="2.4" marker-end="url(#sa-amber)" marker-start="url(#sa-amber)"/>
  <rect x="602" y="128" width="68" height="22" rx="4" fill="#fef3e2" stroke="#eab973"/>
  <text x="636" y="143" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" font-weight="700" fill="#9a4a0c">gRPC</text>
  <text x="636" y="176" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#9a4a0c">:9092</text>

  <!-- Step 3: Catalog Server -->
  <rect x="676" y="14" width="188" height="300" rx="12" fill="#fffaf2" stroke="#b45309" stroke-width="2"/>
  <rect x="676" y="14" width="188" height="38" rx="12" fill="#b45309"/>
  <rect x="676" y="38" width="188" height="14" fill="#b45309"/>
  <text x="770" y="39" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="14" font-weight="700" fill="#ffffff">3. Catalog (gRPC)</text>

  <rect x="692" y="70" width="156" height="130" rx="8" fill="#ffffff" stroke="#b45309" stroke-width="1.3"/>
  <text x="770" y="96" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" font-weight="700" fill="#0f2942">Separate Process</text>
  <text x="770" y="120" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11.2" fill="#334155">• SearchManga</text>
  <text x="770" y="140" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11.2" fill="#334155">• GetManga</text>
  <text x="770" y="160" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11.2" fill="#334155">• UpdateChapters</text>
  <text x="770" y="182" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.2" font-weight="700" fill="#b45309">2s–3s timeouts</text>

  <rect x="692" y="218" width="156" height="78" rx="8" fill="#7c2d12"/>
  <text x="770" y="244" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" font-weight="700" fill="#fde68a">SQLite: catalog.db</text>
  <text x="770" y="264" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#fef3c7">54 Manga Titles</text>
  <text x="770" y="282" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11" fill="#fef3c7">26 Genres (Auto-seed)</text>
</svg>
"""


def svg_simple_sync_flow() -> str:
    """Super simple 4-step horizontal flow for Slide 6 (Live Progress Sync)."""
    return """
<svg viewBox="0 0 880 185" width="100%" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <marker id="fl-arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="8" markerHeight="8" orient="auto">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#0d6e7a"/>
    </marker>
  </defs>
  <!-- Box 1 -->
  <rect x="10" y="24" width="186" height="136" rx="10" fill="#f1f5f9" stroke="#143550" stroke-width="2"/>
  <circle cx="38" cy="52" r="14" fill="#143550"/>
  <text x="38" y="57" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" fill="#ffffff">1</text>
  <text x="62" y="57" font-family="Segoe UI, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#143550">User A Edits</text>
  <text x="24" y="88" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="#334155">Updates chapter on</text>
  <text x="24" y="106" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="#334155">Screen 1 via HTTP PUT</text>
  <text x="24" y="136" font-family="Consolas, monospace" font-size="10.5" font-weight="700" fill="#0d6e7a">HTTP :8080 + JWT</text>

  <line x1="196" y1="92" x2="230" y2="92" stroke="#0d6e7a" stroke-width="2.5" marker-end="url(#fl-arr)"/>

  <!-- Box 2 -->
  <rect x="234" y="24" width="186" height="136" rx="10" fill="#fffaf2" stroke="#b45309" stroke-width="2"/>
  <circle cx="262" cy="52" r="14" fill="#b45309"/>
  <text x="262" y="57" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" fill="#ffffff">2</text>
  <text x="286" y="57" font-family="Segoe UI, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#9a4a0c">Check Limit</text>
  <text x="248" y="88" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="#334155">Backend asks Catalog</text>
  <text x="248" y="106" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="#334155">for max chapter count</text>
  <text x="248" y="136" font-family="Consolas, monospace" font-size="10.5" font-weight="700" fill="#b45309">gRPC :9092 (2s max)</text>

  <line x1="420" y1="92" x2="454" y2="92" stroke="#0d6e7a" stroke-width="2.5" marker-end="url(#fl-arr)"/>

  <!-- Box 3 -->
  <rect x="458" y="24" width="186" height="136" rx="10" fill="#effaf9" stroke="#0d6e7a" stroke-width="2"/>
  <circle cx="486" cy="52" r="14" fill="#0d6e7a"/>
  <text x="486" y="57" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" fill="#ffffff">3</text>
  <text x="510" y="57" font-family="Segoe UI, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#0d6e7a">Save Safely</text>
  <text x="472" y="88" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="#334155">Saves chapter + new</text>
  <text x="472" y="106" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="#334155">version to SQLite</text>
  <text x="472" y="136" font-family="Consolas, monospace" font-size="10.5" font-weight="700" fill="#0d6e7a">SQLite mangahub.db</text>

  <line x1="644" y1="92" x2="678" y2="92" stroke="#0d6e7a" stroke-width="2.5" marker-end="url(#fl-arr)"/>

  <!-- Box 4 -->
  <rect x="682" y="24" width="188" height="136" rx="10" fill="#0f2942" stroke="#2dd4bf" stroke-width="2"/>
  <circle cx="710" cy="52" r="14" fill="#2dd4bf"/>
  <text x="710" y="57" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" fill="#0f2942">4</text>
  <text x="734" y="57" font-family="Segoe UI, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#ffffff">Live Push!</text>
  <text x="696" y="88" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="#e2e8f0">Screen 2 updates right</text>
  <text x="696" y="106" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" fill="#e2e8f0">away (no refresh!)</text>
  <text x="696" y="136" font-family="Consolas, monospace" font-size="10.5" font-weight="700" fill="#5eead4">TCP :9090 (same user)</text>
</svg>
"""


def render_svg_to_png(svg_markup: str, out_png: Path, width_px: int, height_px: int, browser: str) -> None:
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"/>
    <style>
      @page {{ size: {width_px}px {height_px}px; margin: 0; }}
      html, body {{ margin: 0; padding: 0; width: {width_px}px; height: {height_px}px; background: #ffffff; overflow: hidden; display:flex; align-items:center; justify-content:center; }}
      svg {{ width: {width_px - 10}px; height: auto; max-height: {height_px - 10}px; }}
    </style></head><body>{svg_markup}</body></html>"""
    with tempfile.TemporaryDirectory() as tmp:
        hpath = Path(tmp) / "d.html"
        ppath = Path(tmp) / "d.pdf"
        hpath.write_text(html, encoding="utf-8")
        subprocess.run(
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--no-pdf-header-footer",
                f"--print-to-pdf={ppath}",
                hpath.as_uri(),
            ],
            check=True,
            capture_output=True,
        )
        doc = pymupdf.open(str(ppath))
        doc[0].get_pixmap(dpi=220).save(str(out_png))
        doc.close()


def b64_img(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def build_slides_html(arch_svg: str, sync_svg: str, req_count: int, conn_pass: int, conn_total: int) -> str:
    acc_img = b64_img(IMAGES / "tui-account-preview.png")
    cat_img = b64_img(IMAGES / "tui-catalog-preview.png")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>MangaHub — Project Presentation (Simple 10 Slides)</title>
<style>
  @page {{ size: 13.333in 7.5in; margin: 0; }}
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0; padding: 0;
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, Arial, sans-serif;
    color: #1e293b;
    background: #ffffff;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }}
  .slide {{
    width: 13.333in;
    height: 7.5in;
    padding: 0.5in 0.68in 0.44in 0.68in;
    position: relative;
    overflow: hidden;
    page-break-after: always;
    break-after: page;
    background: #ffffff;
    display: flex;
    flex-direction: column;
  }}
  .slide:last-child {{ page-break-after: auto; break-after: auto; }}

  /* Hero Cover */
  .hero {{
    background: linear-gradient(135deg, #0b1c2e 0%, #143550 55%, #0d5c68 100%);
    color: #f8fafc;
    padding: 0.68in 0.82in 0.55in 0.82in;
    justify-content: space-between;
  }}
  .pill {{
    display: inline-block;
    font-size: 11.5pt;
    font-weight: 700;
    letter-spacing: 1.2px;
    text-transform: uppercase;
    color: #5eead4;
    background: rgba(94, 234, 212, 0.14);
    border: 1px solid rgba(94, 234, 212, 0.4);
    padding: 6px 15px;
    border-radius: 999px;
  }}
  .hero h1 {{
    font-size: 56pt;
    font-weight: 800;
    margin: 18px 0 8px 0;
    letter-spacing: -1px;
    line-height: 1;
    color: #ffffff;
  }}
  .hero-sub {{
    font-size: 21pt;
    color: #cbd5e1;
    margin: 0 0 20px 0;
  }}
  .accent {{ width: 150px; height: 5px; border-radius: 3px; background: linear-gradient(90deg, #2dd4bf, #38bdf8); margin-bottom: 18px; }}
  .chips {{ display: flex; gap: 10px; flex-wrap: wrap; }}
  .chip {{
    font-family: Consolas, monospace;
    font-size: 11.5pt;
    font-weight: 600;
    background: rgba(255,255,255,0.11);
    border: 1px solid rgba(255,255,255,0.22);
    color: #f1f5f9;
    padding: 6px 14px;
    border-radius: 7px;
  }}
  .team-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; }}
  .mcard {{
    background: rgba(255,255,255,0.09);
    border: 1px solid rgba(255,255,255,0.2);
    border-top: 3.5px solid #2dd4bf;
    border-radius: 10px;
    padding: 15px 18px;
  }}
  .mname {{ font-size: 14pt; font-weight: 700; color: #ffffff; }}
  .mid {{ font-family: Consolas, monospace; font-size: 11.5pt; color: #5eead4; margin-top: 3px; }}
  .mrole {{ font-size: 10.5pt; color: #cbd5e1; margin-top: 6px; }}
  .hero-foot {{
    display: flex;
    justify-content: space-between;
    font-size: 10.5pt;
    color: #94a3b8;
    border-top: 1px solid rgba(255,255,255,0.14);
    padding-top: 10px;
  }}

  /* Standard Slide Chrome */
  .head {{
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    border-bottom: 2.5px solid #0d6e7a;
    padding-bottom: 10px;
    margin-bottom: 18px;
  }}
  .kicker {{ font-size: 10pt; font-weight: 700; text-transform: uppercase; letter-spacing: 1px; color: #0d6e7a; }}
  .title {{ margin: 2px 0 0 0; font-size: 27pt; font-weight: 800; color: #0f2942; letter-spacing: -0.4px; line-height: 1.08; }}
  .body {{ flex: 1; display: flex; flex-direction: column; }}
  .foot {{
    margin-top: auto;
    padding-top: 9px;
    border-top: 1px solid #e2e8f0;
    display: flex;
    justify-content: space-between;
    font-size: 10pt;
    color: #64748b;
  }}

  /* Components */
  .g2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 20px; }}
  .g3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; }}
  .g4 {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 15px; }}
  .card {{
    background: #f8fafc;
    border: 1px solid #d5e2ec;
    border-top: 4px solid #0d6e7a;
    border-radius: 10px;
    padding: 16px 18px;
  }}
  .card.navy {{ border-top-color: #143550; }}
  .card.amber {{ border-top-color: #b45309; background: #fffdf7; }}
  .card.red {{ border-top-color: #b91c1c; background: #fff8f8; }}
  .card h3 {{ margin: 0 0 8px 0; font-size: 15pt; color: #0f2942; }}
  .card p {{ margin: 0; font-size: 12.5pt; line-height: 1.42; color: #334155; }}
  ul.big {{ margin: 6px 0 0 0; padding-left: 20px; }}
  ul.big li {{ font-size: 13pt; line-height: 1.48; color: #334155; margin-bottom: 9px; }}
  ul.big li strong {{ color: #0f2942; }}

  table.simple {{ width: 100%; border-collapse: collapse; font-size: 12.5pt; }}
  table.simple th {{ background: #143550; color: #ffffff; text-align: left; padding: 11px 14px; font-size: 12pt; }}
  table.simple td {{ padding: 11px 14px; border-bottom: 1px solid #dbe4ec; vertical-align: middle; line-height: 1.38; }}
  table.simple tr:nth-child(even) td {{ background: #f8fafc; }}

  .kpi-box {{
    background: linear-gradient(135deg, #0f2942, #124c5a);
    color: #ffffff;
    border-radius: 10px;
    padding: 14px 16px;
    text-align: center;
  }}
  .kpi-n {{ font-size: 28pt; font-weight: 800; color: #5eead4; line-height: 1.05; }}
  .kpi-l {{ font-size: 11pt; color: #e2e8f0; margin-top: 5px; }}

  .shot {{
    background: #0b1220;
    border: 2px solid #1e3a5f;
    border-radius: 10px;
    padding: 8px 10px;
    text-align: center;
  }}
  .shot img {{ max-height: 3.35in; width: auto; max-width: 100%; border-radius: 5px; display: block; margin: 0 auto; }}
  .shot-cap {{ font-size: 11pt; color: #5eead4; margin-top: 7px; font-weight: 600; }}

  .flow-pill {{
    background: #0f2942;
    color: #ffffff;
    border-radius: 10px;
    padding: 14px 18px;
    font-size: 12.5pt;
    line-height: 1.55;
  }}
  .flow-pill b {{ color: #5eead4; }}
  .badge-ok {{
    display: inline-block;
    background: #dcfce7;
    color: #166534;
    font-weight: 700;
    font-size: 10.5pt;
    padding: 3px 10px;
    border-radius: 999px;
  }}
</style>
</head>
<body>

<!-- ==================== SLIDE 1: TITLE ==================== -->
<section class="slide hero">
  <div>
    <span class="pill">IT096IIU · Net-Centric Programming</span>
    <h1>MangaHub</h1>
    <div class="hero-sub">A Multi-Protocol Manga Tracker Built in Go</div>
    <div class="accent"></div>
    <div class="chips">
      <span class="chip">HTTP REST</span>
      <span class="chip">TCP Sync</span>
      <span class="chip">UDP Alerts</span>
      <span class="chip">WebSocket Chat</span>
      <span class="chip">gRPC Catalog</span>
      <span class="chip">SQLite</span>
      <span class="chip">Terminal UI</span>
    </div>
  </div>
  <div class="team-3">
    {"".join(f'''<div class="mcard">
      <div class="mname">{escape(n)}</div>
      <div class="mid">{escape(sid)}</div>
      <div class="mrole">{escape(role)}</div>
    </div>''' for n, sid, role, _ in SIMPLE_MEMBERS)}
  </div>
  <div class="hero-foot">
    <span>International University — VNU-HCM · School of Computer Science &amp; Engineering</span>
    <span>Spec v3.0 · {REPORT_DATE}</span>
  </div>
</section>

<!-- ==================== SLIDE 2: WHAT IS MANGAHUB ==================== -->
<section class="slide">
  <div class="head">
    <div><div class="kicker">Overview</div><h1 class="title">What Is MangaHub?</h1></div>
  </div>
  <div class="body">
    <p style="font-size:15pt; margin:0 0 18px 0; color:#334155;">
      A terminal app to <strong>search manga, track chapters, sync screens live, get alerts, and chat</strong> — without hosting manga images.
    </p>
    <div class="g3" style="flex:1;">
      <div class="card navy">
        <h3>F01 · Accounts &amp; Login</h3>
        <p>Sign up, log in safely with hashed passwords &amp; JWT tokens. Each user's data stays private.</p>
      </div>
      <div class="card amber">
        <h3>F02 · Search Manga</h3>
        <p>Browse 54 seeded manga across 26 genres by title, author, or genre with full details.</p>
      </div>
      <div class="card">
        <h3>F03 · Live Progress Sync</h3>
        <p>Save your chapter in Screen 1 — Screen 2 updates right away without pressing refresh.</p>
      </div>
      <div class="card amber">
        <h3>F04 · New Chapter Alerts</h3>
        <p>When an admin releases a new chapter, subscribed screens get an instant popup alert.</p>
      </div>
      <div class="card">
        <h3>F05 · Live Chat Rooms</h3>
        <p>Chat live in separate rooms (e.g., <em>general</em>, <em>spoilers</em>). History reloads after restart.</p>
      </div>
      <div class="card navy">
        <h3>F06 · Separate Catalog</h3>
        <p>Catalog runs as its own gRPC server. If it stops, the app shows a safe error instead of crashing.</p>
      </div>
    </div>
  </div>
  <div class="foot"><span>MangaHub · IT096IIU</span><span>2 / 10</span></div>
</section>

<!-- ==================== SLIDE 3: ARCHITECTURE ==================== -->
<section class="slide">
  <div class="head">
    <div><div class="kicker">Architecture</div><h1 class="title">How the 3 Programs Connect</h1></div>
  </div>
  <div class="body">
    <div style="border:1px solid #cbd5e1; border-radius:10px; padding:12px 16px; background:#ffffff; margin-bottom:16px; flex:1; display:flex; align-items:center; justify-content:center;">
      <div style="width:94%;">{arch_svg}</div>
    </div>
    <div class="g3">
      <div class="card navy" style="padding:10px 14px;"><p style="font-size:11.5pt;"><strong>3 Independent Apps:</strong> Catalog, Backend, and TUI launch in separate terminals.</p></div>
      <div class="card" style="padding:10px 14px;"><p style="font-size:11.5pt;"><strong>2 Separate Databases:</strong> Backend owns users &amp; chat; Catalog owns manga metadata.</p></div>
      <div class="card amber" style="padding:10px 14px;"><p style="font-size:11.5pt;"><strong>1 Login Token (JWT):</strong> Protects HTTP API, TCP sync, and WebSocket chat.</p></div>
    </div>
  </div>
  <div class="foot"><span>MangaHub · IT096IIU</span><span>3 / 10</span></div>
</section>

<!-- ==================== SLIDE 4: WHY 5 PROTOCOLS ==================== -->
<section class="slide">
  <div class="head">
    <div><div class="kicker">Technology Choices</div><h1 class="title">Why We Used 5 Different Protocols</h1></div>
  </div>
  <div class="body">
    <table class="simple" style="margin-bottom:18px;">
      <thead>
        <tr>
          <th style="width:20%">Protocol &amp; Port</th>
          <th style="width:30%">Used For</th>
          <th style="width:50%">Why It Fits This Job</th>
        </tr>
      </thead>
      <tbody>
        <tr><td><strong>HTTP REST</strong> (:8080)</td><td>Login, Search, Library</td><td>Standard request &rarr; response with clear status codes (200, 400, 401, 503).</td></tr>
        <tr><td><strong>Raw TCP</strong> (:9090)</td><td>Sync chapters to Screen 2</td><td>Reliable open connection; backend pushes updates live with newline framing.</td></tr>
        <tr><td><strong>UDP</strong> (:9091)</td><td>New-chapter alerts</td><td>Fast, lightweight broadcast; losing one advisory alert is acceptable.</td></tr>
        <tr><td><strong>WebSocket</strong> (/ws)</td><td>Live chat rooms</td><td>Two-way real-time messaging without polling; isolates rooms cleanly.</td></tr>
        <tr><td><strong>gRPC</strong> (:9092)</td><td>Backend &harr; Catalog server</td><td>Fast, typed service-to-service calls with strict 2–3 second timeouts.</td></tr>
      </tbody>
    </table>
    <div class="card amber" style="padding:12px 16px;">
      <p style="font-size:12pt;"><strong>Note on Redis:</strong> Redis is optional in Spec v3.0. We focused on SQLite persistence, strong login security, and clean error handling across all 5 required protocols.</p>
    </div>
  </div>
  <div class="foot"><span>MangaHub · IT096IIU</span><span>4 / 10</span></div>
</section>

<!-- ==================== SLIDE 5: TERMINAL UI ==================== -->
<section class="slide">
  <div class="head">
    <div><div class="kicker">User Interface</div><h1 class="title">Interactive Terminal UI (Go + tview)</h1></div>
  </div>
  <div class="body">
    <div class="g2" style="margin-bottom:16px;">
      <div class="shot">
        <img src="{acc_img}" alt="Account Login Screen"/>
        <div class="shot-cap">F10 Account — Login / Register (auto-saves session)</div>
      </div>
      <div class="shot">
        <img src="{cat_img}" alt="Catalog Search Screen"/>
        <div class="shot-cap">F1 Catalog — Live gRPC Search &amp; Manga Details</div>
      </div>
    </div>
    <div class="g3">
      <div class="card navy" style="padding:11px 14px;"><p style="font-size:11.5pt;"><strong>Easy Hotkeys:</strong> Press F1–F5 &amp; F10 to switch Catalog, Library, Chat, Alerts, Account.</p></div>
      <div class="card" style="padding:11px 14px;"><p style="font-size:11.5pt;"><strong>Never Freezes:</strong> Network calls &amp; live sync run safely in background goroutines.</p></div>
      <div class="card amber" style="padding:11px 14px;"><p style="font-size:11.5pt;"><strong>Multi-Window Ready:</strong> Open 2–3 terminals at once to demo sync &amp; isolation.</p></div>
    </div>
  </div>
  <div class="foot"><span>MangaHub · IT096IIU</span><span>5 / 10</span></div>
</section>

<!-- ==================== SLIDE 6: FLOW 1 (LIVE SYNC) ==================== -->
<section class="slide">
  <div class="head">
    <div><div class="kicker">How It Works · Flow 1</div><h1 class="title">Live Reading Progress Sync (HTTP + gRPC + TCP)</h1></div>
  </div>
  <div class="body">
    <div style="border:1px solid #cbd5e1; border-radius:10px; padding:12px 14px; background:#ffffff; margin-bottom:20px;">
      {sync_svg}
    </div>
    <div class="g3" style="flex:1;">
      <div class="card">
        <h3>Instant Sync</h3>
        <p>Screen 2 shows the new chapter automatically via TCP — no manual refresh needed.</p>
      </div>
      <div class="card navy">
        <h3>Private &amp; No Echo</h3>
        <p>Other accounts never see your library. Screen 1 skips duplicate self-echo using its session ID.</p>
      </div>
      <div class="card amber">
        <h3>Safe Validation</h3>
        <p>Negative chapters or numbers above total chapters are blocked with HTTP 400.</p>
      </div>
    </div>
  </div>
  <div class="foot"><span>MangaHub · IT096IIU</span><span>6 / 10</span></div>
</section>

<!-- ==================== SLIDE 7: FLOW 2 (ALERTS & CHAT) ==================== -->
<section class="slide">
  <div class="head">
    <div><div class="kicker">How It Works · Flow 2</div><h1 class="title">Chapter Alerts (UDP) &amp; Live Chat (WebSocket)</h1></div>
  </div>
  <div class="body">
    <div class="g2" style="flex:1;">
      <div class="card amber">
        <h3>New Chapter Alerts (UDP :9091)</h3>
        <ul class="big">
          <li><strong>Admin Protection:</strong> Needs both login JWT and secret Admin Key.</li>
          <li><strong>No Duplicate Releases:</strong> Catalog rejects same or lower chapter (HTTP 409).</li>
          <li><strong>Subscribed Only:</strong> Only TUIs that clicked <em>Subscribe</em> receive the UDP alert.</li>
          <li><strong>Safe Fallback:</strong> Even if UDP is offline, the new chapter still saves.</li>
        </ul>
      </div>
      <div class="card">
        <h3>Live Discussion Rooms (WS /ws)</h3>
        <ul class="big">
          <li><strong>Login Required:</strong> Unauthenticated chat connections are rejected (HTTP 401).</li>
          <li><strong>Room Isolation:</strong> Messages in <em>general</em> never leak to <em>spoilers</em>.</li>
          <li><strong>Saved History:</strong> Joining a room replays the last 50 messages from SQLite.</li>
          <li><strong>Clean Disconnect:</strong> One user leaving never breaks chat for others.</li>
        </ul>
      </div>
    </div>
  </div>
  <div class="foot"><span>MangaHub · IT096IIU</span><span>7 / 10</span></div>
</section>

<!-- ==================== SLIDE 8: FAILURE HANDLING & TESTING ==================== -->
<section class="slide">
  <div class="head">
    <div><div class="kicker">Verification</div><h1 class="title">Tested Under Real Sockets, Failures &amp; Restarts</h1></div>
  </div>
  <div class="body">
    <div class="g4" style="margin-bottom:18px;">
      <div class="kpi-box"><div class="kpi-n">{conn_pass}/{conn_total}</div><div class="kpi-l">Connected Live Checks</div></div>
      <div class="kpi-box"><div class="kpi-n">{req_count}/{req_count}</div><div class="kpi-l">Postman API Tests</div></div>
      <div class="kpi-box"><div class="kpi-n">9 / 9</div><div class="kpi-l">Go Race-Free Packages</div></div>
      <div class="kpi-box"><div class="kpi-n">0.02s</div><div class="kpi-l">Safe 503 Outage Reply</div></div>
    </div>
    <table class="simple">
      <thead>
        <tr><th style="width:32%">What We Tested</th><th style="width:54%">What Happened</th><th style="width:14%; text-align:center;">Result</th></tr>
      </thead>
      <tbody>
        <tr><td><strong>Stop Catalog Server</strong></td><td>TUI showed a clean 503 error in 0.02s; no bad data saved.</td><td style="text-align:center"><span class="badge-ok">PASS</span></td></tr>
        <tr><td><strong>Missing / Expired Login</strong></td><td>Blocked immediately (401) on HTTP, TCP, and WebSocket.</td><td style="text-align:center"><span class="badge-ok">PASS</span></td></tr>
        <tr><td><strong>Restart Backend Server</strong></td><td>Accounts, reading chapters, and chat messages stayed saved.</td><td style="text-align:center"><span class="badge-ok">PASS</span></td></tr>
        <tr><td><strong>8–12 Parallel Updates</strong></td><td>Every update got a unique version with zero race conditions.</td><td style="text-align:center"><span class="badge-ok">PASS</span></td></tr>
      </tbody>
    </table>
  </div>
  <div class="foot"><span>MangaHub · IT096IIU</span><span>8 / 10</span></div>
</section>

<!-- ==================== SLIDE 9: BUG FIXED & LIMITATIONS ==================== -->
<section class="slide">
  <div class="head">
    <div><div class="kicker">Reflection</div><h1 class="title">Real Bug We Fixed &amp; Honest Limitations</h1></div>
  </div>
  <div class="body">
    <div class="g2" style="flex:1;">
      <div class="card red">
        <h3>1 Real Bug We Investigated &amp; Fixed</h3>
        <ul class="big">
          <li><strong>Problem:</strong> Unit tests passed, but real socket testing failed 3/12 checks — TCP and Chat allowed login without a token, and saving worked even when Catalog was off.</li>
          <li><strong>Fix:</strong> Required valid JWT across all protocols and blocked library saves whenever Catalog fails.</li>
          <li><strong>Result:</strong> Re-tested with real processes — passed <strong>{conn_pass}/{conn_total} checks</strong>.</li>
        </ul>
      </div>
      <div class="card amber">
        <h3>Current Limitations</h3>
        <ul class="big">
          <li><strong>Best-Effort UDP:</strong> Alerts can be lost if the network drops packets.</li>
          <li><strong>Online-Only TCP Sync:</strong> If Screen 2 was closed, press refresh after reconnecting.</li>
          <li><strong>Classroom Setup:</strong> Runs on localhost without HTTPS/TLS or Redis cache.</li>
          <li><strong>Single SQLite DB:</strong> Works great locally, not built for multi-server scale.</li>
        </ul>
      </div>
    </div>
  </div>
  <div class="foot"><span>MangaHub · IT096IIU</span><span>9 / 10</span></div>
</section>

<!-- ==================== SLIDE 10: TEAM & LIVE DEMO ==================== -->
<section class="slide">
  <div class="head">
    <div><div class="kicker">Team &amp; Demo</div><h1 class="title">Team Contributions &amp; Live Demo Plan</h1></div>
  </div>
  <div class="body">
    <div class="g3" style="margin-bottom:18px;">
      {"".join(f'''<div class="card {'amber' if i==0 else ('navy' if i==1 else '')}" style="padding:14px 16px;">
        <h3 style="font-size:13.5pt; margin-bottom:2px;">{escape(n)}</h3>
        <div style="font-family:Consolas,monospace; font-size:10.5pt; color:#0d6e7a; font-weight:700; margin-bottom:8px;">{escape(sid)} · {escape(role)}</div>
        <p style="font-size:11pt; line-height:1.4;">{escape(detail)}</p>
      </div>''' for i, (n, sid, role, detail) in enumerate(SIMPLE_MEMBERS))}
    </div>
    <div class="flow-pill">
      <div style="font-size:11pt; color:#94a3b8; font-weight:700; letter-spacing:0.8px; margin-bottom:6px;">LIVE DEMO WALKTHROUGH (4 TERMINALS)</div>
      <div><b>Step 1:</b> Start Catalog (:9092), Backend (:8080), and open 3 TUI screens (User A × 2, User B × 1).</div>
      <div><b>Step 2:</b> Log in, search manga via gRPC, update chapter in A &rarr; watch Screen 2 sync live via TCP.</div>
      <div><b>Step 3:</b> Trigger Admin chapter release (UDP alert) &rarr; send live messages in WebSocket chat rooms.</div>
      <div><b>Step 4:</b> Stop Catalog (show safe 503 error) &rarr; restart Backend (show data stays saved). <b>Q&amp;A!</b></div>
    </div>
  </div>
  <div class="foot"><span>Thank you for listening! · Questions &amp; Live Demo</span><span>10 / 10</span></div>
</section>

</body>
</html>
"""


# ==================== SIMPLE EDITABLE PPTX BUILDER ====================
def set_bg(slide, color: RGBColor):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def rect(slide, l, t, w, h, fill_c, border_c=None, bpt=1.0, rounded=True):
    st = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    sh = slide.shapes.add_shape(st, Inches(l), Inches(t), Inches(w), Inches(h))
    if rounded and len(sh.adjustments) > 0:
        sh.adjustments[0] = 0.06
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill_c
    if border_c:
        sh.line.color.rgb = border_c
        sh.line.width = Pt(bpt)
    else:
        sh.line.fill.background()
    return sh


def txt(slide, l, t, w, h, text, size=14, bold=False, color=C_SLATE, align=PP_ALIGN.LEFT, font="Segoe UI"):
    tb = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = text
    r.font.name = font
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = color
    return tb


def bullets(slide, l, t, w, h, items: list[tuple[str, str]], size=14, space_after=9):
    tb = slide.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.2
        r0 = p.add_run()
        r0.text = "• "
        r0.font.name = "Segoe UI"
        r0.font.size = Pt(size)
        r0.font.bold = True
        r0.font.color.rgb = C_TEAL
        if lead:
            r1 = p.add_run()
            r1.text = lead + " "
            r1.font.name = "Segoe UI"
            r1.font.size = Pt(size)
            r1.font.bold = True
            r1.font.color.rgb = C_NAVY_DARK
        r2 = p.add_run()
        r2.text = body
        r2.font.name = "Segoe UI"
        r2.font.size = Pt(size)
        r2.font.color.rgb = C_SLATE


def chrome(slide, kicker: str, title: str, num: int, vn_notes: str):
    set_bg(slide, C_WHITE)
    rect(slide, 0, 0, 13.333, 0.09, C_TEAL, rounded=False)
    txt(slide, 0.62, 0.24, 9.0, 0.28, kicker.upper(), size=10.5, bold=True, color=C_TEAL)
    txt(slide, 0.62, 0.48, 12.1, 0.56, title, size=26, bold=True, color=C_NAVY_DARK)
    rect(slide, 0.62, 1.09, 12.1, 0.03, C_TEAL, rounded=False)
    rect(slide, 0.62, 7.02, 12.1, 0.012, C_BORDER, rounded=False)
    txt(slide, 0.62, 7.08, 8.0, 0.28, "MangaHub · IT096IIU", size=10, color=C_MUTED)
    txt(slide, 10.8, 7.08, 1.92, 0.28, f"{num} / 10", size=10, bold=True, color=C_MUTED, align=PP_ALIGN.RIGHT)
    slide.notes_slide.notes_text_frame.text = vn_notes


def card(slide, l, t, w, h, heading: str, body: str | None = None, blist=None, accent=C_TEAL, bg=C_LIGHT, bsize=13.5):
    rect(slide, l, t, w, h, bg, border_c=C_BORDER, bpt=0.9)
    rect(slide, l, t, w, 0.07, accent, rounded=False)
    txt(slide, l + 0.16, t + 0.15, w - 0.32, 0.38, heading, size=15.5, bold=True, color=C_NAVY_DARK)
    if body:
        txt(slide, l + 0.16, t + 0.56, w - 0.32, h - 0.66, body, size=bsize, color=C_SLATE)
    if blist:
        bullets(slide, l + 0.14, t + 0.58, w - 0.28, h - 0.66, blist, size=bsize)


def add_tbl(slide, l, t, w, h, headers, rows, widths, fsize=12.5):
    sh = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(l), Inches(t), Inches(w), Inches(h))
    tbl = sh.table
    for i, cw in enumerate(widths):
        tbl.columns[i].width = Inches(cw)
    for ci, hd in enumerate(headers):
        c = tbl.cell(0, ci)
        c.fill.solid()
        c.fill.fore_color.rgb = C_NAVY
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = c.text_frame.paragraphs[0]
        r = p.add_run()
        r.text = hd
        r.font.name = "Segoe UI"
        r.font.size = Pt(fsize)
        r.font.bold = True
        r.font.color.rgb = C_WHITE
    for ri, row in enumerate(rows):
        for ci, val in enumerate(row):
            c = tbl.cell(ri + 1, ci)
            c.fill.solid()
            c.fill.fore_color.rgb = C_GREEN_BG if val == "PASS" else (C_LIGHT if ri % 2 == 1 else C_WHITE)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = c.text_frame.paragraphs[0]
            if val == "PASS":
                p.alignment = PP_ALIGN.CENTER
            r = p.add_run()
            r.text = val
            r.font.name = "Segoe UI"
            r.font.size = Pt(fsize)
            r.font.bold = (ci == 0 or val == "PASS")
            r.font.color.rgb = C_GREEN_TXT if val == "PASS" else C_SLATE


SPEAKER_SCRIPTS = [
    {
        "slide": 1,
        "title": "Title — MangaHub",
        "speaker": "NGUYEN QUANG MINH (ITITWE23049)",
        "duration": "~30 sec",
        "en": (
            "Good morning/afternoon teacher. Today our team — Nguyen Minh Quan, Nguyen Quang Minh, and Nguyen Nhut Huy — "
            "will present our Net-Centric Programming project: MangaHub. "
            "MangaHub is a multi-protocol manga tracking application built in Go that runs right in the terminal, "
            "combining HTTP REST, raw TCP, UDP, WebSocket, gRPC, and SQLite."
        ),
        "vi": (
            "Chào thầy. Hôm nay nhóm tụi em gồm Nguyễn Minh Quân, Nguyễn Quang Minh và Nguyễn Nhựt Huy "
            "xin trình bày đồ án môn Lập trình mạng: MangaHub — ứng dụng terminal viết bằng Go kết hợp đủ 5 giao thức HTTP, TCP, UDP, WebSocket, gRPC và SQLite."
        ),
    },
    {
        "slide": 2,
        "title": "What Is MangaHub? (F01–F06)",
        "speaker": "NGUYEN QUANG MINH (ITITWE23049)",
        "duration": "~45 sec",
        "en": (
            "First, what does MangaHub actually do? It tracks manga metadata and personal reading progress — it does not host manga page images. "
            "It connects six features in one working app: "
            "F01 for accounts and login, F02 to search 54 seeded manga, F03 to sync your reading progress live across two screens, "
            "F04 for new-chapter popup alerts, F05 for live room chat, and F06 for running the Catalog as a separate gRPC service."
        ),
        "vi": (
            "MangaHub dùng để tìm truyện, lưu tiến độ đọc, đồng bộ giữa 2 màn hình, nhận thông báo chương mới và chat theo phòng — không lưu ảnh truyện. "
            "Toàn bộ 6 tính năng F01 đến F06 chạy chung trong 1 ứng dụng kết nối thật, không phải 5 demo rời rạc."
        ),
    },
    {
        "slide": 3,
        "title": "How the 3 Programs Connect (Architecture)",
        "speaker": "NGUYEN QUANG MINH (ITITWE23049)",
        "duration": "~1 min",
        "en": (
            "Here is how our system runs as three completely independent Go programs. "
            "On the left is cmd/tui — users can open multiple terminals at the same time. "
            "In the middle is cmd/backend — our Gin gateway and real-time hubs, which owns mangahub.db for accounts, libraries, and chat history. "
            "On the right is cmd/catalog — a separate gRPC server on port 9092 that owns catalog.db with 54 manga titles. "
            "Notice two key design rules: Backend and Catalog never share a database file, and one verified JWT token protects HTTP, TCP, and WebSocket."
        ),
        "vi": (
            "Hệ thống chạy 3 chương trình Go độc lập trên 3 terminal: bên trái là TUI, ở giữa là Backend kèm mangahub.db (tài khoản, thư viện, chat), "
            "bên phải là Catalog gRPC riêng ở cổng 9092 kèm catalog.db (54 truyện). "
            "Nhấn mạnh 2 điểm: 2 server không dùng chung file DB, và 1 JWT duy nhất bảo vệ cả HTTP, TCP và WebSocket."
        ),
    },
    {
        "slide": 4,
        "title": "Why We Used 5 Different Protocols",
        "speaker": "NGUYEN MINH QUAN (ITITIU22130)",
        "duration": "~1 min",
        "en": (
            "Why did we choose each protocol? Each one matches a specific job. "
            "HTTP REST on 8080 handles request-response actions like login and saving chapters with clear status codes. "
            "Raw TCP on 9090 keeps an open, reliable stream so the backend can push chapter updates immediately to your second screen using newline-framed JSON. "
            "UDP on 9091 sends fast, lightweight chapter alerts where dropping a single advisory packet is acceptable. "
            "WebSocket on /ws gives two-way live chat without polling. "
            "And gRPC on 9092 gives a typed contract with strict 2-to-3-second timeouts between Backend and Catalog. "
            "Redis is optional in Spec v3.0, so we kept SQLite to focus on security and reliability."
        ),
        "vi": (
            "Mỗi giao thức được chọn đúng thế mạnh: HTTP cho thao tác yêu cầu-phản hồi có mã lỗi rõ ràng; TCP giữ kết nối dài để đẩy tiến độ sang màn hình 2 (dùng ký tự xuống dòng \\n tách gói); "
            "UDP phát cảnh báo nhanh nhẹ chấp nhận mất gói; WebSocket chat 2 chiều không cần polling; gRPC có schema chặt và timeout 2-3 giây giữa 2 server. Redis tùy chọn nên nhóm không cài thêm."
        ),
    },
    {
        "slide": 5,
        "title": "Interactive Terminal UI (Go + tview)",
        "speaker": "NGUYEN NHUT HUY (ITITIU24023)",
        "duration": "~45 sec",
        "en": (
            "These are real screenshots of our Go terminal UI built with rivo/tview. "
            "On the left is the F10 Account screen for login and registration, which saves your local session automatically. "
            "On the right is the F1 Catalog screen showing live search results from gRPC and the full details panel. "
            "Users switch tabs quickly with F1 through F5 and F10. "
            "All network requests and TCP, UDP, and WebSocket listeners run in background goroutines, so the screen never freezes."
        ),
        "vi": (
            "Đây là ảnh thật giao diện TUI viết bằng Go + tview: bên trái là tab F10 đăng nhập/đăng ký (tự lưu session), bên phải là tab F1 tìm truyện qua gRPC. "
            "Người dùng bấm F1-F5 và F10 để chuyển tab; mọi gọi mạng và luồng TCP/UDP/WS đều chạy nền nên giao diện không bao giờ bị đơ."
        ),
    },
    {
        "slide": 6,
        "title": "Flow 1 — Live Reading Progress Sync",
        "speaker": "NGUYEN NHUT HUY (ITITIU24023)",
        "duration": "~1 min",
        "en": (
            "Let's trace our first key end-to-end flow: live progress sync in four steps. "
            "Step 1: User A updates a chapter on Screen 1 using HTTP PUT with their JWT. "
            "Step 2: Backend calls the Catalog server over gRPC with a 2-second deadline to verify the maximum chapter count. "
            "Step 3: If valid, Backend saves the chapter and increments its version in SQLite. "
            "Step 4: Backend pushes the new chapter over TCP to User A's Screen 2 right away, with zero manual refresh. "
            "Screen 1 excludes itself from echo using its session ID, other accounts stay completely isolated, and invalid chapters return HTTP 400."
        ),
        "vi": (
            "Luồng 1 gồm đúng 4 bước: (1) User A sửa chapter ở Màn hình 1 qua HTTP kèm JWT -> (2) Backend hỏi Catalog qua gRPC (timeout 2s) để kiểm tra tổng chương -> "
            "(3) Hợp lệ thì lưu SQLite tăng version -> (4) Đẩy qua TCP sang Màn hình 2 cập nhật ngay không cần refresh. "
            "Màn hình 1 không bị dội lại (nhờ X-Session-ID), tài khoản khác bị cô lập hoàn toàn, nhập vượt chương bị chặn 400."
        ),
    },
    {
        "slide": 7,
        "title": "Flow 2 — Chapter Alerts (UDP) & Live Chat (WebSocket)",
        "speaker": "NGUYEN MINH QUAN (ITITIU22130)",
        "duration": "~1 min",
        "en": (
            "Next are our two real-time community features. "
            "On the left, UDP chapter alerts: releasing a new chapter requires both a valid JWT and the secret Admin Key. "
            "Catalog enforces strictly increasing chapters and rejects duplicates with HTTP 409 before any UDP alert is sent. "
            "Only subscribed screens get the datagram, and even if UDP is unavailable, the chapter still saves safely. "
            "On the right, WebSocket chat: users must present a valid JWT to join. "
            "Rooms like general and spoilers are strictly isolated, messages save to SQLite so the last 50 messages replay after a restart, "
            "and if one user disconnects, everyone else keeps chatting normally."
        ),
        "vi": (
            "Bên trái là UDP cảnh báo chương mới: cần cả JWT lẫn Admin Key; Catalog chặn phát hành trùng bằng mã 409 trước khi bắn UDP; chỉ ai bấm Subscribe mới nhận. "
            "Bên phải là Chat WebSocket: bắt buộc có JWT mới kết nối được; phòng general và spoilers tách biệt; lưu SQLite nên tải lại 50 tin gần nhất sau khi restart; 1 người thoát không làm sập phòng."
        ),
    },
    {
        "slide": 8,
        "title": "Tested Under Real Sockets, Failures & Restarts",
        "speaker": "NGUYEN NHUT HUY (ITITIU24023)",
        "duration": "~45 sec",
        "en": (
            "To verify everything honestly, we ran automated tests against real compiled processes and real sockets — not mocked demos. "
            "Our connected verifier passed 19 out of 19 live checks, our Postman Newman suite passed 64 out of 64 requests with 128 assertions, "
            "and all 9 Go packages passed with Go's race detector enabled. "
            "When we stop the Catalog server, the TUI shows a controlled 503 error in 0.02 seconds without corrupting SQLite. "
            "Missing or expired tokens are blocked across HTTP, TCP, and WebSocket, and all data survives a full backend restart."
        ),
        "vi": (
            "Nhóm chạy kiểm thử tự động trên tiến trình và socket thật: 19/19 bài test đa tiến trình pass, 64/64 request Postman (128 assertion) pass, và 9/9 package Go pass với cờ -race. "
            "Khi tắt Catalog, TUI báo lỗi 503 gọn gàng sau 0.02 giây không làm hỏng dữ liệu; tắt mở lại Backend dữ liệu vẫn còn nguyên."
        ),
    },
    {
        "slide": 9,
        "title": "Real Bug We Fixed & Honest Limitations",
        "speaker": "NGUYEN QUANG MINH (ITITWE23049)",
        "duration": "~1 min",
        "en": (
            "One real defect we caught during testing was very instructive. "
            "Initially our unit tests were green, but when we tested real sockets across processes, 3 of 12 checks failed: "
            "TCP and WebSocket allowed connections without a JWT, and library writes still returned 200 even after the Catalog server stopped. "
            "We fixed this by enforcing one strict JWT check across all three protocols and making catalog validation fail-closed before writing to SQLite — bringing results to 19 out of 19. "
            "We also recognize four clear limitations: UDP alerts are best-effort, TCP only pushes to online sessions, "
            "the classroom setup runs on localhost without TLS or Redis, and a single SQLite file is designed for local scale."
        ),
        "vi": (
            "Lỗi thật đáng chú ý nhất: lúc đầu unit test xanh hết nhưng khi chạy test đa tiến trình thì fail 3/12 check — TCP và Chat lọt kết nối không JWT, tắt Catalog vẫn cho lưu chapter. "
            "Nhóm sửa lại kiểm tra JWT thống nhất ở cả 3 giao thức và chặn lưu DB khi Catalog lỗi -> lên 19/19 pass. "
            "Bên phải là 4 giới hạn trung thực: UDP có thể mất gói, TCP không có hàng đợi offline, chạy localhost chưa có TLS/Redis, và SQLite chỉ hợp quy mô lớp học."
        ),
    },
    {
        "slide": 10,
        "title": "Team Contributions & Live Demo Plan",
        "speaker": "ALL 3 MEMBERS (QUAN -> MINH -> HUY)",
        "duration": "~30 sec (transition into Live Demo)",
        "en": (
            "To summarize our team roles: Quan owns the gRPC Catalog service and UDP alerts; "
            "Minh owns the Gin backend, JWT authentication, SQLite storage, and TCP/WebSocket hubs; "
            "and Huy owns the Go terminal UI, background workers, and automated API testing. "
            "Now we will switch to our 4 terminals for the live demo: starting Catalog, Backend, and 3 TUI screens, "
            "demonstrating login, gRPC search, live TCP sync, UDP alerts, WebSocket chat, catalog outage recovery, and backend restart. Thank you!"
        ),
        "vi": (
            "Tổng kết phân công 3 thành viên (Quân làm Catalog gRPC & UDP; Minh làm Backend, Auth JWT & TCP/WS; Huy làm TUI & kiểm thử) "
            "rồi mời thầy xem phần Demo trực tiếp trên 4 cửa sổ terminal theo đúng 4 bước trên màn hình. Cảm ơn thầy!"
        ),
    },
]


def format_slide_note(idx_1based: int) -> str:
    sc = SPEAKER_SCRIPTS[idx_1based - 1]
    return (
        f"[SLIDE {sc['slide']}: {sc['title']}]\n"
        f"Người trình bày: {sc['speaker']}  |  Thời lượng: {sc['duration']}\n\n"
        f"=== LỜI NÓI TIẾNG ANH (READ OUT LOUD) ===\n{sc['en']}\n\n"
        f"=== Ý CHÍNH TIẾNG VIỆT (HIỂU ĐỂ NÓI TỰ NHIÊN / TRẢ LỜI VIVA) ===\n{sc['vi']}"
    )


def build_speaker_script_docx(out_docx: Path) -> None:
    """Export clean, printable Word document containing the complete speaking script for all 10 slides."""
    doc = Document()
    for sec in doc.sections:
        sec.page_width = DocxInches(8.27)
        sec.page_height = DocxInches(11.69)
        sec.top_margin = DocxInches(0.65)
        sec.bottom_margin = DocxInches(0.65)
        sec.left_margin = DocxInches(0.70)
        sec.right_margin = DocxInches(0.70)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = DocxPt(10)
    normal.font.color.rgb = DocxRGB(0x00, 0x00, 0x00)

    p = doc.add_paragraph()
    r = p.add_run("MANGAHUB — PRESENTATION SPEAKER SCRIPT (10 SLIDES, ~7–8 MIN TALK + 5–7 MIN LIVE DEMO)")
    r.bold = True
    r.font.size = DocxPt(13)

    p2 = doc.add_paragraph()
    p2.paragraph_format.space_after = DocxPt(10)
    r2 = p2.add_run(
        "Team: NGUYEN MINH QUAN (ITITIU22130) · NGUYEN QUANG MINH (ITITWE23049) · NGUYEN NHUT HUY (ITITIU24023)\n"
        "Course: IT096IIU — Net-Centric Programming | Use alongside MangaHub_Slides_Simple.pptx (same script is also inside PowerPoint Speaker Notes)."
    )
    r2.font.size = DocxPt(9.5)

    for sc in SPEAKER_SCRIPTS:
        h = doc.add_paragraph()
        h.paragraph_format.space_before = DocxPt(8)
        h.paragraph_format.space_after = DocxPt(2)
        rh = h.add_run(f"Slide {sc['slide']}: {sc['title']}   —   {sc['speaker']} ({sc['duration']})")
        rh.bold = True
        rh.font.size = DocxPt(11)

        pe = doc.add_paragraph()
        pe.paragraph_format.space_after = DocxPt(3)
        pe.paragraph_format.line_spacing = 1.15
        r_lbl = pe.add_run("English Script: ")
        r_lbl.bold = True
        pe.add_run(sc["en"])

        pv = doc.add_paragraph()
        pv.paragraph_format.space_after = DocxPt(6)
        pv.paragraph_format.line_spacing = 1.15
        rv_lbl = pv.add_run("Tóm tắt tiếng Việt: ")
        rv_lbl.bold = True
        rv_txt = pv.add_run(sc["vi"])
        rv_txt.italic = True

    doc.save(str(out_docx))


def build_pptx(out_pptx: Path, arch_png: Path, sync_png: Path, req_count: int, conn_pass: int, conn_total: int):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # SLIDE 1
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, C_NAVY_DARK)
    rect(s1, 0, 0, 13.333, 0.12, C_MINT, rounded=False)
    pbox = rect(s1, 0.78, 0.62, 4.3, 0.44, RGBColor(0x16, 0x3E, 0x52), border_c=C_MINT)
    pbox.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    pp = pbox.text_frame.paragraphs[0]
    pp.alignment = PP_ALIGN.CENTER
    pr = pp.add_run()
    pr.text = "IT096IIU · NET-CENTRIC PROGRAMMING"
    pr.font.name = "Segoe UI"
    pr.font.size = Pt(11)
    pr.font.bold = True
    pr.font.color.rgb = C_MINT

    txt(s1, 0.78, 1.24, 11.7, 1.0, "MangaHub", size=54, bold=True, color=C_WHITE)
    txt(s1, 0.78, 2.26, 11.7, 0.55, "A Multi-Protocol Manga Tracker Built in Go", size=22, color=RGBColor(0xCB, 0xD5, 0xE1))
    rect(s1, 0.78, 2.92, 2.0, 0.07, C_MINT, rounded=False)
    txt(s1, 0.78, 3.16, 11.7, 0.44, "HTTP REST  ·  TCP Sync  ·  UDP Alerts  ·  WebSocket Chat  ·  gRPC Catalog  ·  SQLite  ·  Terminal UI", size=12.5, bold=True, color=C_MINT, font="Consolas")

    for i, (n, sid, role, _) in enumerate(SIMPLE_MEMBERS):
        x = 0.78 + i * 3.98
        rect(s1, x, 3.92, 3.76, 2.05, RGBColor(0x14, 0x32, 0x4B), border_c=RGBColor(0x2B, 0x57, 0x73))
        rect(s1, x, 3.92, 3.76, 0.08, C_MINT, rounded=False)
        txt(s1, x + 0.18, 4.16, 3.4, 0.4, n, size=15.5, bold=True, color=C_WHITE)
        txt(s1, x + 0.18, 4.60, 3.4, 0.35, sid, size=13, bold=True, color=C_MINT, font="Consolas")
        txt(s1, x + 0.18, 5.02, 3.4, 0.78, role, size=12, color=RGBColor(0xCB, 0xD5, 0xE1))

    rect(s1, 0.78, 6.48, 11.77, 0.015, RGBColor(0x33, 0x55, 0x70), rounded=False)
    txt(s1, 0.78, 6.62, 8.2, 0.34, "International University — VNU-HCM · School of Computer Science & Engineering", size=11, color=RGBColor(0x94, 0xA3, 0xB8))
    txt(s1, 9.0, 6.62, 3.55, 0.34, f"Spec v3.0 · {REPORT_DATE}", size=11, color=RGBColor(0x94, 0xA3, 0xB8), align=PP_ALIGN.RIGHT)
    s1.notes_slide.notes_text_frame.text = format_slide_note(1)

    # SLIDE 2
    s2 = prs.slides.add_slide(blank)
    chrome(s2, "Overview", "What Is MangaHub?", 2, format_slide_note(2))
    txt(s2, 0.62, 1.24, 12.1, 0.46, "A terminal app to search manga, track chapters, sync screens live, get alerts, and chat — without hosting images.", size=14.5, bold=True, color=C_SLATE)
    f_cards = [
        ("F01 · Accounts & Login", "Sign up, log in safely with hashed passwords & JWT tokens. Each user's data stays private.", C_NAVY),
        ("F02 · Search Manga", "Browse 54 seeded manga across 26 genres by title, author, or genre with full details.", C_AMBER),
        ("F03 · Live Progress Sync", "Save your chapter in Screen 1 — Screen 2 updates right away without pressing refresh.", C_TEAL),
        ("F04 · New Chapter Alerts", "When an admin releases a new chapter, subscribed screens get an instant popup alert.", C_AMBER),
        ("F05 · Live Chat Rooms", "Chat live in separate rooms (general, spoilers). History reloads after restart.", C_TEAL),
        ("F06 · Separate Catalog", "Catalog runs as its own gRPC server. If it stops, the app shows a safe error instead of crashing.", C_NAVY),
    ]
    for i, (h, b, c) in enumerate(f_cards):
        ci, ri = i % 3, i // 3
        card(s2, 0.62 + ci * 4.10, 1.84 + ri * 2.52, 3.88, 2.30, h, body=b, accent=c, bsize=13)

    # SLIDE 3
    s3 = prs.slides.add_slide(blank)
    chrome(s3, "Architecture", "How the 3 Programs Connect", 3, format_slide_note(3))
    rect(s3, 0.62, 1.22, 12.1, 4.35, C_WHITE, border_c=C_BORDER)
    s3.shapes.add_picture(str(arch_png), Inches(1.18), Inches(1.32), height=Inches(4.15))
    card(s3, 0.62, 5.72, 3.88, 1.15, "3 Independent Apps", body="Catalog, Backend, and TUI launch in separate terminals.", accent=C_NAVY, bsize=11.5)
    card(s3, 4.72, 5.72, 3.88, 1.15, "2 Separate Databases", body="Backend owns users & chat; Catalog owns manga metadata.", accent=C_TEAL, bsize=11.5)
    card(s3, 8.82, 5.72, 3.88, 1.15, "1 Login Token (JWT)", body="Protects HTTP API, TCP sync, and WebSocket chat.", accent=C_AMBER, bsize=11.5)

    # SLIDE 4
    s4 = prs.slides.add_slide(blank)
    chrome(s4, "Technology Choices", "Why We Used 5 Different Protocols", 4, format_slide_note(4))
    add_tbl(
        s4, 0.62, 1.28, 12.1, 4.75,
        ["Protocol & Port", "Used For", "Why It Fits This Job"],
        [
            ["HTTP REST (:8080)", "Login, Search, Library", "Standard request -> response with clear status codes (200, 400, 401, 503)."],
            ["Raw TCP (:9090)", "Sync chapters to Screen 2", "Reliable open connection; backend pushes updates live with newline framing."],
            ["UDP (:9091)", "New-chapter alerts", "Fast, lightweight broadcast; losing one advisory alert is acceptable."],
            ["WebSocket (/ws)", "Live chat rooms", "Two-way real-time messaging without polling; isolates rooms cleanly."],
            ["gRPC (:9092)", "Backend <-> Catalog server", "Fast, typed service-to-service calls with strict 2-3 second timeouts."],
        ],
        [2.5, 3.3, 6.3],
        fsize=12.5,
    )
    rect(s4, 0.62, 6.20, 12.1, 0.66, C_AMBER_BG, border_c=C_AMBER)
    txt(s4, 0.80, 6.32, 11.7, 0.44, "Note on Redis: Optional in Spec v3.0. We focused on SQLite persistence, strong login security, and clean error handling.", size=12, bold=True, color=C_NAVY_DARK)

    # SLIDE 5
    s5 = prs.slides.add_slide(blank)
    chrome(s5, "User Interface", "Interactive Terminal UI (Go + tview)", 5, format_slide_note(5))
    rect(s5, 0.62, 1.24, 5.88, 4.22, RGBColor(0x0B, 0x12, 0x20), border_c=C_NAVY, bpt=1.5)
    s5.shapes.add_picture(str(IMAGES / "tui-account-preview.png"), Inches(1.32), Inches(1.34), height=Inches(3.65))
    txt(s5, 0.74, 5.06, 5.64, 0.32, "F10 Account — Login / Register (auto-saves session)", size=11, bold=True, color=C_MINT, align=PP_ALIGN.CENTER)

    rect(s5, 6.84, 1.24, 5.88, 4.22, RGBColor(0x0B, 0x12, 0x20), border_c=C_NAVY, bpt=1.5)
    s5.shapes.add_picture(str(IMAGES / "tui-catalog-preview.png"), Inches(7.14), Inches(1.34), height=Inches(3.65))
    txt(s5, 6.96, 5.06, 5.64, 0.32, "F1 Catalog — Live gRPC Search & Manga Details", size=11, bold=True, color=C_MINT, align=PP_ALIGN.CENTER)

    card(s5, 0.62, 5.62, 3.88, 1.25, "Easy Hotkeys", body="F1-F5 & F10 switch Catalog, Library, Chat, Alerts, Account.", accent=C_NAVY, bsize=11.5)
    card(s5, 4.72, 5.62, 3.88, 1.25, "Never Freezes", body="Network calls & live sync run safely in background goroutines.", accent=C_TEAL, bsize=11.5)
    card(s5, 8.82, 5.62, 3.88, 1.25, "Multi-Window Ready", body="Open 2-3 terminals at once to demo live sync & isolation.", accent=C_AMBER, bsize=11.5)

    # SLIDE 6
    s6 = prs.slides.add_slide(blank)
    chrome(s6, "How It Works · Flow 1", "Live Reading Progress Sync (HTTP + gRPC + TCP)", 6, format_slide_note(6))
    rect(s6, 0.62, 1.28, 12.1, 2.55, C_WHITE, border_c=C_BORDER)
    s6.shapes.add_picture(str(sync_png), Inches(0.82), Inches(1.38), height=Inches(2.35))
    card(s6, 0.62, 4.08, 3.88, 2.75, "Instant Sync", body="Screen 2 shows the new chapter automatically via TCP — no manual refresh needed.", accent=C_TEAL, bsize=13.5)
    card(s6, 4.72, 4.08, 3.88, 2.75, "Private & No Echo", body="Other accounts never see your library. Screen 1 skips duplicate self-echo using its session ID.", accent=C_NAVY, bsize=13.5)
    card(s6, 8.82, 4.08, 3.88, 2.75, "Safe Validation", body="Negative chapters or numbers above total chapters are blocked with HTTP 400.", accent=C_AMBER, bsize=13.5)

    # SLIDE 7
    s7 = prs.slides.add_slide(blank)
    chrome(s7, "How It Works · Flow 2", "Chapter Alerts (UDP) & Live Chat (WebSocket)", 7, format_slide_note(7))
    card(s7, 0.62, 1.32, 5.88, 5.45, "New Chapter Alerts (UDP :9091)", blist=[
        ("Admin Protection:", "Needs both login JWT and secret Admin Key."),
        ("No Duplicate Releases:", "Catalog rejects same or lower chapter (HTTP 409)."),
        ("Subscribed Only:", "Only TUIs that clicked Subscribe receive the UDP alert."),
        ("Safe Fallback:", "Even if UDP is offline, the new chapter still saves."),
    ], accent=C_AMBER, bg=C_AMBER_BG, bsize=13.5)
    card(s7, 6.84, 1.32, 5.88, 5.45, "Live Discussion Rooms (WS /ws)", blist=[
        ("Login Required:", "Unauthenticated chat connections are rejected (HTTP 401)."),
        ("Room Isolation:", "Messages in general never leak to spoilers."),
        ("Saved History:", "Joining a room replays the last 50 messages from SQLite."),
        ("Clean Disconnect:", "One user leaving never breaks chat for others."),
    ], accent=C_TEAL, bsize=13.5)

    # SLIDE 8
    s8 = prs.slides.add_slide(blank)
    chrome(s8, "Verification", "Tested Under Real Sockets, Failures & Restarts", 8, format_slide_note(8))
    kpis = [
        (f"{conn_pass}/{conn_total}", "Connected Live Checks"),
        (f"{req_count}/{req_count}", "Postman API Tests"),
        ("9 / 9", "Go Race-Free Packages"),
        ("0.02s", "Safe 503 Outage Reply"),
    ]
    for i, (n, l) in enumerate(kpis):
        x = 0.62 + i * 3.08
        rect(s8, x, 1.26, 2.86, 1.28, C_NAVY, border_c=C_TEAL)
        txt(s8, x + 0.1, 1.36, 2.66, 0.58, n, size=28, bold=True, color=C_MINT, align=PP_ALIGN.CENTER)
        txt(s8, x + 0.1, 1.98, 2.66, 0.44, l, size=11.5, color=C_WHITE, align=PP_ALIGN.CENTER)

    add_tbl(
        s8, 0.62, 2.78, 12.1, 4.0,
        ["What We Tested", "What Happened", "Result"],
        [
            ["Stop Catalog Server", "TUI showed a clean 503 error in 0.02s; no bad data saved.", "PASS"],
            ["Missing / Expired Login", "Blocked immediately (401) on HTTP, TCP, and WebSocket.", "PASS"],
            ["Restart Backend Server", "Accounts, reading chapters, and chat messages stayed saved.", "PASS"],
            ["8-12 Parallel Updates", "Every update got a unique version with zero race conditions.", "PASS"],
        ],
        [3.6, 7.1, 1.4],
        fsize=12.5,
    )

    # SLIDE 9
    s9 = prs.slides.add_slide(blank)
    chrome(s9, "Reflection", "Real Bug We Fixed & Honest Limitations", 9, format_slide_note(9))
    card(s9, 0.62, 1.32, 5.88, 5.45, "1 Real Bug We Investigated & Fixed", blist=[
        ("Problem:", "Unit tests passed, but real socket testing failed 3/12 checks — TCP and Chat allowed login without a token, and saving worked even when Catalog was off."),
        ("Fix:", "Required valid JWT across all protocols and blocked library saves whenever Catalog fails."),
        ("Result:", f"Re-tested with real processes — passed {conn_pass}/{conn_total} checks."),
    ], accent=C_RED_TXT, bg=C_RED_BG, bsize=13.5)
    card(s9, 6.84, 1.32, 5.88, 5.45, "Current Limitations", blist=[
        ("Best-Effort UDP:", "Alerts can be lost if the network drops packets."),
        ("Online-Only TCP Sync:", "If Screen 2 was closed, press refresh after reconnecting."),
        ("Classroom Setup:", "Runs on localhost without HTTPS/TLS or Redis cache."),
        ("Single SQLite DB:", "Works great locally, not built for multi-server scale."),
    ], accent=C_AMBER, bg=C_AMBER_BG, bsize=13.5)

    # SLIDE 10
    s10 = prs.slides.add_slide(blank)
    chrome(s10, "Team & Demo", "Team Contributions & Live Demo Plan", 10, format_slide_note(10))
    accents = [C_AMBER, C_NAVY, C_TEAL]
    for i, (n, sid, role, detail) in enumerate(SIMPLE_MEMBERS):
        x = 0.62 + i * 4.10
        card(s10, x, 1.28, 3.88, 2.82, f"{n}\n{sid}", body=f"{role}\n\n{detail}", accent=accents[i], bsize=11.5)

    rect(s10, 0.62, 4.34, 12.1, 2.48, C_NAVY_DARK, border_c=C_MINT, bpt=1.3)
    txt(s10, 0.85, 4.48, 11.6, 0.36, "LIVE DEMO WALKTHROUGH (4 TERMINALS)", size=12.5, bold=True, color=C_MINT, font="Consolas")
    txt(
        s10, 0.85, 4.90, 11.6, 1.82,
        "Step 1: Start Catalog (:9092), Backend (:8080), and open 3 TUI screens (User A x 2, User B x 1).\n"
        "Step 2: Log in, search manga via gRPC, update chapter in A -> watch Screen 2 sync live via TCP.\n"
        "Step 3: Trigger Admin chapter release (UDP alert) -> send live messages in WebSocket chat rooms.\n"
        "Step 4: Stop Catalog (show safe 503 error) -> restart Backend (show data stays saved). Q&A!",
        size=12.5, color=C_WHITE,
    )

    prs.save(str(out_pptx))


def generate_slides() -> None:
    record = json.loads((EVIDENCE / "connected-review-2026-11-20.json").read_text(encoding="utf-8-sig"))
    acceptance = json.loads((EVIDENCE / "postman-feature-acceptance.json").read_text(encoding="utf-8-sig"))
    req_count = sum(p["stats"]["requests"]["total"] for p in acceptance["postman_phases"])
    conn_pass = record["passed"]
    conn_total = len(record["checks"])

    browser = find_browser()
    arch_svg = svg_simple_architecture()
    sync_svg = svg_simple_sync_flow()

    out_pdf_simple = DOCS / "MangaHub_Slides_Simple.pdf"
    out_pptx_simple = DOCS / "MangaHub_Slides_Simple.pptx"

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        html_path = tmp / "slides.html"
        html_path.write_text(build_slides_html(arch_svg, sync_svg, req_count, conn_pass, conn_total), encoding="utf-8")
        res = subprocess.run(
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                "--no-pdf-header-footer",
                f"--print-to-pdf={out_pdf_simple}",
                html_path.as_uri(),
            ],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0 or not out_pdf_simple.exists():
            raise RuntimeError(f"Slide PDF export failed: {res.stderr}")

        arch_png = tmp / "arch_simple.png"
        sync_png = tmp / "sync_simple.png"
        render_svg_to_png(arch_svg, arch_png, 900, 340, browser)
        render_svg_to_png(sync_svg, sync_png, 900, 195, browser)
        build_pptx(out_pptx_simple, arch_png, sync_png, req_count, conn_pass, conn_total)

    out_script_docx = DOCS / "MangaHub_Speaker_Script.docx"
    build_speaker_script_docx(out_script_docx)
    shutil.copyfile(out_script_docx, ROOT / "MangaHub_Speaker_Script.docx")

    # Sync convenient copies; skip locked files gracefully if open in PowerPoint/PDF viewer
    for src, targets in [
        (out_pdf_simple, [ROOT / "MangaHub_Slides_Simple.pdf", DOCS / "MangaHub_Presentation.pdf", ROOT / "MangaHub_Presentation.pdf"]),
        (out_pptx_simple, [ROOT / "MangaHub_Slides_Simple.pptx", DOCS / "MangaHub_Presentation.pptx", ROOT / "MangaHub_Presentation.pptx"]),
    ]:
        for dst in targets:
            try:
                shutil.copyfile(src, dst)
            except PermissionError:
                print(f"Note: Skipped locked file (currently open): {dst}")

    print(
        f"Generated simple 10-slide PDF ({out_pdf_simple.stat().st_size:,} B), "
        f"PPTX with full notes ({out_pptx_simple.stat().st_size:,} B), "
        f"and Speaker Script DOCX ({out_script_docx.stat().st_size:,} B)."
    )


if __name__ == "__main__":
    generate_slides()
