"""Render docs/roadmap-kanban.html from docs/roadmap.md (the canonical source).

Usage: python scripts/render_roadmap_kanban.py
"""

from __future__ import annotations

import datetime as dt
import html
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "roadmap.md"
OUT = ROOT / "docs" / "roadmap-kanban.html"

STATUSES = ["Planned", "Ready", "In progress", "Blocked", "Done"]
TRACKS = {
    "SH": "Wspólne",
    "MIG": "Przebudowa",
    "CORE": "Bot core",
    "RAG": "Ragger",
    "EL": "ElevenLabs",
    "NAT": "Native",
    "EVAL": "Ewaluacja",
    "OPS": "Utrzymanie",
}


COMMENT_RE = re.compile(r"^-\s+\*\*([A-Z]+-[A-Z0-9-]+)\*\*\s*(?:\(([^)]*)\))?\s*:?\s*(.+)$")


def parse_comments(md: str) -> dict[str, list[tuple[str, str]]]:
    comments: dict[str, list[tuple[str, str]]] = {}
    in_section = False
    for line in md.splitlines():
        if line.startswith("## "):
            in_section = line[3:].strip().lower().startswith("komentarze")
        elif in_section and (m := COMMENT_RE.match(line.strip())):
            comments.setdefault(m.group(1), []).append((m.group(2) or "", m.group(3)))
    return comments


def parse(md: str) -> tuple[list[dict], list[dict]]:
    milestones: list[dict] = []
    tasks: list[dict] = []
    section, track, milestone = "", "", ""
    for line in md.splitlines():
        if line.startswith("## "):
            section, track = line[3:].strip(), ""
        elif line.startswith("### "):
            head = line[4:].strip()
            track = head.split()[0]
            m = re.search(r"/\s*(M\d+)", head)
            milestone = m.group(1) if m else ""
        elif line.startswith("|") and not re.match(r"^\|\s*(ID|-+)\s*\|", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if section.startswith("Kamienie") and len(cells) >= 4:
                milestones.append(dict(id=cells[0], title=cells[1], status=cells[2], deps=cells[3]))
            elif track and len(cells) >= 4:
                tasks.append(
                    dict(id=cells[0], title=cells[1], status=cells[2], deps=cells[3],
                         track=cells[0].split("-")[0] if cells[0].split("-")[0] in TRACKS else track,
                         milestone=milestone)
                )
    return milestones, tasks


def inline(text: str) -> str:
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(text))


def card(t: dict, comments: list[tuple[str, str]]) -> str:
    notes = ""
    if comments:
        items = "".join(
            f'<li><span class="cmeta">{html.escape(meta)}</span> {inline(text)}</li>' for meta, text in comments
        )
        notes = f'<details class="comments"><summary>Komentarze ({len(comments)})</summary><ul>{items}</ul></details>'
    state = {"Blocked": "blocked", "Done": "done"}.get(t["status"], "")
    deps = "" if t["deps"] in ("—", "") else f'<p class="deps">{inline(t["deps"])}</p>'
    return (
        f'<article class="card {state}" data-track="{t["track"]}">'
        f'<header><span class="id">{t["id"]}</span>'
        f'<span class="tag t-{t["track"]}">{TRACKS.get(t["track"], t["track"])} · {t["milestone"]}</span></header>'
        f'<h3>{inline(t["title"])}</h3>{deps}{notes}</article>'
    )


def render(milestones: list[dict], tasks: list[dict], comments: dict[str, list[tuple[str, str]]]) -> str:
    today = dt.date.today().isoformat()
    ms = "".join(
        f'<li class="ms s-{m["status"].replace(" ", "-").lower()}"><b>{m["id"]}</b> {inline(m["title"])}'
        f'<span>{m["status"]}</span></li>'
        for m in milestones
    )
    filters = '<button type="button" aria-pressed="true" data-f="all">Wszystkie</button>' + "".join(
        f'<button type="button" aria-pressed="false" data-f="{k}">{v}</button>' for k, v in TRACKS.items()
    )
    cols = ""
    for s in STATUSES:
        items = [t for t in tasks if t["status"] == s]
        cols += (
            f'<section class="col" aria-label="{s}"><h2>{s} <span class="chip">{len(items)}</span></h2>'
            + "".join(card(t, comments.get(t["id"], [])) for t in items)
            + "</section>"
        )
    return TEMPLATE.format(today=today, ms=ms, filters=filters, cols=cols, n=len(tasks))


TEMPLATE = """<!doctype html>
<html lang="pl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SimplyBot Roadmap</title>
<style>
:root{{--paper:#f5f5f5;--card:#fff;--ink:#2d3142;--muted:#4f5d75;--rule:rgba(45,49,66,.14);--accent:#eb6c36;--soft:rgba(45,49,66,.04);
--t-SH:#4f5d75;--t-RAG:#2f7d6d;--t-MIG:#6a5acd;--t-CORE:#2d3142;--t-EL:#b5493b;--t-NAT:#2a6fb0;--t-EVAL:#8a6d1f;--t-OPS:#666}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--paper:#1f2230;--card:#2d3142;--ink:#f5f5f5;--muted:#bfc0c0;--rule:rgba(245,245,245,.14);--accent:#f08a59;--soft:rgba(245,245,245,.04);
--t-SH:#9aa6c2;--t-RAG:#6cc3b0;--t-MIG:#a99cf0;--t-CORE:#e0e0e0;--t-EL:#f0907f;--t-NAT:#79b4ef;--t-EVAL:#d8b75e;--t-OPS:#aaa}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:14px/1.45 Geist,ui-sans-serif,system-ui,-apple-system,sans-serif}}
main{{max-width:1500px;margin:0 auto;padding:24px 16px 48px}}
h1{{font-size:22px;margin:0 0 4px}}.meta{{color:var(--muted);font:12px ui-monospace,Menlo,monospace;margin:0 0 20px}}
code{{font:12px ui-monospace,Menlo,monospace}}
.ms-list{{list-style:none;padding:0;margin:0 0 20px;display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:8px}}
.ms{{background:var(--card);border:1px solid var(--rule);border-radius:6px;padding:8px 10px;font-size:13px}}
.ms span{{display:block;color:var(--muted);font:11px ui-monospace,Menlo,monospace;margin-top:2px}}
.ms.s-in-progress{{border-left:4px solid var(--accent)}}
.filters{{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 16px}}
.filters button{{min-height:44px;padding:0 14px;border:1px solid var(--rule);border-radius:2px;background:var(--card);color:var(--ink);font:inherit;cursor:pointer}}
.filters button[aria-pressed="true"]{{background:var(--ink);color:var(--paper)}}
.filters button:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
.board{{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:16px;align-items:start}}
@media (max-width:1000px){{.board{{grid-template-columns:1fr}}}}
.col{{background:var(--soft);border-radius:6px;padding:8px}}
.col h2{{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;margin:4px 4px 10px;padding-bottom:8px;border-bottom:1px solid var(--rule);display:flex;justify-content:space-between}}
.chip{{font:11px ui-monospace,Menlo,monospace;border:1px solid var(--rule);border-radius:2px;padding:0 5px}}
.card{{background:var(--card);border:1px solid var(--rule);border-radius:6px;padding:8px 10px;margin:0 0 8px}}
.card header{{display:flex;justify-content:space-between;gap:6px;font:11px ui-monospace,Menlo,monospace}}
.card .id{{color:var(--muted)}}.card h3{{font-size:13px;font-weight:600;margin:4px 0 0}}
.card .deps{{color:var(--muted);font-size:12px;margin:4px 0 0}}
.tag{{white-space:nowrap}}{tagcss}
.card.blocked{{border:1px dashed var(--accent);box-shadow:inset 4px 0 0 var(--accent)}}
.comments{{margin-top:6px;font-size:12px}}.comments summary{{cursor:pointer;color:var(--muted);min-height:24px}}.comments ul{{margin:4px 0 0;padding-left:16px}}.cmeta{{color:var(--muted);font:11px ui-monospace,Menlo,monospace}}
.card.done{{opacity:.7}}.card[hidden]{{display:none}}
footer{{margin-top:24px;color:var(--muted);font-size:12px}}
</style></head><body><main>
<h1>SimplyBot — roadmap</h1>
<p class="meta">Widok pochodny · źródło: docs/roadmap.md · wygenerowano {today} · {n} zadań · regeneracja: python scripts/render_roadmap_kanban.py</p>
<ul class="ms-list" aria-label="Kamienie milowe">{ms}</ul>
<div class="filters" role="group" aria-label="Filtr ścieżki">{filters}</div>
<div class="board">{cols}</div>
<footer>Track A = ElevenLabs Agents, Track B = Native. Zmiany statusu wprowadzaj w docs/roadmap.md, potem regeneruj tablicę.</footer>
</main>
<script>
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{{
  const f=b.dataset.f;
  document.querySelectorAll('.filters button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
  document.querySelectorAll('.card').forEach(c=>c.hidden=!(f==='all'||c.dataset.track===f));
  document.querySelectorAll('.col').forEach(col=>col.querySelector('.chip').textContent=col.querySelectorAll('.card:not([hidden])').length);
}}));
</script></body></html>
"""
TEMPLATE = TEMPLATE.replace(
    "{tagcss}", "".join(f".t-{k}{{{{color:var(--t-{k})}}}}" for k in TRACKS)
)

if __name__ == "__main__":
    md = SRC.read_text(encoding="utf-8")
    OUT.write_text(render(*parse(md), parse_comments(md)), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
