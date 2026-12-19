"""Local roadmap board with task comments.

Usage: python scripts/roadmap_server.py   ->  http://127.0.0.1:8766

Serves docs/roadmap-kanban.html and docs/roadmap-phases.html.
Accepts POST /comment, POST /decide and POST /phases. Comments are
appended to the `## Komentarze` section of docs/roadmap.md (the canonical
source), then the board is re-rendered. Binds to localhost only.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import re
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_roadmap_kanban as board  # noqa: E402

HOST, PORT = "127.0.0.1", 8766
MAX_LEN = 1000
MAX_PHASES_BYTES = 512_000
SECTION = "## Komentarze"
PHASES_JSON = board.ROOT / "docs" / "roadmap-phases.json"
PHASES_HTML = board.ROOT / "docs" / "roadmap-phases.html"
PHASE_IDS = {"F1", "F2", "F3", "backlog", "accepted", "wontdo"}
FROM_PHASE_IDS = {"F1", "F2", "F3", "backlog"}
AGENTS = {"claude", "codex", "cursor"}
PRIORITIES = {"P0", "P1", "P2"}
SIZES = {"S", "M", "L"}
DECISIONS = {"accepted", "rejected"}
SAVE_LOCK = threading.Lock()


def rerender() -> None:
    board.OUT.write_text(board.build(), encoding="utf-8")


def decide(qid: str, option: int, note: str) -> None:
    md = board.QUESTIONS.read_text(encoding="utf-8")
    q = next((x for x in board.parse_questions(md) if x["id"] == qid), None)
    if q is None:
        raise ValueError(f"nieznane pytanie: {qid}")
    if not q["status"].lower().startswith("otwarte"):
        raise ValueError(f"{qid} jest już rozstrzygnięte")
    note = " ".join(note.split())[:3000].replace("|", "/")
    if option == 0:
        if not note:
            raise ValueError("własna odpowiedź wymaga treści")
        opt = {"label": "Własna odpowiedź", "desc": note}
        note = ""
    else:
        opt = next((o for o in q["options"] if o["n"] == option), None)
        if opt is None:
            raise ValueError("nieznana opcja")
    today = dt.date.today().isoformat()
    answer = (
        (f"opcja {option}: {opt['label']}" if option else f"własna: {opt['desc']}")
        + (f" — {note}" if note else "")
        + f" ({today})"
    )
    start = md.index(f"## {qid} ")
    end = md.find("\n## ", start + 1)
    end = len(md) if end == -1 else end
    section = md[start:end].replace("- Status: Otwarte", "- Status: Rozstrzygnięte", 1)
    section = re.sub(
        r"\*\*Odpowiedź:\*\*.*", lambda _: f"**Odpowiedź:** {answer}", section, count=1
    )
    board.QUESTIONS.write_text(md[:start] + section + md[end:], encoding="utf-8")

    vision = board.VISION.read_text(encoding="utf-8")
    ids = [int(n) for n in re.findall(r"^\| D-(\d+) \|", vision, flags=re.M)]
    did = f"D-{(max(ids) + 1 if ids else 1):02d}"
    text = f"{q['title']} → {opt['label']}: {opt['desc']}".replace("|", "/")
    row = (
        f"| {did} | {q['area']} | {text} | Przyjęta | {today} | Odpowiedź na {qid}"
        + (f"; {note}" if note else "")
        + " |\n"
    )
    lines = vision.splitlines(keepends=True)
    last = max((i for i, ln in enumerate(lines) if ln.startswith("| D-")), default=len(lines) - 1)
    lines.insert(last + 1, row)
    board.VISION.write_text("".join(lines), encoding="utf-8")
    rerender()


def add_comment(task_id: str, text: str, author: str) -> None:
    md = board.SRC.read_text(encoding="utf-8")
    _, tasks = board.parse(md)
    if task_id not in {t["id"] for t in tasks}:
        raise ValueError(f"nieznane zadanie: {task_id}")
    text = " ".join(text.split())
    author = " ".join(author.split())[:40] or "anon"
    if not text or len(text) > MAX_LEN:
        raise ValueError(f"komentarz musi mieć 1–{MAX_LEN} znaków")
    if not re.fullmatch(r"[\w .@-]+", author):
        raise ValueError("autor: tylko litery, cyfry, spacja, . @ -")
    line = f"- **{task_id}** ({dt.date.today().isoformat()}, {author}): {text}\n"
    if SECTION not in md:
        md = md.rstrip("\n") + f"\n\n{SECTION}\n\n"
    board.SRC.write_text(md.rstrip("\n") + "\n" + line, encoding="utf-8")
    rerender()


def _require_str(obj: dict, key: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str):
        raise ValueError(f"pole {key} musi być tekstem")
    return value


def validate_phases(data: object) -> dict:
    if not isinstance(data, dict):
        raise ValueError("oczekiwano obiektu JSON")
    if _require_str(data, "app") not in {"simplybot", "ragger", "both"}:
        raise ValueError("nieznana aplikacja")
    if "author" in data:
        _require_str(data, "author")
    if "generated" in data:
        _require_str(data, "generated")
    status = data.get("status")
    if not isinstance(status, dict):
        raise ValueError("brak obiektu status")
    for key in ("business", "technical", "architecture", "architecture_mermaid"):
        _require_str(status, key)
    done = status.get("done")
    if not isinstance(done, list):
        raise ValueError("status.done musi być listą")
    if len(done) > 25:
        raise ValueError("status.done może mieć najwyżej 25 pozycji")
    for item in done:
        if not isinstance(item, dict):
            raise ValueError("element status.done musi być obiektem")
        for key in ("what", "ref", "date"):
            _require_str(item, key)
    phases = data.get("phases")
    if not isinstance(phases, list) or not phases:
        raise ValueError("phases musi być niepustą listą")
    seen_phases: set[str] = set()
    for phase in phases:
        if not isinstance(phase, dict):
            raise ValueError("faza musi być obiektem")
        pid = _require_str(phase, "id")
        if pid not in {"F1", "F2", "F3"}:
            raise ValueError(f"nieznana faza: {pid}")
        if pid in seen_phases:
            raise ValueError(f"zdublowana faza: {pid}")
        seen_phases.add(pid)
        for key in ("name", "goal_business", "goal_technical"):
            _require_str(phase, key)
    if seen_phases != {"F1", "F2", "F3"}:
        raise ValueError("phases musi zawierać F1, F2 i F3")
    cards = data.get("cards")
    if not isinstance(cards, list):
        raise ValueError("cards musi być listą")
    seen_cards: set[str] = set()
    for card in cards:
        if not isinstance(card, dict):
            raise ValueError("karta musi być obiektem")
        cid = _require_str(card, "id")
        if not cid or cid in seen_cards:
            raise ValueError(f"niepoprawne id karty: {cid}")
        seen_cards.add(cid)
        if _require_str(card, "app") not in {"simplybot", "ragger"}:
            raise ValueError(f"nieznana aplikacja karty {cid}")
        for key in ("title", "business", "technical"):
            value = _require_str(card, key)
            if key != "title" and not value.strip():
                raise ValueError(f"karta {cid} wymaga niepustego pola {key}")
        if _require_str(card, "phase") not in PHASE_IDS:
            raise ValueError(f"nieznana kolumna karty {cid}")
        if "from_phase" in card and card.get("from_phase") not in FROM_PHASE_IDS:
            raise ValueError(f"niepoprawne from_phase karty {cid}")
        if "decision" in card and card.get("decision") not in DECISIONS:
            raise ValueError(f"niepoprawne decision karty {cid}")
        if "decided" in card and (
            not isinstance(card.get("decided"), str) or not card["decided"].strip()
        ):
            raise ValueError(f"niepoprawne decided karty {cid}")
        if _require_str(card, "agent") not in AGENTS:
            raise ValueError(f"nieznany agent karty {cid}")
        if _require_str(card, "priority") not in PRIORITIES:
            raise ValueError(f"nieznany priorytet karty {cid}")
        if _require_str(card, "size") not in SIZES:
            raise ValueError(f"nieznany rozmiar karty {cid}")
        order = card.get("order")
        if not isinstance(order, int) or isinstance(order, bool):
            raise ValueError(f"order karty {cid} musi być liczbą całkowitą")
        deps = card.get("depends_on")
        if not isinstance(deps, list) or any(not isinstance(d, str) for d in deps):
            raise ValueError(f"depends_on karty {cid} musi być listą tekstów")
        proposed = card.get("proposed_by", [])
        if not isinstance(proposed, list) or any(not isinstance(p, str) for p in proposed):
            raise ValueError(f"proposed_by karty {cid} musi być listą tekstów")
        refs = card.get("refs", [])
        if not isinstance(refs, list) or any(not isinstance(r, str) for r in refs):
            raise ValueError(f"refs karty {cid} musi być listą tekstów")
    prefixes = [cid.split("-", 1)[0] for cid in seen_cards if "-" in cid]
    own = max(set(prefixes), key=prefixes.count) if prefixes else ""
    for card in cards:
        missing = [
            dep
            for dep in card["depends_on"]
            if dep not in seen_cards and ("-" not in dep or dep.split("-", 1)[0] == own)
        ]
        if missing:
            raise ValueError(f"nieznana zależność karty {card['id']}: {missing[0]}")
    return data


def save_phases(data: object) -> None:
    payload = validate_phases(data)
    PHASES_JSON.parent.mkdir(parents=True, exist_ok=True)
    with SAVE_LOCK:
        fd, tmp_name = tempfile.mkstemp(
            prefix=".roadmap-phases.", suffix=".tmp", dir=PHASES_JSON.parent
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, PHASES_JSON)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
            raise


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html", "/roadmap-kanban.html"):
            rerender()
            self._send(200, board.OUT.read_bytes(), "text/html; charset=utf-8")
        elif path == "/roadmap-phases.html":
            self._send(200, PHASES_HTML.read_bytes(), "text/html; charset=utf-8")
        elif path == "/roadmap-phases.json":
            self._send(200, PHASES_JSON.read_bytes(), "application/json; charset=utf-8")
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path not in ("/comment", "/decide", "/phases"):
            return self._send(404, b"not found", "text/plain")
        try:
            raw_len = self.headers.get("Content-Length")
            if raw_len is None:
                raise ValueError("brak Content-Length")
            size = int(raw_len)
            limit = MAX_PHASES_BYTES if path == "/phases" else 32768
            if size < 0 or size > limit:
                raise ValueError("za duże żądanie")
            raw = self.rfile.read(size) or b"{}"
            data = json.loads(raw)
            if path == "/comment":
                add_comment(
                    str(data.get("id", "")), str(data.get("text", "")), str(data.get("author", ""))
                )
            elif path == "/decide":
                decide(
                    str(data.get("qid", "")), int(data.get("option", 0)), str(data.get("note", ""))
                )
            else:
                save_phases(data)
        except (ValueError, json.JSONDecodeError, OSError, TypeError) as exc:
            return self._send(400, json.dumps({"error": str(exc)}).encode(), "application/json")
        self._send(200, b'{"ok":true}', "application/json")

    def log_message(self, fmt: str, *args: object) -> None:
        pass


if __name__ == "__main__":
    url = f"http://{HOST}:{PORT}/"
    print(f"Roadmapa: {url}  (Ctrl+C kończy)")
    webbrowser.open(url)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
