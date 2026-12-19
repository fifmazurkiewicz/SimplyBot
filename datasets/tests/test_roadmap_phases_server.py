"""Handler tests for local roadmap phases save (`POST /phases`)."""

from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "roadmap_server", ROOT / "scripts" / "roadmap_server.py"
)
assert _SPEC and _SPEC.loader
server = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(server)


def _valid_payload() -> dict:
    return {
        "app": "simplybot",
        "author": "cursor",
        "status": {
            "business": "Stan biznesowy.",
            "technical": "Stan techniczny.",
            "architecture": "Architektura.",
            "architecture_mermaid": "flowchart LR\n  A-->B",
            "done": [{"what": "S0", "ref": "S0", "date": "2026-11-29"}],
        },
        "phases": [
            {
                "id": "F1",
                "name": "Granica",
                "goal_business": "Kontrakt.",
                "goal_technical": "Pin API.",
            },
            {
                "id": "F2",
                "name": "Jakość",
                "goal_business": "Trafność.",
                "goal_technical": "Pomiary.",
            },
            {
                "id": "F3",
                "name": "Produkcja",
                "goal_business": "Pilotaż.",
                "goal_technical": "SLO.",
            },
        ],
        "cards": [
            {
                "id": "SB-example",
                "app": "simplybot",
                "title": "Przyklad",
                "phase": "F1",
                "business": "Wartosc.",
                "technical": "Zmiana.",
                "agent": "cursor",
                "priority": "P1",
                "size": "S",
                "depends_on": [],
                "order": 0,
            }
        ],
    }


class DummyHandler(server.Handler):
    def __init__(self, method: str, path: str, body: bytes = b"") -> None:
        self.path = path
        self.headers = {"Content-Length": str(len(body))}
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.command = method
        self.code = 0
        self.body = b""

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.code = code
        self.body = body


@pytest.fixture
def phases_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "roadmap-phases.json"
    target.write_text('{"keep": true}\n', encoding="utf-8")
    html = tmp_path / "roadmap-phases.html"
    html.write_text("<!doctype html><title>fazy</title>", encoding="utf-8")
    monkeypatch.setattr(server, "PHASES_JSON", target)
    monkeypatch.setattr(server, "PHASES_HTML", html)
    return target


def test_post_phases_writes_valid_json(phases_files: Path) -> None:
    payload = _valid_payload()
    handler = DummyHandler("POST", "/phases", json.dumps(payload).encode())
    handler.do_POST()
    assert handler.code == 200
    assert json.loads(handler.body) == {"ok": True}
    saved = json.loads(phases_files.read_text(encoding="utf-8"))
    assert saved["cards"][0]["id"] == "SB-example"
    assert saved["cards"][0]["order"] == 0
    leftovers = list(phases_files.parent.glob("*.tmp"))
    assert leftovers == []


def test_post_phases_rejects_invalid_schema_without_write(phases_files: Path) -> None:
    before = phases_files.read_text(encoding="utf-8")
    bad = _valid_payload()
    bad["cards"][0]["priority"] = "P9"
    handler = DummyHandler("POST", "/phases", json.dumps(bad).encode())
    handler.do_POST()
    assert handler.code == 400
    assert "error" in json.loads(handler.body)
    assert phases_files.read_text(encoding="utf-8") == before


def test_post_phases_rejects_oversized_body(phases_files: Path) -> None:
    before = phases_files.read_text(encoding="utf-8")
    huge = b'{"x":"' + (b"a" * (server.MAX_PHASES_BYTES + 10)) + b'"}'
    handler = DummyHandler("POST", "/phases", huge)
    handler.do_POST()
    assert handler.code == 400
    assert "error" in json.loads(handler.body)
    assert phases_files.read_text(encoding="utf-8") == before


def test_post_phases_rejects_negative_content_length(phases_files: Path) -> None:
    before = phases_files.read_text(encoding="utf-8")
    handler = DummyHandler("POST", "/phases", b"{}")
    handler.headers = {"Content-Length": "-1"}
    handler.do_POST()
    assert handler.code == 400
    assert phases_files.read_text(encoding="utf-8") == before


def test_post_phases_rejects_missing_app_without_write(phases_files: Path) -> None:
    before = phases_files.read_text(encoding="utf-8")
    bad = _valid_payload()
    del bad["app"]
    handler = DummyHandler("POST", "/phases", json.dumps(bad).encode())
    handler.do_POST()
    assert handler.code == 400
    assert phases_files.read_text(encoding="utf-8") == before


def test_post_phases_accepts_external_dep_and_merged_fields(phases_files: Path) -> None:
    payload = _valid_payload()
    del payload["author"]
    payload["generated"] = "2026-12-19"
    payload["cards"][0]["depends_on"] = ["RG-ERROR-CONTRACT"]
    payload["cards"][0]["proposed_by"] = ["simplybot-claude", "ragger-codex"]
    handler = DummyHandler("POST", "/phases", json.dumps(payload).encode())
    handler.do_POST()
    assert handler.code == 200
    saved = json.loads(phases_files.read_text(encoding="utf-8"))
    assert saved["cards"][0]["depends_on"] == ["RG-ERROR-CONTRACT"]
    assert saved["cards"][0]["proposed_by"] == ["simplybot-claude", "ragger-codex"]


def test_post_phases_rejects_unknown_own_prefix_dep(phases_files: Path) -> None:
    before = phases_files.read_text(encoding="utf-8")
    bad = _valid_payload()
    bad["cards"][0]["depends_on"] = ["SB-missing"]
    handler = DummyHandler("POST", "/phases", json.dumps(bad).encode())
    handler.do_POST()
    assert handler.code == 400
    assert phases_files.read_text(encoding="utf-8") == before


def test_post_phases_rejects_invalid_proposed_by(phases_files: Path) -> None:
    before = phases_files.read_text(encoding="utf-8")
    bad = _valid_payload()
    bad["cards"][0]["proposed_by"] = "claude"
    handler = DummyHandler("POST", "/phases", json.dumps(bad).encode())
    handler.do_POST()
    assert handler.code == 400
    assert phases_files.read_text(encoding="utf-8") == before


def test_post_phases_accepts_ragger_board_with_simplybot_dep(phases_files: Path) -> None:
    payload = _valid_payload()
    payload["app"] = "ragger"
    payload["cards"][0]["id"] = "RG-example"
    payload["cards"][0]["app"] = "ragger"
    payload["cards"][0]["depends_on"] = ["SB-ragger-client-isolation"]
    handler = DummyHandler("POST", "/phases", json.dumps(payload).encode())
    handler.do_POST()
    assert handler.code == 200
    saved = json.loads(phases_files.read_text(encoding="utf-8"))
    assert saved["cards"][0]["depends_on"] == ["SB-ragger-client-isolation"]


def test_shipped_phases_json_validates() -> None:
    payload = json.loads((ROOT / "docs" / "roadmap-phases.json").read_text(encoding="utf-8"))
    server.validate_phases(payload)
    assert payload["app"] == "simplybot"
    assert "author" not in payload
    assert any("RG-" in dep for card in payload["cards"] for dep in card["depends_on"])
    assert all(isinstance(card.get("proposed_by"), list) for card in payload["cards"])
    assert all(isinstance(card.get("order"), int) for card in payload["cards"])


def test_post_phases_accepts_wontdo_and_refs(phases_files: Path) -> None:
    payload = _valid_payload()
    payload["cards"][0]["phase"] = "wontdo"
    payload["cards"][0]["refs"] = ["ADR-0001", "docs/threat-model.md"]
    handler = DummyHandler("POST", "/phases", json.dumps(payload).encode())
    handler.do_POST()
    assert handler.code == 200
    saved = json.loads(phases_files.read_text(encoding="utf-8"))
    assert saved["cards"][0]["phase"] == "wontdo"
    assert saved["cards"][0]["refs"] == ["ADR-0001", "docs/threat-model.md"]


def test_post_phases_accepts_accepted_and_from_phase(phases_files: Path) -> None:
    payload = _valid_payload()
    payload["cards"][0]["phase"] = "accepted"
    payload["cards"][0]["from_phase"] = "F2"
    handler = DummyHandler("POST", "/phases", json.dumps(payload).encode())
    handler.do_POST()
    assert handler.code == 200
    saved = json.loads(phases_files.read_text(encoding="utf-8"))
    assert saved["cards"][0]["phase"] == "accepted"
    assert saved["cards"][0]["from_phase"] == "F2"


def test_post_phases_accepts_wontdo_from_phase_and_omitted_from_phase(
    phases_files: Path,
) -> None:
    payload = _valid_payload()
    payload["cards"][0]["phase"] = "wontdo"
    payload["cards"][0]["from_phase"] = "F3"
    handler = DummyHandler("POST", "/phases", json.dumps(payload).encode())
    handler.do_POST()
    assert handler.code == 200
    saved = json.loads(phases_files.read_text(encoding="utf-8"))
    assert saved["cards"][0]["from_phase"] == "F3"
    omitted = _valid_payload()
    handler = DummyHandler("POST", "/phases", json.dumps(omitted).encode())
    handler.do_POST()
    assert handler.code == 200
    saved = json.loads(phases_files.read_text(encoding="utf-8"))
    assert "from_phase" not in saved["cards"][0]


@pytest.mark.parametrize("from_phase", ["accepted", "wontdo", "done", "", 1])
def test_post_phases_rejects_invalid_from_phase_without_write(
    phases_files: Path, from_phase: object
) -> None:
    before = phases_files.read_text(encoding="utf-8")
    bad = _valid_payload()
    bad["cards"][0]["phase"] = "accepted"
    bad["cards"][0]["from_phase"] = from_phase
    handler = DummyHandler("POST", "/phases", json.dumps(bad).encode())
    handler.do_POST()
    assert handler.code == 400
    assert phases_files.read_text(encoding="utf-8") == before


def test_post_phases_accepts_decision_and_decided(phases_files: Path) -> None:
    payload = _valid_payload()
    payload["cards"][0]["decision"] = "accepted"
    payload["cards"][0]["decided"] = "2026-12-19"
    handler = DummyHandler("POST", "/phases", json.dumps(payload).encode())
    handler.do_POST()
    assert handler.code == 200
    saved = json.loads(phases_files.read_text(encoding="utf-8"))
    assert saved["cards"][0]["decision"] == "accepted"
    assert saved["cards"][0]["decided"] == "2026-12-19"
    rejected = _valid_payload()
    rejected["cards"][0]["decision"] = "rejected"
    rejected["cards"][0]["decided"] = "2026-12-19"
    handler = DummyHandler("POST", "/phases", json.dumps(rejected).encode())
    handler.do_POST()
    assert handler.code == 200
    saved = json.loads(phases_files.read_text(encoding="utf-8"))
    assert saved["cards"][0]["decision"] == "rejected"


@pytest.mark.parametrize(
    "field,value",
    [
        ("decision", "maybe"),
        ("decision", ""),
        ("decision", 1),
        ("decided", ""),
        ("decided", "   "),
        ("decided", 20261219),
    ],
)
def test_post_phases_rejects_invalid_decision_fields_without_write(
    phases_files: Path, field: str, value: object
) -> None:
    before = phases_files.read_text(encoding="utf-8")
    bad = _valid_payload()
    bad["cards"][0][field] = value
    handler = DummyHandler("POST", "/phases", json.dumps(bad).encode())
    handler.do_POST()
    assert handler.code == 400
    assert phases_files.read_text(encoding="utf-8") == before


def test_post_phases_rejects_unknown_phase_without_write(phases_files: Path) -> None:
    before = phases_files.read_text(encoding="utf-8")
    bad = _valid_payload()
    bad["cards"][0]["phase"] = "done"
    handler = DummyHandler("POST", "/phases", json.dumps(bad).encode())
    handler.do_POST()
    assert handler.code == 400
    assert phases_files.read_text(encoding="utf-8") == before


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("technical", ""),
        ("business", ""),
        ("technical", "   "),
        ("business", "\n"),
    ],
)
def test_post_phases_rejects_blank_card_text_without_write(
    phases_files: Path, field: str, value: str
) -> None:
    before = phases_files.read_text(encoding="utf-8")
    bad = _valid_payload()
    bad["cards"][0][field] = value
    handler = DummyHandler("POST", "/phases", json.dumps(bad).encode())
    handler.do_POST()
    assert handler.code == 400
    assert "error" in json.loads(handler.body)
    assert phases_files.read_text(encoding="utf-8") == before


def test_post_phases_rejects_invalid_refs_without_write(phases_files: Path) -> None:
    before = phases_files.read_text(encoding="utf-8")
    bad = _valid_payload()
    bad["cards"][0]["refs"] = [1]
    handler = DummyHandler("POST", "/phases", json.dumps(bad).encode())
    handler.do_POST()
    assert handler.code == 400
    assert phases_files.read_text(encoding="utf-8") == before


def test_unknown_get_is_not_found(phases_files: Path) -> None:
    handler = DummyHandler("GET", "/nope")
    handler.do_GET()
    assert handler.code == 404


def test_post_phases_rejects_missing_content_length(phases_files: Path) -> None:
    before = phases_files.read_text(encoding="utf-8")
    handler = DummyHandler("POST", "/phases", json.dumps(_valid_payload()).encode())
    handler.headers = {}
    handler.do_POST()
    assert handler.code == 400
    assert phases_files.read_text(encoding="utf-8") == before


def test_get_phases_html_and_json(phases_files: Path) -> None:
    html = DummyHandler("GET", "/roadmap-phases.html")
    html.do_GET()
    assert html.code == 200
    assert b"fazy" in html.body
    raw = DummyHandler("GET", "/roadmap-phases.json")
    raw.do_GET()
    assert raw.code == 200
    assert json.loads(raw.body) == {"keep": True}


def test_comment_route_still_rejects_unknown_task(phases_files: Path) -> None:
    handler = DummyHandler(
        "POST",
        "/comment",
        json.dumps({"id": "NOPE-1", "text": "x", "author": "t"}).encode(),
    )
    handler.do_POST()
    assert handler.code == 400
    assert "error" in json.loads(handler.body)
