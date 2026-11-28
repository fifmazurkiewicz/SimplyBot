"""Local roadmap board with task comments.

Usage: python scripts/roadmap_server.py   ->  http://127.0.0.1:8765

Serves docs/roadmap-kanban.html and accepts POST /comment and POST /decide. Comments are
appended to the `## Komentarze` section of docs/roadmap.md (the canonical
source), then the board is re-rendered. Binds to localhost only.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_roadmap_kanban as board  # noqa: E402

HOST, PORT = "127.0.0.1", 8766
MAX_LEN = 1000
SECTION = "## Komentarze"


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


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path in ("/", "/index.html"):
            rerender()
            self._send(200, board.OUT.read_bytes(), "text/html; charset=utf-8")
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self) -> None:  # noqa: N802
        if self.path not in ("/comment", "/decide"):
            return self._send(404, b"not found", "text/plain")
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size > 32768:
                raise ValueError("za duże żądanie")
            data = json.loads(self.rfile.read(size) or b"{}")
            if self.path == "/comment":
                add_comment(
                    str(data.get("id", "")), str(data.get("text", "")), str(data.get("author", ""))
                )
            else:
                decide(
                    str(data.get("qid", "")), int(data.get("option", 0)), str(data.get("note", ""))
                )
        except (ValueError, json.JSONDecodeError) as exc:
            return self._send(400, json.dumps({"error": str(exc)}).encode(), "application/json")
        self._send(200, b'{"ok":true}', "application/json")

    def log_message(self, fmt: str, *args: object) -> None:
        pass


if __name__ == "__main__":
    url = f"http://{HOST}:{PORT}/"
    print(f"Roadmapa: {url}  (Ctrl+C kończy)")
    webbrowser.open(url)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
