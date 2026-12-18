"""Generate the exact 4-slide presentation deck required by Instructor Tran Khai Minh:
  - T12-slides.pdf  (required submission filename: T<team number>-slides.pdf)
  - T12-slides.pptx (editable PowerPoint with 1-minute + Q&A speaker notes)
  - T12-demo-and-script.docx (printable 1-min slide script + 6-min live demo checklist + Q&A cues)

Structure (strictly 4 slides for 10-minute slot: ~1m slides, ~6m live demo, ~3m Q&A):
  Slide 1 (Before demo): Title — Team 12, Members (Name + Student ID), GitHub link
  Slide 2 (Before demo): Architecture — 3 programs (Catalog gRPC, Backend, TUI) + MangaHub task per protocol (HTTP, TCP, UDP, WS, gRPC)
  Slide 3 (Start of Q&A): AI Usage — 5-row table (AI tool | part or file | what the AI did | what you checked or changed | member)
  Slide 4 (Start of Q&A): What We Learned — 1-2 lines per member (one thing learned + one real bug found and fixed)
"""
from __future__ import annotations

from html import escape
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

from generate_report import AI_USAGE_ROWS, GITHUB_URL, MEMBERS, REPORT_DATE, TEAM_LABEL, find_browser

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "mangahub-main" / "MangaHub-main"
DOCS = MODULE / "docs"

WHAT_WE_LEARNED = [
    (
        "NGUYEN MINH QUAN",
        "ITITIU22130",
        "Learned: Isolating cmd/catalog behind gRPC with strict 2s–3s deadlines prevents catalog outages from corrupting user data.",
        "Bug fixed: Duplicate chapter releases re-sent UDP alerts — added an atomic SQL check (new > current) returning HTTP 409 before UDP fan-out.",
    ),
    (
        "NGUYEN QUANG MINH",
        "ITITWE23049",
        "Learned: Green unit tests can still hide real-socket security gaps; HTTP, TCP, and WebSocket must share one verified JWT identity check.",
        "Bug fixed: Real-process testing caught tokenless TCP auth, unauthenticated /ws upgrade, and fail-open writes when Catalog stopped (fixed: 9/12 -> 19/19 PASS).",
    ),
    (
        "NGUYEN NHUT HUY",
        "ITITIU24023",
        "Learned: Concurrent TUI network workers must guard shared state with a mutex and dispatch all widget updates via tview's QueueUpdateDraw.",
        "Bug fixed: Progress updates echoed back to the sending screen and raced on shutdown — added X-Session-ID exclusion and non-blocking worker stop (0 -race issues).",
    ),
]

SLIDE_NOTES = [
    (
        "[SLIDE 1 / 4 — SHOW BEFORE DEMO (~15 sec)]\n"
        "Speaker: NGUYEN QUANG MINH\n\n"
        "English (Read out loud):\n"
        "\"Good morning teacher. We are Team 12: Nguyen Minh Quan, Nguyen Quang Minh, and Nguyen Nhut Huy. "
        "Our MangaHub repository is at github.com/a1bertnguyen/Manga_Hub_go. Let's quickly overview our architecture before jumping into the live demo.\"\n\n"
        "Tiếng Việt:\n"
        "Chào thầy, tụi em là Nhóm 12 gồm Quân, Minh và Huy. Link GitHub nằm ngay trên slide. Bây giờ tụi em nói nhanh kiến trúc 3 tiến trình trong 45 giây rồi demo trực tiếp ngay."
    ),
    (
        "[SLIDE 2 / 4 — SHOW BEFORE DEMO (~45 sec)]\n"
        "Speaker: NGUYEN MINH QUAN (or NGUYEN QUANG MINH)\n\n"
        "English (Read out loud):\n"
        "\"MangaHub runs as three separate Go programs: cmd/catalog on gRPC port 9092 with catalog.db, cmd/backend with mangahub.db, and multiple cmd/tui terminals. "
        "Each protocol serves a real MangaHub task: HTTP on 8080 handles login, search, library saves, and admin release; "
        "TCP on 9090 pushes live progress to a second TUI of the same account; UDP on 9091 sends new-chapter alerts to subscribed TUIs; "
        "WebSocket on /ws runs isolated chat rooms with SQLite replay; and gRPC connects Backend to Catalog with 2-to-3-second deadlines. "
        "Now let's switch to our pre-started terminals for the 6-minute live demo.\"\n\n"
        "Tiếng Việt:\n"
        "Chỉ nhanh 3 chương trình độc lập và 5 giao thức -> Chuyển thẳng sang các terminal đã mở sẵn để demo 6 phút."
    ),
    (
        "[SLIDE 3 / 4 — SHOW AT START OF Q&A (~3 min)]\n"
        "Speakers: All 3 members answer what they checked/changed in their row.\n\n"
        "English cue:\n"
        "\"Here is our full AI usage table — identical to Section 4.4 of REPORT.pdf. Every AI suggestion was verified against real processes, sockets, and Go's race detector. "
        "Notably, we rejected an early unit-test-only sign-off and built real-socket tests that uncovered 3 security and outage defects.\"\n\n"
        "Tiếng Việt:\n"
        "Bật slide này ngay khi bắt đầu phần hỏi đáp 3 phút. Mỗi bạn sẵn sàng giải thích đúng dòng mình phụ trách (kiểm tra gì, sửa gì)."
    ),
    (
        "[SLIDE 4 / 4 — SHOW AT START OF Q&A]\n"
        "Speakers: Each member reads/explains their own 2 lines if asked.\n\n"
        "English cue:\n"
        "Each member states 1 key engineering lesson and 1 real bug they found and fixed in MangaHub."
    ),
]

# Palette
C_NAVY_DARK = RGBColor(0x0D, 0x21, 0x36)
C_NAVY = RGBColor(0x14, 0x35, 0x50)
C_TEAL = RGBColor(0x0D, 0x6E, 0x7A)
C_MINT = RGBColor(0x2D, 0xD4, 0xBF)
C_AMBER = RGBColor(0xB4, 0x53, 0x09)
C_AMBER_BG = RGBColor(0xFF, 0xFB, 0xEB)
C_SLATE = RGBColor(0x1E, 0x29, 0x3B)
C_MUTED = RGBColor(0x47, 0x55, 0x69)
C_BORDER = RGBColor(0xCB, 0xD5, 0xE1)
C_LIGHT = RGBColor(0xF8, 0xFA, 0xFC)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def svg_3prog_arch() -> str:
    """Crystal-clear Slide 2 diagram: 3 programs + exact MangaHub task for each of the 5 protocols."""
    return """
<svg viewBox="0 0 920 355" width="100%" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <marker id="m-navy" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#143550"/>
    </marker>
    <marker id="m-teal" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#0d6e7a"/>
    </marker>
    <marker id="m-amber" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#b45309"/>
    </marker>
  </defs>

  <!-- Program 1: TUI -->
  <rect x="10" y="10" width="212" height="335" rx="11" fill="#f1f5f9" stroke="#143550" stroke-width="2"/>
  <rect x="10" y="10" width="212" height="38" rx="11" fill="#143550"/>
  <rect x="10" y="34" width="212" height="14" fill="#143550"/>
  <text x="116" y="35" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#ffffff">1. TUI (cmd/tui)</text>

  <rect x="24" y="64" width="184" height="68" rx="8" fill="#ffffff" stroke="#0d6e7a" stroke-width="1.5"/>
  <text x="116" y="88" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" font-weight="700" fill="#0f2942">TUI Session A1 &amp; A2</text>
  <text x="116" y="107" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#334155">Same user · Live TCP sync</text>
  <text x="116" y="122" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10" fill="#0d6e7a">F1-F5 / F10 · rivo/tview</text>

  <rect x="24" y="148" width="184" height="62" rx="8" fill="#ffffff" stroke="#64748b" stroke-width="1.4" stroke-dasharray="5 3"/>
  <text x="116" y="172" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12.5" font-weight="700" fill="#334155">TUI Session B (Other User)</text>
  <text x="116" y="191" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#64748b">Isolated library &amp; chat room</text>

  <rect x="24" y="226" width="184" height="104" rx="8" fill="#ffffff" stroke="#cbd5e1" stroke-width="1.2"/>
  <text x="116" y="248" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="11.5" font-weight="700" fill="#143550">Background Workers</text>
  <text x="116" y="268" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#334155">• HTTP API client (5s timeout)</text>
  <text x="116" y="285" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#334155">• TCP/UDP/WS goroutines</text>
  <text x="116" y="302" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#334155">• Mutex + QueueUpdateDraw</text>
  <text x="116" y="319" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10" fill="#64748b">.tui_session.json (JWT cache)</text>

  <!-- 4 Protocol Connectors with Explicit MangaHub Tasks -->
  <line x1="222" y1="68" x2="404" y2="68" stroke="#143550" stroke-width="2" marker-end="url(#m-navy)" marker-start="url(#m-navy)"/>
  <rect x="232" y="34" width="162" height="30" rx="5" fill="#e6eff6" stroke="#93b4cc"/>
  <text x="313" y="47" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#143550">HTTP REST (:8080)</text>
  <text x="313" y="59" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="9.2" fill="#1e293b">Login · Search · Library · Release</text>

  <line x1="222" y1="146" x2="404" y2="146" stroke="#0d6e7a" stroke-width="2" marker-end="url(#m-teal)" marker-start="url(#m-teal)"/>
  <rect x="232" y="112" width="162" height="30" rx="5" fill="#e0f4f5" stroke="#8ad0d6"/>
  <text x="313" y="125" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#0d6e7a">TCP (:9090 · \\n-JSON)</text>
  <text x="313" y="137" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="9.2" fill="#1e293b">Same-user live progress sync</text>

  <line x1="222" y1="224" x2="404" y2="224" stroke="#b45309" stroke-width="2" stroke-dasharray="5 3" marker-end="url(#m-amber)" marker-start="url(#m-amber)"/>
  <rect x="232" y="190" width="162" height="30" rx="5" fill="#fef3e2" stroke="#eab973"/>
  <text x="313" y="203" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#9a4a0c">UDP (:9091 · Datagrams)</text>
  <text x="313" y="215" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="9.2" fill="#1e293b">New-chapter alerts (subscribed)</text>

  <line x1="222" y1="302" x2="404" y2="302" stroke="#0d6e7a" stroke-width="2" marker-end="url(#m-teal)" marker-start="url(#m-teal)"/>
  <rect x="232" y="268" width="162" height="30" rx="5" fill="#e0f4f5" stroke="#8ad0d6"/>
  <text x="313" y="281" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#0d6e7a">WebSocket (:8080/ws)</text>
  <text x="313" y="293" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="9.2" fill="#1e293b">Isolated chat rooms + 50 replay</text>

  <!-- Program 2: Backend -->
  <rect x="406" y="10" width="206" height="335" rx="11" fill="#effaf9" stroke="#0d6e7a" stroke-width="2"/>
  <rect x="406" y="10" width="206" height="38" rx="11" fill="#0d6e7a"/>
  <rect x="406" y="34" width="206" height="14" fill="#0d6e7a"/>
  <text x="509" y="35" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#ffffff">2. Backend (cmd/backend)</text>

  <rect x="420" y="64" width="178" height="152" rx="8" fill="#ffffff" stroke="#0d6e7a" stroke-width="1.3"/>
  <text x="509" y="86" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="700" fill="#0f2942">Gin Gateway &amp; Hubs</text>
  <text x="509" y="107" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#334155">• HS256 JWT + bcrypt (14)</text>
  <text x="509" y="125" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#334155">• Admin X-Admin-Key gate</text>
  <text x="509" y="143" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#334155">• TCP Hub (X-Session-ID)</text>
  <text x="509" y="161" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#334155">• UDP Subscriber Hub</text>
  <text x="509" y="179" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#334155">• WS Room Hub (16 KiB)</text>
  <text x="509" y="199" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10" font-weight="700" fill="#0d6e7a">Atomic UPDATE RETURNING</text>

  <rect x="420" y="232" width="178" height="98" rx="8" fill="#0f2942"/>
  <text x="509" y="256" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="700" fill="#5eead4">SQLite: mangahub.db</text>
  <text x="509" y="276" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#e2e8f0">• users (hashed passwords)</text>
  <text x="509" y="294" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#e2e8f0">• user_progress (+ version)</text>
  <text x="509" y="312" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#e2e8f0">• chat_messages</text>

  <!-- gRPC Connector -->
  <line x1="612" y1="168" x2="722" y2="168" stroke="#b45309" stroke-width="2.4" marker-end="url(#m-amber)" marker-start="url(#m-amber)"/>
  <rect x="617" y="114" width="100" height="46" rx="5" fill="#fef3e2" stroke="#eab973"/>
  <text x="667" y="129" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" font-weight="700" fill="#9a4a0c">gRPC (:9092)</text>
  <text x="667" y="142" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="8.8" fill="#334155">Search · Details</text>
  <text x="667" y="153" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="8.8" fill="#334155">Validate · Release</text>
  <text x="667" y="185" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="9.5" font-weight="700" fill="#b45309">2s–3s deadlines</text>

  <!-- Program 3: Catalog gRPC -->
  <rect x="724" y="10" width="186" height="335" rx="11" fill="#fffaf2" stroke="#b45309" stroke-width="2"/>
  <rect x="724" y="10" width="186" height="38" rx="11" fill="#b45309"/>
  <rect x="724" y="34" width="186" height="14" fill="#b45309"/>
  <text x="817" y="35" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13.5" font-weight="700" fill="#ffffff">3. Catalog (cmd/catalog)</text>

  <rect x="738" y="64" width="158" height="152" rx="8" fill="#ffffff" stroke="#b45309" stroke-width="1.3"/>
  <text x="817" y="88" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="700" fill="#0f2942">gRPC Service</text>
  <text x="817" y="110" text-anchor="middle" font-family="Consolas, monospace" font-size="10.2" fill="#334155">SearchManga()</text>
  <text x="817" y="130" text-anchor="middle" font-family="Consolas, monospace" font-size="10.2" fill="#334155">GetManga()</text>
  <text x="817" y="150" text-anchor="middle" font-family="Consolas, monospace" font-size="10.2" fill="#334155">UpdateChapters()</text>
  <text x="817" y="176" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="9.8" font-weight="700" fill="#b45309">proto/manga.proto</text>
  <text x="817" y="195" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="9.5" fill="#475569">Outage -> HTTP 503</text>

  <rect x="738" y="232" width="158" height="98" rx="8" fill="#7c2d12"/>
  <text x="817" y="256" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="12" font-weight="700" fill="#fde68a">SQLite: catalog.db</text>
  <text x="817" y="278" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#fef3c7">• manga table</text>
  <text x="817" y="296" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#fef3c7">• 54 seeded titles</text>
  <text x="817" y="314" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="10.5" fill="#fef3c7">• 26 genres</text>
</svg>
"""


def render_svg_to_png(svg_markup: str, out_png: Path, width_px: int, height_px: int, browser: str) -> None:
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"/>
    <style>
      @page {{ size: {width_px}px {height_px}px; margin: 0; }}
      html, body {{ margin: 0; padding: 0; width: {width_px}px; height: {height_px}px; background: #ffffff; overflow: hidden; display:flex; align-items:center; justify-content:center; }}
      svg {{ width: {width_px - 8}px; height: auto; max-height: {height_px - 8}px; }}
    </style></head><body>{svg_markup}</body></html>"""
    with tempfile.TemporaryDirectory() as tmp:
        hp = Path(tmp) / "d.html"
        pp = Path(tmp) / "d.pdf"
        hp.write_text(html, encoding="utf-8")
        subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer", f"--print-to-pdf={pp}", hp.as_uri()],
            check=True,
            capture_output=True,
        )
        doc = pymupdf.open(str(pp))
        doc[0].get_pixmap(dpi=220).save(str(out_png))
        doc.close()


def build_4slides_html(arch_svg: str) -> str:
    ai_rows_html = "\n".join(
        f"""<tr>
          <td><strong>{escape(tool)}</strong></td>
          <td><code>{escape(part)}</code></td>
          <td>{escape(did)}</td>
          <td>{escape(checked)}</td>
          <td><strong>{escape(member)}</strong></td>
        </tr>"""
        for tool, part, did, checked, member in AI_USAGE_ROWS
    )

    learned_html = "\n".join(
        f"""<div class="lcard {'amber' if i==0 else ('navy' if i==1 else '')}">
          <div class="lhead">
            <span class="lname">{escape(name)}</span>
            <span class="lid">{escape(sid)}</span>
          </div>
          <p class="lline"><strong>One thing learned:</strong> {escape(learned.removeprefix('Learned: '))}</p>
          <p class="lline"><strong>Real bug found &amp; fixed:</strong> {escape(bug.removeprefix('Bug fixed: '))}</p>
        </div>"""
        for i, (name, sid, learned, bug) in enumerate(WHAT_WE_LEARNED)
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>T12-slides — MangaHub ({TEAM_LABEL})</title>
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
    padding: 0.46in 0.64in 0.40in 0.64in;
    position: relative;
    overflow: hidden;
    page-break-after: always;
    break-after: page;
    background: #ffffff;
    display: flex;
    flex-direction: column;
  }}
  .slide:last-child {{ page-break-after: auto; break-after: auto; }}

  /* Slide 1 Hero */
  .hero {{
    background: linear-gradient(135deg, #0b1c2e 0%, #143550 55%, #0d5c68 100%);
    color: #f8fafc;
    padding: 0.62in 0.78in 0.50in 0.78in;
    justify-content: space-between;
  }}
  .pill {{
    display: inline-block;
    font-size: 11.5pt;
    font-weight: 700;
    letter-spacing: 1.3px;
    text-transform: uppercase;
    color: #5eead4;
    background: rgba(94, 234, 212, 0.14);
    border: 1px solid rgba(94, 234, 212, 0.42);
    padding: 6px 16px;
    border-radius: 999px;
  }}
  .hero h1 {{ font-size: 56pt; font-weight: 800; margin: 16px 0 6px 0; letter-spacing: -1px; line-height: 1; color: #ffffff; }}
  .hero-sub {{ font-size: 20pt; color: #cbd5e1; margin: 0 0 18px 0; }}
  .accent {{ width: 150px; height: 5px; border-radius: 3px; background: linear-gradient(90deg, #2dd4bf, #38bdf8); margin-bottom: 16px; }}
  .gh-box {{
    display: inline-block;
    background: rgba(255, 255, 255, 0.11);
    border: 1.5px solid #5eead4;
    border-radius: 8px;
    padding: 9px 18px;
    font-family: Consolas, monospace;
    font-size: 13.5pt;
    font-weight: 700;
    color: #ffffff;
  }}
  .gh-box span {{ color: #5eead4; margin-right: 8px; }}
  .team-3 {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; }}
  .mcard {{
    background: rgba(255,255,255,0.09);
    border: 1px solid rgba(255,255,255,0.22);
    border-top: 3.5px solid #2dd4bf;
    border-radius: 10px;
    padding: 15px 18px;
  }}
  .mname {{ font-size: 14.5pt; font-weight: 700; color: #ffffff; }}
  .mid {{ font-family: Consolas, monospace; font-size: 12pt; color: #5eead4; margin-top: 4px; }}
  .mrole {{ font-size: 10.5pt; color: #cbd5e1; margin-top: 6px; }}
  .hero-foot {{
    display: flex;
    justify-content: space-between;
    font-size: 10.5pt;
    color: #94a3b8;
    border-top: 1px solid rgba(255,255,255,0.16);
    padding-top: 10px;
  }}

  /* Standard Slides */
  .head {{
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    border-bottom: 2.5px solid #0d6e7a;
    padding-bottom: 8px;
    margin-bottom: 14px;
  }}
  .kicker {{ font-size: 10pt; font-weight: 700; text-transform: uppercase; letter-spacing: 1px; color: #0d6e7a; }}
  .title {{ margin: 2px 0 0 0; font-size: 25pt; font-weight: 800; color: #0f2942; letter-spacing: -0.4px; line-height: 1.08; }}
  .phase-badge {{
    font-family: Consolas, monospace;
    font-size: 10pt;
    font-weight: 700;
    color: #0d6e7a;
    background: #e6f6f7;
    border: 1px solid #99d5da;
    padding: 5px 11px;
    border-radius: 6px;
  }}
  .phase-badge.qa {{ color: #9a4a0c; background: #fef3e2; border-color: #eab973; }}
  .body {{ flex: 1; display: flex; flex-direction: column; }}
  .foot {{
    margin-top: auto;
    padding-top: 8px;
    border-top: 1px solid #e2e8f0;
    display: flex;
    justify-content: space-between;
    font-size: 10pt;
    color: #64748b;
  }}

  /* Slide 2 */
  .diag-box {{
    border: 1px solid #cbd5e1;
    border-radius: 10px;
    padding: 8px 12px;
    background: #ffffff;
    display: flex;
    align-items: center;
    justify-content: center;
    flex: 1;
    margin-bottom: 12px;
  }}
  .proto-strip {{
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    gap: 10px;
  }}
  .pchip {{
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-top: 3.5px solid #0d6e7a;
    border-radius: 7px;
    padding: 8px 10px;
  }}
  .pchip.navy {{ border-top-color: #143550; }}
  .pchip.amber {{ border-top-color: #b45309; }}
  .pchip b {{ display: block; font-size: 10.5pt; color: #0f2942; margin-bottom: 2px; }}
  .pchip span {{ font-size: 9.4pt; color: #334155; line-height: 1.3; display: block; }}

  /* Slide 3 AI Table */
  table.aitbl {{ width: 100%; border-collapse: collapse; font-size: 10.6pt; }}
  table.aitbl th {{ background: #143550; color: #ffffff; text-align: left; padding: 9px 10px; font-size: 10.3pt; }}
  table.aitbl td {{ padding: 9px 10px; border-bottom: 1px solid #d5e2ec; vertical-align: top; line-height: 1.38; }}
  table.aitbl tr:nth-child(even) td {{ background: #f8fafc; }}
  code {{ font-family: Consolas, monospace; font-size: 9.5pt; background: #eef2f6; padding: 1px 4px; border-radius: 3px; color: #0f2942; }}

  /* Slide 4 What We Learned */
  .learn-stack {{ display: flex; flex-direction: column; gap: 14px; flex: 1; justify-content: center; }}
  .lcard {{
    background: #f8fafc;
    border: 1px solid #cbd5e1;
    border-left: 6px solid #0d6e7a;
    border-radius: 9px;
    padding: 15px 20px;
  }}
  .lcard.amber {{ border-left-color: #b45309; background: #fffdf7; }}
  .lcard.navy {{ border-left-color: #143550; }}
  .lhead {{ display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 7px; }}
  .lname {{ font-size: 15pt; font-weight: 800; color: #0f2942; }}
  .lid {{ font-family: Consolas, monospace; font-size: 11.5pt; font-weight: 700; color: #0d6e7a; background: #e6f6f7; padding: 2px 9px; border-radius: 5px; }}
  .lline {{ margin: 0 0 5px 0; font-size: 12.2pt; line-height: 1.42; color: #1e293b; }}
  .lline:last-child {{ margin-bottom: 0; }}
  .lline strong {{ color: #0f2942; }}
</style>
</head>
<body>

<!-- ==================== SLIDE 1: TITLE (BEFORE DEMO) ==================== -->
<section class="slide hero">
  <div>
    <span class="pill">IT096IIU · Net-Centric Programming · {TEAM_LABEL}</span>
    <h1>MangaHub</h1>
    <div class="hero-sub">Multi-Protocol Manga Tracker &amp; Live Community Terminal App (Go)</div>
    <div class="accent"></div>
    <div class="gh-box"><span>GitHub:</span>{escape(GITHUB_URL)}</div>
  </div>

  <div class="team-3">
    {"".join(f'''<div class="mcard">
      <div class="mname">{escape(n)}</div>
      <div class="mid">{escape(sid)}</div>
      <div class="mrole">{escape(role)}</div>
    </div>''' for n, sid, role, _ in MEMBERS)}
  </div>

  <div class="hero-foot">
    <span>International University — VNU-HCM · Room LA1.606 · Wednesday 23/12/2026</span>
    <span>10-Min Slot: ~1m Slides · ~6m Live Demo · ~3m Q&amp;A</span>
  </div>
</section>

<!-- ==================== SLIDE 2: ARCHITECTURE (BEFORE DEMO) ==================== -->
<section class="slide">
  <div class="head">
    <div>
      <div class="kicker">Before Demo · System Overview</div>
      <h1 class="title">Architecture: 3 Independent Programs &amp; 5 Protocols</h1>
    </div>
    <span class="phase-badge">Show Before Demo</span>
  </div>
  <div class="body">
    <div class="diag-box">
      <div style="width:97%;">{arch_svg}</div>
    </div>
    <div class="proto-strip">
      <div class="pchip navy"><b>HTTP (:8080)</b><span>Login, search, library saves &amp; admin release</span></div>
      <div class="pchip"><b>TCP (:9090)</b><span>Push progress live to 2nd TUI of same user</span></div>
      <div class="pchip amber"><b>UDP (:9091)</b><span>Broadcast new-chapter alerts to subscribers</span></div>
      <div class="pchip"><b>WebSocket (/ws)</b><span>Isolated room chat + 50-message replay</span></div>
      <div class="pchip amber"><b>gRPC (:9092)</b><span>Backend &harr; Catalog search, bounds &amp; release</span></div>
    </div>
  </div>
  <div class="foot"><span>{TEAM_LABEL} · MangaHub · Next: 6-Minute Live Demo (3 Programs + 2+ TUI Sessions)</span><span>2 / 4</span></div>
</section>

<!-- ==================== SLIDE 3: AI USAGE (START OF Q&A) ==================== -->
<section class="slide">
  <div class="head">
    <div>
      <div class="kicker">Start of Q&amp;A · Transparency Record</div>
      <h1 class="title">AI Usage Summary</h1>
    </div>
    <span class="phase-badge qa">Show at Start of Q&amp;A</span>
  </div>
  <div class="body">
    <table class="aitbl" style="margin-bottom:12px;">
      <thead>
        <tr>
          <th style="width:15%">AI tool</th>
          <th style="width:21%">Part or file</th>
          <th style="width:23%">What the AI did</th>
          <th style="width:26%">What you checked or changed</th>
          <th style="width:15%">Member</th>
        </tr>
      </thead>
      <tbody>
        {ai_rows_html}
      </tbody>
    </table>
    <p style="margin:auto 0 0 0; font-size:10.5pt; color:#475569;">
      <strong>Accountability note:</strong> Same table appears at the start of Section 4.4 in <code>REPORT.pdf</code>. All code was verified with real processes (<code>19/19</code> connected checks, <code>64/64</code> Newman requests, <code>9/9</code> Go packages under <code>-race</code>).
    </p>
  </div>
  <div class="foot"><span>{TEAM_LABEL} · MangaHub · IT096IIU</span><span>3 / 4</span></div>
</section>

<!-- ==================== SLIDE 4: WHAT WE LEARNED (START OF Q&A) ==================== -->
<section class="slide">
  <div class="head">
    <div>
      <div class="kicker">Start of Q&amp;A · Team Reflection</div>
      <h1 class="title">What We Learned &amp; Real Bugs Fixed</h1>
    </div>
    <span class="phase-badge qa">Show at Start of Q&amp;A</span>
  </div>
  <div class="body">
    <div class="learn-stack">
      {learned_html}
    </div>
  </div>
  <div class="foot"><span>{TEAM_LABEL} · MangaHub · Ready for Questions &amp; Small Live Adaptation</span><span>4 / 4</span></div>
</section>

</body>
</html>
"""


# ==================== EDITABLE 4-SLIDE PPTX BUILDER ====================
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


def chrome(slide, kicker: str, title: str, badge: str, num: int, qa: bool = False):
    set_bg(slide, C_WHITE)
    rect(slide, 0, 0, 13.333, 0.09, C_TEAL, rounded=False)
    txt(slide, 0.60, 0.22, 8.8, 0.28, kicker.upper(), size=10, bold=True, color=C_TEAL)
    txt(slide, 0.60, 0.45, 9.6, 0.54, title, size=24.5, bold=True, color=C_NAVY_DARK)
    b = rect(slide, 10.30, 0.46, 2.43, 0.40, C_AMBER_BG if qa else RGBColor(0xE6, 0xF6, 0xF7), border_c=C_AMBER if qa else C_TEAL)
    b.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    bp = b.text_frame.paragraphs[0]
    bp.alignment = PP_ALIGN.CENTER
    br = bp.add_run()
    br.text = badge
    br.font.name = "Consolas"
    br.font.size = Pt(10)
    br.font.bold = True
    br.font.color.rgb = C_AMBER if qa else C_TEAL
    rect(slide, 0.60, 1.04, 12.13, 0.03, C_TEAL, rounded=False)
    rect(slide, 0.60, 7.02, 12.13, 0.012, C_BORDER, rounded=False)
    txt(slide, 0.60, 7.08, 9.5, 0.28, f"{TEAM_LABEL} · MangaHub · IT096IIU", size=10, color=C_MUTED)
    txt(slide, 10.8, 7.08, 1.93, 0.28, f"{num} / 4", size=10, bold=True, color=C_MUTED, align=PP_ALIGN.RIGHT)
    slide.notes_slide.notes_text_frame.text = SLIDE_NOTES[num - 1]


def build_4slides_pptx(out_pptx: Path, arch_png: Path) -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # SLIDE 1: TITLE
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, C_NAVY_DARK)
    rect(s1, 0, 0, 13.333, 0.12, C_MINT, rounded=False)
    pb = rect(s1, 0.78, 0.56, 5.2, 0.44, RGBColor(0x16, 0x3E, 0x52), border_c=C_MINT)
    pb.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    pp = pb.text_frame.paragraphs[0]
    pp.alignment = PP_ALIGN.CENTER
    pr = pp.add_run()
    pr.text = f"IT096IIU · NET-CENTRIC PROGRAMMING · {TEAM_LABEL.upper()}"
    pr.font.name = "Segoe UI"
    pr.font.size = Pt(11)
    pr.font.bold = True
    pr.font.color.rgb = C_MINT

    txt(s1, 0.78, 1.16, 11.7, 0.96, "MangaHub", size=54, bold=True, color=C_WHITE)
    txt(s1, 0.78, 2.16, 11.7, 0.50, "Multi-Protocol Manga Tracker & Live Community Terminal App (Go)", size=20, color=RGBColor(0xCB, 0xD5, 0xE1))
    rect(s1, 0.78, 2.78, 2.0, 0.065, C_MINT, rounded=False)

    gh = rect(s1, 0.78, 3.02, 7.6, 0.56, RGBColor(0x14, 0x32, 0x4B), border_c=C_MINT, bpt=1.3)
    gh.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    gp = gh.text_frame.paragraphs[0]
    gp.alignment = PP_ALIGN.LEFT
    gr1 = gp.add_run()
    gr1.text = "  GitHub:  "
    gr1.font.name = "Consolas"
    gr1.font.size = Pt(13)
    gr1.font.bold = True
    gr1.font.color.rgb = C_MINT
    gr2 = gp.add_run()
    gr2.text = GITHUB_URL
    gr2.font.name = "Consolas"
    gr2.font.size = Pt(13)
    gr2.font.bold = True
    gr2.font.color.rgb = C_WHITE

    for i, (n, sid, role, _) in enumerate(MEMBERS):
        x = 0.78 + i * 3.98
        rect(s1, x, 3.92, 3.76, 2.05, RGBColor(0x14, 0x32, 0x4B), border_c=RGBColor(0x2B, 0x57, 0x73))
        rect(s1, x, 3.92, 3.76, 0.08, C_MINT, rounded=False)
        txt(s1, x + 0.18, 4.16, 3.4, 0.40, n, size=15, bold=True, color=C_WHITE)
        txt(s1, x + 0.18, 4.60, 3.4, 0.35, sid, size=13, bold=True, color=C_MINT, font="Consolas")
        txt(s1, x + 0.18, 5.02, 3.4, 0.78, role, size=11.5, color=RGBColor(0xCB, 0xD5, 0xE1))

    rect(s1, 0.78, 6.48, 11.77, 0.015, RGBColor(0x33, 0x55, 0x70), rounded=False)
    txt(s1, 0.78, 6.62, 7.6, 0.34, "International University — VNU-HCM · Room LA1.606 · Wed 23/12/2026", size=11, color=RGBColor(0x94, 0xA3, 0xB8))
    txt(s1, 8.4, 6.62, 4.15, 0.34, "10-Min Slot: ~1m Slides · ~6m Demo · ~3m Q&A", size=11, color=RGBColor(0x94, 0xA3, 0xB8), align=PP_ALIGN.RIGHT)
    s1.notes_slide.notes_text_frame.text = SLIDE_NOTES[0]

    # SLIDE 2: ARCHITECTURE
    s2 = prs.slides.add_slide(blank)
    chrome(s2, "Before Demo · System Overview", "Architecture: 3 Independent Programs & 5 Protocols", "Show Before Demo", 2, qa=False)
    rect(s2, 0.60, 1.18, 12.13, 4.55, C_WHITE, border_c=C_BORDER)
    s2.shapes.add_picture(str(arch_png), Inches(0.88), Inches(1.26), height=Inches(4.38))

    chips = [
        ("HTTP (:8080)", "Login, search, library saves & admin release", C_NAVY),
        ("TCP (:9090)", "Push progress live to 2nd TUI of same user", C_TEAL),
        ("UDP (:9091)", "Broadcast new-chapter alerts to subscribers", C_AMBER),
        ("WebSocket (/ws)", "Isolated room chat + 50-message replay", C_TEAL),
        ("gRPC (:9092)", "Backend <-> Catalog search, bounds & release", C_AMBER),
    ]
    for i, (h, b, col) in enumerate(chips):
        x = 0.60 + i * 2.46
        rect(s2, x, 5.88, 2.30, 1.00, C_LIGHT, border_c=C_BORDER)
        rect(s2, x, 5.88, 2.30, 0.06, col, rounded=False)
        txt(s2, x + 0.10, 5.98, 2.10, 0.28, h, size=11, bold=True, color=C_NAVY_DARK)
        txt(s2, x + 0.10, 6.26, 2.10, 0.58, b, size=9.5, color=C_SLATE)

    # SLIDE 3: AI USAGE TABLE (5 ROWS MAX)
    s3 = prs.slides.add_slide(blank)
    chrome(s3, "Start of Q&A · Transparency Record", "AI Usage Summary", "Show at Start of Q&A", 3, qa=True)
    headers = ["AI tool", "Part or file", "What the AI did", "What you checked or changed", "Member"]
    widths = [1.80, 2.45, 2.75, 3.25, 1.88]
    tbl_shape = s3.shapes.add_table(len(AI_USAGE_ROWS) + 1, 5, Inches(0.60), Inches(1.22), Inches(12.13), Inches(5.12))
    tbl = tbl_shape.table
    for i, w in enumerate(widths):
        tbl.columns[i].width = Inches(w)
    for ci, h in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.fill.solid()
        cell.fill.fore_color.rgb = C_NAVY
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        r = p.add_run()
        r.text = h
        r.font.name = "Segoe UI"
        r.font.size = Pt(10.5)
        r.font.bold = True
        r.font.color.rgb = C_WHITE
    for ri, row in enumerate(AI_USAGE_ROWS):
        for ci, val in enumerate(row):
            cell = tbl.cell(ri + 1, ci)
            cell.fill.solid()
            cell.fill.fore_color.rgb = C_LIGHT if ri % 2 == 1 else C_WHITE
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            r = p.add_run()
            r.text = val
            r.font.name = "Consolas" if ci == 1 else "Segoe UI"
            r.font.size = Pt(9.4 if ci == 1 else 10.2)
            r.font.bold = (ci in (0, 4))
            r.font.color.rgb = C_SLATE

    txt(
        s3, 0.60, 6.48, 12.13, 0.42,
        "Accountability note: Same table appears at the start of Section 4.4 in REPORT.pdf. Verified via 19/19 connected checks, 64/64 Newman tests, and 9/9 Go -race packages.",
        size=10.5, color=C_MUTED,
    )

    # SLIDE 4: WHAT WE LEARNED
    s4 = prs.slides.add_slide(blank)
    chrome(s4, "Start of Q&A · Team Reflection", "What We Learned & Real Bugs Fixed", "Show at Start of Q&A", 4, qa=True)
    accents = [C_AMBER, C_NAVY, C_TEAL]
    bgs = [C_AMBER_BG, C_LIGHT, C_LIGHT]
    for i, (name, sid, learned, bug) in enumerate(WHAT_WE_LEARNED):
        y = 1.24 + i * 1.90
        rect(s4, 0.60, y, 12.13, 1.72, bgs[i], border_c=C_BORDER)
        rect(s4, 0.60, y, 0.11, 1.72, accents[i], rounded=False)
        txt(s4, 0.88, y + 0.12, 7.5, 0.38, name, size=15.5, bold=True, color=C_NAVY_DARK)
        txt(s4, 9.6, y + 0.14, 2.9, 0.34, sid, size=12, bold=True, color=C_TEAL, align=PP_ALIGN.RIGHT, font="Consolas")
        tb = s4.shapes.add_textbox(Inches(0.88), Inches(y + 0.54), Inches(11.65), Inches(1.08))
        tf = tb.text_frame
        tf.word_wrap = True
        for li, (lbl, body) in enumerate([
            ("One thing learned: ", learned.removeprefix("Learned: ")),
            ("Real bug found & fixed: ", bug.removeprefix("Bug fixed: ")),
        ]):
            p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
            p.space_after = Pt(5)
            p.line_spacing = 1.18
            r1 = p.add_run()
            r1.text = lbl
            r1.font.name = "Segoe UI"
            r1.font.size = Pt(12.2)
            r1.font.bold = True
            r1.font.color.rgb = C_NAVY_DARK
            r2 = p.add_run()
            r2.text = body
            r2.font.name = "Segoe UI"
            r2.font.size = Pt(12.2)
            r2.font.color.rgb = C_SLATE

    prs.save(str(out_pptx))


def build_demo_script_docx(out_docx: Path) -> None:
    """Create a 1-page printable cheat sheet for the 10-minute presentation slot."""
    doc = Document()
    for sec in doc.sections:
        sec.page_width = DocxInches(8.27)
        sec.page_height = DocxInches(11.69)
        sec.top_margin = DocxInches(0.55)
        sec.bottom_margin = DocxInches(0.55)
        sec.left_margin = DocxInches(0.65)
        sec.right_margin = DocxInches(0.65)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = DocxPt(9.8)
    normal.font.color.rgb = DocxRGB(0x00, 0x00, 0x00)

    p = doc.add_paragraph()
    r = p.add_run("TEAM 12 — 10-MINUTE PRESENTATION & LIVE DEMO RUNSHEET (WED 23/12/2026, LA1.606)")
    r.bold = True
    r.font.size = DocxPt(12.5)

    p2 = doc.add_paragraph()
    p2.paragraph_format.space_after = DocxPt(6)
    p2.add_run(f"GitHub: {GITHUB_URL}  |  Slides: T12-slides.pdf (4 slides)  |  Report: REPORT.pdf").font.size = DocxPt(9.2)

    sections = [
        ("BEFORE YOUR TURN (PRE-START EVERYTHING!)", [
            "Open 4 terminals in mangahub-main/MangaHub-main BEFORE walking up: (1) go run ./cmd/catalog, (2) go run ./cmd/backend, (3) TUI A1 + TUI A2 (same user), (4) TUI B with $env:TUI_SESSION_FILE='none' (different user).",
            "Keep T12-slides.pdf open on Slide 1 ready to share.",
        ]),
        ("PART 1 — SLIDES 1 & 2 (~1 MINUTE TOTAL)", [
            "Slide 1 (~15s — Minh): \"Good morning teacher. We are Team 12: Nguyen Minh Quan, Nguyen Quang Minh, and Nguyen Nhut Huy. Our GitHub link is shown here.\"",
            "Slide 2 (~45s — Quan): \"MangaHub runs 3 independent Go programs: Catalog gRPC on :9092 with catalog.db, Backend with mangahub.db, and TUI clients. HTTP (:8080) handles login/search/library/release; TCP (:9090) pushes live progress to your 2nd screen; UDP (:9091) broadcasts chapter alerts; WebSocket (/ws) runs isolated chat rooms; gRPC validates and updates the catalog with 2–3s deadlines. Now let's run the live demo.\"",
        ]),
        ("PART 2 — LIVE DEMO (~6 MINUTES — 7 MANDATORY CHECKS)", [
            "1. HTTP + gRPC (~1m): In TUI A1, log in (F10), search a manga (F1), open details, add to library, update chapter.",
            "2. TCP (~1m): Change chapter in TUI A1 -> show TUI A2 updating automatically without refresh. Show TUI B (different account) receives nothing.",
            "3. Wrong input (~30s): Enter a chapter above total_chapters -> show HTTP 400 error & unchanged DB state.",
            "4. UDP (~1m): Subscribe TUI A1 & A2 (F4, press s), leave B unsubscribed -> press t (admin release) -> show popup alert arriving in A1/A2 only.",
            "5. WebSocket (~1m): Join 'general' in A1/A2 and 'spoilers' in B (F3) -> send message between A1 & A2; show B does not see it.",
            "6. gRPC Failure (~45s): Press Ctrl+C on cmd/catalog -> search/update in TUI -> show bounded HTTP 503 error -> restart cmd/catalog -> works again.",
            "7. Backend Restart (~45s): Press Ctrl+C on cmd/backend -> restart with same JWT_SECRET -> refresh TUI -> library progress and chat history are still there.",
        ]),
        ("PART 3 — SLIDES 3 & 4 + Q&A / SMALL ADAPTATION (~3 MINUTES)", [
            "Immediately switch back to T12-slides.pdf Slide 3 (AI Usage table) and Slide 4 (What We Learned).",
            "Each member is ready to explain their AI table row, their real bug fixed, and do a 2-minute live code edit if asked.",
        ]),
    ]
    for title, items in sections:
        h = doc.add_paragraph()
        h.paragraph_format.space_before = DocxPt(6)
        h.paragraph_format.space_after = DocxPt(2)
        rh = h.add_run(title)
        rh.bold = True
        rh.font.size = DocxPt(10.5)
        for it in items:
            pi = doc.add_paragraph()
            pi.paragraph_format.left_indent = DocxInches(0.18)
            pi.paragraph_format.space_after = DocxPt(2.5)
            pi.paragraph_format.line_spacing = 1.12
            pi.add_run("• " + it)

    doc.save(str(out_docx))


def generate_t12_slides() -> None:
    browser = find_browser()
    arch_svg = svg_3prog_arch()

    out_pdf = ROOT / "T12-slides.pdf"
    out_pptx = ROOT / "T12-slides.pptx"
    out_script = ROOT / "T12-demo-and-script.docx"

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        hp = tmp / "t12_slides.html"
        hp.write_text(build_4slides_html(arch_svg), encoding="utf-8")
        res = subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer", f"--print-to-pdf={out_pdf}", hp.as_uri()],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0 or not out_pdf.exists():
            raise RuntimeError(f"T12-slides PDF export failed: {res.stderr}")

        arch_png = tmp / "arch_3prog.png"
        render_svg_to_png(arch_svg, arch_png, 940, 365, browser)
        build_4slides_pptx(out_pptx, arch_png)

    build_demo_script_docx(out_script)

    for src, dst in [
        (out_pdf, DOCS / "T12-slides.pdf"),
        (out_pptx, DOCS / "T12-slides.pptx"),
        (out_script, DOCS / "T12-demo-and-script.docx"),
    ]:
        shutil.copyfile(src, dst)

    print(
        f"Generated T12-slides.pdf ({out_pdf.stat().st_size:,} B), "
        f"T12-slides.pptx ({out_pptx.stat().st_size:,} B), "
        f"and T12-demo-and-script.docx ({out_script.stat().st_size:,} B)."
    )


if __name__ == "__main__":
    generate_t12_slides()
