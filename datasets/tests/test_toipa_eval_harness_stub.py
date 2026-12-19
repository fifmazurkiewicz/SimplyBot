"""SB-ci-eval-smoke: harness EVAL-03 na atrapach, bez żywego Raggera i modelu."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "toipa_eval_harness", ROOT / "scripts" / "toipa_eval_harness.py"
)
assert _SPEC and _SPEC.loader
h = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(h)


def test_stub_cli_writes_report_without_admin_or_live_services(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ADMIN_LOGIN", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("BOT_CORE_ADMIN_LOGIN", raising=False)
    monkeypatch.delenv("BOT_CORE_ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("RAGGER_API_KEY", raising=False)
    monkeypatch.setattr(
        "sys.argv",
        [
            "toipa_eval_harness.py",
            "--stub",
            "--runs",
            "1",
            "--only",
            "1,3,M1",
            "--out-dir",
            str(tmp_path),
            "--label",
            "ci-eval-03-stub",
        ],
    )
    assert h.main() == 0
    raw = json.loads((tmp_path / "ci-eval-03-stub.json").read_text(encoding="utf-8"))
    assert raw["meta"]["stub"] is True
    ids = [sc["id"] for sc in raw["runs"][0]]
    assert ids == ["1", "3", "M1"]
    assert (tmp_path / "ci-eval-03-stub.md").is_file()


def test_live_cli_without_admin_credentials_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ADMIN_LOGIN", raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD", raising=False)
    monkeypatch.delenv("BOT_CORE_ADMIN_LOGIN", raising=False)
    monkeypatch.delenv("BOT_CORE_ADMIN_PASSWORD", raising=False)
    monkeypatch.setattr("sys.argv", ["toipa_eval_harness.py", "--runs", "1", "--only", "1"])
    assert h.main() == 2
