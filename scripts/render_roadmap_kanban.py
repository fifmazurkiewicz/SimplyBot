"""Render docs/roadmap-kanban.html from docs/roadmap.md (the canonical source).

Usage: python scripts/render_roadmap_kanban.py
"""

from __future__ import annotations

import datetime as dt
import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from docs_home_link import inject as inject_docs_home  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "roadmap.md"
VISION = ROOT / "docs" / "vision.md"
QUESTIONS = ROOT / "docs" / "open-questions.md"
OUT = ROOT / "docs" / "roadmap-kanban.html"

STATUSES = ["Planned", "Ready", "In progress", "Blocked", "Done"]
TRACKS = {
    "SH": "Fundament",
    "MIG": "Przebudowa",
    "CORE": "Bot core",
    "RAG": "Ragger",
    "VA": "Głos",
    "MB": "Mock-bank",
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


def parse_decisions(md: str) -> list[dict]:
    out: list[dict] = []
    in_section = False
    for line in md.splitlines():
        if line.startswith("## "):
            in_section = line[3:].strip().lower().startswith("kluczowe decyzje")
        elif in_section and line.startswith("|") and not re.match(r"^\|\s*(ID|-+)\s*\|", line):
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            if len(c) >= 6:
                out.append(dict(id=c[0], area=c[1], text=c[2], status=c[3], date=c[4], why=c[5]))
    return out


def _fold_slug(label: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", label.casefold()).strip("-")
    return slug or "inne"


def _decision_item(d: dict) -> str:
    return (
        f'<li class="dec d-{d["status"].split()[0].lower()}"><span class="did">{d["id"]} · {html.escape(d["area"])}</span>'
        f'<b>{inline(d["text"])}</b><span class="dst">{html.escape(d["status"])} · {d["date"]}</span>'
        f'<span class="dwhy">{inline(d["why"])}</span></li>'
    )


def decisions_html(decisions: list[dict]) -> str:
    if not decisions:
        return ""
    groups: dict[str, list[dict]] = {}
    for d in decisions:
        groups.setdefault(d["area"], []).append(d)
    body = ""
    for area, items in groups.items():
        rows = "".join(_decision_item(d) for d in items)
        fold_id = f"dec-area-{_fold_slug(area)}"
        body += (
            f'<details class="fold fold-sub" data-fold="{fold_id}">'
            f'<summary class="sect">{html.escape(area)} <span class="chip">{len(items)}</span></summary>'
            f'<ul class="dec-list">{rows}</ul></details>'
        )
    return (
        f'<details class="fold" data-fold="decisions">'
        f'<summary class="sect">Kluczowe decyzje <span class="chip">{len(decisions)}</span></summary>'
        f"{body}</details>"
    )


OPTION_RE = re.compile(r"^(\d+)\.\s+\*\*(.+?)\*\*\s+—\s+(.+)$")


def parse_questions(md: str) -> list[dict]:
    out: list[dict] = []
    q: dict | None = None
    for line in md.splitlines():
        if m := re.match(r"^## (Q-\d+)\s+·\s+(.+)$", line):
            q = dict(
                id=m.group(1),
                title=m.group(2).strip(),
                scope="",
                area="",
                status="",
                business="",
                tech="",
                options=[],
                answer="",
            )
            out.append(q)
        elif q is None:
            continue
        elif m := re.match(r"^- (Zakres|Obszar|Status):\s*(.+)$", line):
            q[{"Zakres": "scope", "Obszar": "area", "Status": "status"}[m.group(1)]] = m.group(
                2
            ).strip()
        elif line.startswith("**Biznes:**"):
            q["business"] = line.removeprefix("**Biznes:**").strip()
        elif line.startswith("**Technika:**"):
            q["tech"] = line.removeprefix("**Technika:**").strip()
        elif line.startswith("**Odpowiedź:**"):
            q["answer"] = line.removeprefix("**Odpowiedź:**").strip()
        elif m := OPTION_RE.match(line):
            label = m.group(2)
            rec = "(rekomendowane)" in label
            q["options"].append(
                dict(
                    n=int(m.group(1)),
                    label=label.replace("(rekomendowane)", "").strip(),
                    desc=m.group(3).strip(),
                    rec=rec,
                )
            )
    return out


def question_card(q: dict) -> str:
    opts = "".join(
        f'<label class="opt{" rec" if o["rec"] else ""}"><input type="radio" name="{q["id"]}" value="{o["n"]}"'
        f"{' checked' if o['rec'] else ''}><span><b>{inline(o['label'])}</b>"
        f"{' <em>rekomendowane</em>' if o['rec'] else ''}<br>{inline(o['desc'])}</span></label>"
        for o in q["options"]
    ) + (
        f'<label class="opt"><input type="radio" name="{q["id"]}" value="0"><span><b>Inna odpowiedź</b>'
        f"<br>Wpisz ją w polu poniżej.</span></label>"
    )
    return (
        f'<article class="qcard" data-qid="{q["id"]}"><header><span class="id">{q["id"]}</span>'
        f'<span class="tag scope-{q["scope"].lower()}">{html.escape(q["scope"])} · {html.escape(q["area"])}</span></header>'
        f"<h3>{inline(q['title'])}</h3>"
        f'<details class="analysis"><summary>Analiza biznesowo-techniczna</summary>'
        f"<p><b>Biznes:</b> {inline(q['business'])}</p><p><b>Technika:</b> {inline(q['tech'])}</p></details>"
        f"<fieldset><legend>Opcje odpowiedzi</legend>{opts}</fieldset>"
        f'<textarea rows="3" maxlength="3000" aria-label="Uwagi do {q["id"]}" placeholder="Uwagi albo własna odpowiedź"></textarea>'
        f'<button type="button" class="decide">Zatwierdź decyzję</button><p class="cmsg" role="status"></p></article>'
    )


def build() -> str:
    md = SRC.read_text(encoding="utf-8")
    decisions = parse_decisions(VISION.read_text(encoding="utf-8")) if VISION.exists() else []
    questions = parse_questions(QUESTIONS.read_text(encoding="utf-8")) if QUESTIONS.exists() else []
    return render(*parse(md), parse_comments(md), decisions, questions)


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
            m = re.search(r"/\s*([MS]\d+)", head)
            milestone = m.group(1) if m else ""
        elif line.startswith("|") and not re.match(r"^\|\s*(ID|-+)\s*\|", line):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if section.startswith("Kamienie") and len(cells) >= 4:
                milestones.append(dict(id=cells[0], title=cells[1], status=cells[2], deps=cells[3]))
            elif track and len(cells) >= 4:
                tasks.append(
                    dict(
                        id=cells[0],
                        title=cells[1],
                        status=cells[2],
                        deps=cells[3],
                        track=cells[0].split("-")[0] if cells[0].split("-")[0] in TRACKS else track,
                        milestone=milestone,
                    )
                )
    return milestones, tasks


def inline(text: str) -> str:
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(text))


def card(t: dict, comments: list[tuple[str, str]]) -> str:
    notes = ""
    if comments:
        items = "".join(
            f'<li><span class="cmeta">{html.escape(meta)}</span> {inline(text)}</li>'
            for meta, text in comments
        )
        notes = f'<details class="comments"><summary>Komentarze ({len(comments)})</summary><ul>{items}</ul></details>'
    state = {"Blocked": "blocked", "Done": "done"}.get(t["status"], "")
    deps = "" if t["deps"] in ("—", "") else f'<p class="deps">{inline(t["deps"])}</p>'
    return (
        f'<article class="card {state}" data-track="{t["track"]}" data-id="{t["id"]}">'
        f'<header><span class="id">{t["id"]}</span>'
        f'<span class="tag t-{t["track"]}">{TRACKS.get(t["track"], t["track"])} · {t["milestone"]}</span></header>'
        f"<h3>{inline(t['title'])}</h3>{deps}{notes}"
        f'<button type="button" class="add" aria-label="Dodaj komentarz do {t["id"]}">+ komentarz</button></article>'
    )


def render(
    milestones: list[dict],
    tasks: list[dict],
    comments: dict[str, list[tuple[str, str]]],
    decisions: list[dict],
    questions: list[dict],
) -> str:
    today = dt.date.today().isoformat()
    ms_items = "".join(
        f'<li class="ms s-{m["status"].replace(" ", "-").lower()}"><b>{m["id"]}</b> {inline(m["title"])}'
        f"<span>{m['status']}</span></li>"
        for m in milestones
    )
    ms = (
        f'<details class="fold" data-fold="milestones" open>'
        f'<summary class="sect">Kamienie milowe <span class="chip">{len(milestones)}</span></summary>'
        f'<ul class="ms-list" aria-label="Kamienie milowe">{ms_items}</ul></details>'
    )
    filters = '<button type="button" aria-pressed="true" data-f="all">Wszystkie</button>' + "".join(
        f'<button type="button" aria-pressed="false" data-f="{k}">{v}</button>'
        for k, v in TRACKS.items()
    )
    open_q = [q for q in questions if q["status"].lower().startswith("otwarte")]
    open_q.sort(key=lambda q: (q["scope"] != "MVP", q["id"]))
    cols = (
        f'<section class="col qcol" data-kind="dec" aria-label="Decisions"><h2>Decisions <span class="chip">{len(open_q)}</span></h2>'
        + ("".join(question_card(q) for q in open_q) or '<p class="cmsg">Brak otwartych pytań.</p>')
        + "</section>"
    )
    for s in STATUSES:
        items = [t for t in tasks if t["status"] == s]
        cols += (
            f'<section class="col" aria-label="{s}"><h2>{s} <span class="chip">{len(items)}</span></h2>'
            + "".join(card(t, comments.get(t["id"], [])) for t in items)
            + "</section>"
        )
    page = TEMPLATE.format(
        today=today, ms=ms, dec=decisions_html(decisions), filters=filters, cols=cols, n=len(tasks)
    )
    return inject_docs_home(page, "index.html")


TEMPLATE = r"""<!doctype html>
<html lang="pl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SimplyBot Roadmap</title>
<style>
:root{{--paper:#f5f5f5;--card:#fff;--ink:#2d3142;--muted:#4f5d75;--rule:rgba(45,49,66,.14);--accent:#eb6c36;--soft:rgba(45,49,66,.04);
--t-SH:#4f5d75;--t-MIG:#6a5acd;--t-CORE:#2d3142;--t-RAG:#2f7d6d;--t-VA:#2a6fb0;--t-EB:#b5493b;--t-EVAL:#8a6d1f;--t-OPS:#666}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--paper:#1f2230;--card:#2d3142;--ink:#f5f5f5;--muted:#bfc0c0;--rule:rgba(245,245,245,.14);--accent:#f08a59;--soft:rgba(245,245,245,.04);
--t-SH:#9aa6c2;--t-MIG:#a99cf0;--t-CORE:#e0e0e0;--t-RAG:#6cc3b0;--t-VA:#79b4ef;--t-EB:#f0907f;--t-EVAL:#d8b75e;--t-OPS:#aaa}}}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:14px/1.45 Geist,ui-sans-serif,system-ui,-apple-system,sans-serif}}
main{{max-width:1500px;margin:0 auto;padding:24px 16px 48px}}
h1{{font-size:22px;margin:0 0 4px}}.meta{{color:var(--muted);font:12px ui-monospace,Menlo,monospace;margin:0 0 20px}}
code{{font:12px ui-monospace,Menlo,monospace}}
.ms-list{{list-style:none;padding:0;margin:0 0 20px;display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:8px}}
.ms{{background:var(--card);border:1px solid var(--rule);border-radius:6px;padding:8px 10px;font-size:13px}}
.ms span{{display:block;color:var(--muted);font:11px ui-monospace,Menlo,monospace;margin-top:2px}}
.ms.s-in-progress{{border-left:4px solid var(--accent)}}
.sect{{font-size:13px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;margin:20px 0 8px;display:flex;gap:8px;align-items:center}}
.fold-bar{{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px}}
.fold-bar button{{min-height:44px;padding:0 14px;border:1px solid var(--rule);border-radius:2px;background:var(--card);color:var(--ink);font:inherit;cursor:pointer}}
.fold-bar button:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
details.fold{{margin:0 0 12px}}
details.fold>summary.sect{{list-style:none;cursor:pointer;-webkit-user-select:none;user-select:none}}
details.fold>summary.sect::-webkit-details-marker{{display:none}}
details.fold>summary.sect::before{{content:"▸ ";font-size:11px;color:var(--muted)}}
details.fold[open]>summary.sect::before{{content:"▾ "}}
details.fold>summary.sect:focus-visible{{outline:2px solid var(--accent);outline-offset:2px;border-radius:2px}}
details.fold-sub{{margin:0 0 8px}}
details.fold-sub>summary.sect{{margin:8px 0 6px;font-size:12px}}
.dec-list{{list-style:none;padding:0;margin:0 0 8px;display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:8px}}
.dec{{background:var(--card);border:1px solid var(--rule);border-radius:6px;padding:8px 10px;display:flex;flex-direction:column;gap:3px;font-size:13px}}
.dec .did,.dec .dst{{color:var(--muted);font:11px ui-monospace,Menlo,monospace}}.dec .dwhy{{color:var(--muted);font-size:12px}}
.d-przyjęta{{border-left:4px solid var(--t-RAG)}}.d-do{{border-left:4px dashed var(--muted)}}
.filters{{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 16px}}
.filters button{{min-height:44px;padding:0 14px;border:1px solid var(--rule);border-radius:2px;background:var(--card);color:var(--ink);font:inherit;cursor:pointer}}
.filters button[aria-pressed="true"]{{background:var(--ink);color:var(--paper)}}
.filters button:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
.board{{display:grid;grid-template-columns:1.5fr repeat(5,minmax(0,1fr));gap:16px;align-items:start}}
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
.add{{margin-top:6px;min-height:32px;padding:0 8px;border:1px dashed var(--rule);border-radius:2px;background:transparent;color:var(--muted);font:12px inherit;cursor:pointer}}
.add:hover,.add:focus-visible{{color:var(--ink);border-color:var(--ink);outline:none}}
.cform{{margin-top:6px;display:flex;flex-direction:column;gap:6px}}.cform textarea,.cform input{{font:13px inherit;padding:6px;border:1px solid var(--rule);border-radius:4px;background:var(--paper);color:var(--ink)}}
.cform .row{{display:flex;gap:6px}}.cform button{{min-height:36px;padding:0 12px;border:1px solid var(--rule);border-radius:2px;background:var(--ink);color:var(--paper);cursor:pointer}}.cform button.cancel{{background:transparent;color:var(--ink)}}
.cmsg{{font-size:12px;color:var(--muted)}}
#mode{{font:12px ui-monospace,Menlo,monospace;color:var(--muted);margin:0 0 12px}}
.qcol{{background:transparent;border:1px solid var(--rule)}}
.qcard{{background:var(--card);border:1px solid var(--rule);border-left:4px solid var(--accent);border-radius:6px;padding:8px 10px;margin:0 0 10px}}
.qcard header{{display:flex;justify-content:space-between;gap:6px;font:11px ui-monospace,Menlo,monospace}}.qcard .id{{color:var(--muted)}}
.qcard h3{{font-size:13px;font-weight:600;margin:4px 0}}.scope-mvp{{color:var(--accent)}}.scope-p1{{color:var(--muted)}}
.analysis{{font-size:12px;margin:4px 0}}.analysis summary{{cursor:pointer;color:var(--muted);min-height:24px}}.analysis p{{margin:4px 0}}
.qcard fieldset{{border:0;padding:0;margin:6px 0;display:flex;flex-direction:column;gap:4px}}.qcard legend{{font-size:11px;color:var(--muted);margin-bottom:2px}}
.opt{{display:flex;gap:6px;align-items:flex-start;font-size:12px;padding:6px;border:1px solid var(--rule);border-radius:4px;cursor:pointer}}
.opt:has(input:checked){{border-color:var(--ink);background:var(--soft)}}.opt input{{margin-top:2px}}.opt em{{font-style:normal;font-size:10px;color:var(--accent);margin-left:4px}}
.qcard textarea{{width:100%;font:12px inherit;padding:6px;border:1px solid var(--rule);border-radius:4px;background:var(--paper);color:var(--ink)}}
.decide{{margin-top:6px;min-height:36px;width:100%;border:1px solid var(--ink);border-radius:2px;background:var(--ink);color:var(--paper);cursor:pointer;font:12px inherit}}
.decide:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
.card.done{{opacity:.7}}.card[hidden]{{display:none}}
footer{{margin-top:24px;color:var(--muted);font-size:12px}}
</style></head><body><main>
<h1>SimplyBot — roadmap</h1>
<p class="meta">Widok pochodny · źródła: docs/roadmap.md, docs/vision.md, docs/open-questions.md · wygenerowano {today} · {n} zadań · regeneracja: python scripts/render_roadmap_kanban.py · <a href="roadmap-phases.html">Stan i fazy</a></p>
<p class="fold-bar"><button type="button" id="fold-toggle">Rozwiń wszystko</button></p>
{dec}
{ms}
<p id="mode"></p>
<div class="filters" role="group" aria-label="Filtr ścieżki">{filters}</div>
<div class="board">{cols}</div>
<footer>Zmiany statusu wprowadzaj w docs/roadmap.md, potem regeneruj tablicę.</footer>
</main>
<script>
(function(){{
  const KEY='roadmap-fold';
  const folds=[...document.querySelectorAll('details.fold[data-fold]')];
  const btn=document.getElementById('fold-toggle');
  const load=()=>{{try{{return JSON.parse(localStorage.getItem(KEY)||'{{}}');}}catch(e){{return {{}};}}}};
  const save=s=>{{try{{localStorage.setItem(KEY,JSON.stringify(s));}}catch(e){{}}}};
  const syncLabel=()=>{{
    if(!btn) return;
    btn.textContent=folds.every(d=>d.open)?'Zwiń wszystko':'Rozwiń wszystko';
  }};
  const state=load();
  folds.forEach(d=>{{
    if(Object.prototype.hasOwnProperty.call(state,d.dataset.fold)) d.open=!!state[d.dataset.fold];
    d.addEventListener('toggle',()=>{{
      const s=load(); s[d.dataset.fold]=d.open; save(s); syncLabel();
    }});
  }});
  if(btn) btn.addEventListener('click',()=>{{
    const open=!folds.every(d=>d.open);
    const s=load();
    folds.forEach(d=>{{d.open=open; s[d.dataset.fold]=open;}});
    save(s); syncLabel();
  }});
  syncLabel();
}})();
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{{
  const f=b.dataset.f;
  document.querySelectorAll('.filters button').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));
  document.querySelectorAll('.card').forEach(c=>c.hidden=!(f==='all'||c.dataset.track===f));
  document.querySelectorAll('.col:not(.qcol)').forEach(col=>col.querySelector('.chip').textContent=col.querySelectorAll('.card:not([hidden])').length);
}}));
const live=location.protocol.startsWith('http');
document.getElementById('mode').textContent=live
  ? 'Komentarze: zapis bezpośrednio do docs/roadmap.md (serwer lokalny).'
  : 'Komentarze: widok z pliku. Przycisk skopiuje linię do schowka; aby zapisywać od razu, uruchom: python scripts/roadmap_server.py';
document.querySelectorAll('.qcard .decide').forEach(btn=>btn.addEventListener('click',async()=>{{
  const q=btn.closest('.qcard'), qid=q.dataset.qid, msg=q.querySelector('[role=status]');
  const sel=q.querySelector('input[type=radio]:checked'); if(!sel){{msg.textContent='Wybierz opcję.';return;}}
  const note=q.querySelector('textarea').value.trim().replace(/\s+/g,' ');
  const label=sel.closest('label').querySelector('b').textContent;
  if(live){{
    btn.disabled=true; msg.textContent='Zapisuję…';
    const r=await fetch('/decide',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{qid,option:Number(sel.value),note}})}});
    if(r.ok){{location.reload();}} else {{btn.disabled=false;const e=await r.json().catch(()=>({{}}));msg.textContent='Błąd: '+(e.error||r.status);}}
  }} else {{
    const line=qid+': opcja '+sel.value+' — '+label+(note?' ('+note+')':'');
    try{{await navigator.clipboard.writeText(line);msg.textContent='Skopiowano: '+line;}}catch(e){{msg.textContent=line;}}
  }}
}}));
document.querySelectorAll('.card .add').forEach(btn=>btn.addEventListener('click',()=>{{
  const card=btn.closest('.card'); if(card.querySelector('.cform')) return;
  const id=card.dataset.id;
  const f=document.createElement('form'); f.className='cform';
  f.innerHTML='<label class="cmsg" for="c-'+id+'">Komentarz do '+id+'</label><textarea id="c-'+id+'" rows="3" maxlength="1000" required></textarea>'+
    '<input aria-label="Autor" maxlength="40" placeholder="autor">'+
    '<div class="row"><button type="submit">Zapisz</button><button type="button" class="cancel">Anuluj</button></div><p class="cmsg" role="status"></p>';
  const ta=f.querySelector('textarea'), au=f.querySelector('input'), msg=f.querySelector('[role=status]');
  try{{au.value=localStorage.getItem('roadmap-author')||'';}}catch(e){{}}
  f.querySelector('.cancel').onclick=()=>{{f.remove();btn.hidden=false;btn.focus();}};
  f.onsubmit=async ev=>{{
    ev.preventDefault();
    const text=ta.value.trim().replace(/\s+/g,' '), author=au.value.trim()||'Filip';
    try{{localStorage.setItem('roadmap-author',author);}}catch(e){{}}
    if(!text) return;
    if(live){{
      msg.textContent='Zapisuję…';
      const r=await fetch('/comment',{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{id,text,author}})}});
      if(r.ok){{location.reload();}} else {{const e=await r.json().catch(()=>({{}}));msg.textContent='Błąd: '+(e.error||r.status);}}
    }} else {{
      const line='- **'+id+'** ('+new Date().toISOString().slice(0,10)+', '+author+'): '+text;
      try{{await navigator.clipboard.writeText(line);msg.textContent='Skopiowano. Wklej na koniec docs/roadmap.md (sekcja Komentarze).';}}
      catch(e){{msg.textContent=line;}}
    }}
  }};
  btn.hidden=true; btn.after(f); ta.focus();
}}));
</script></body></html>
"""
TEMPLATE = TEMPLATE.replace(
    "{tagcss}", "".join(f".t-{k}{{{{color:var(--t-{k})}}}}" for k in TRACKS)
)

if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
