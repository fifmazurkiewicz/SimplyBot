"""SB-sentry-usuniecie: produkt nie instaluje ani nie dokumentuje Sentry."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PRODUCT_DOCS = (
    "docs/installation.md",
    "docs/architecture.md",
    "docs/development.md",
    "docs/api-reference.md",
    "docs/index.md",
    "docs/threat-model.md",
    "docs/testing-strategy.md",
    "docs/adr/0001-granice-kontrakty-latencja.md",
    ".env.example",
    "mkdocs.yml",
)


def test_services_do_not_ship_sentry_sdk_or_monitoring_modules() -> None:
    for pkg in ("services/bot-core/pyproject.toml", "services/mock-bank/pyproject.toml"):
        assert "sentry" not in (ROOT / pkg).read_text(encoding="utf-8").lower()
    assert not (ROOT / "services/bot-core/src/bot_core/monitoring.py").exists()
    assert not (ROOT / "services/mock-bank/src/mock_bank/monitoring.py").exists()
    assert not (ROOT / "services/bot-core/tests/test_bot_core_monitoring.py").exists()
    assert not (ROOT / "services/mock-bank/tests/test_mock_bank_monitoring.py").exists()
    assert "sentry-sdk" not in (ROOT / "uv.lock").read_text(encoding="utf-8")


def test_settings_have_no_sentry_fields() -> None:
    from bot_core.config import Settings as BotSettings
    from mock_bank.config import Settings as BankSettings

    for fields in (BotSettings.model_fields, BankSettings.model_fields):
        assert "sentry_dsn" not in fields
        assert "sentry_release" not in fields


def test_current_product_docs_do_not_offer_sentry_setup() -> None:
    assert not (ROOT / "docs/monitoring.md").exists()
    for rel in PRODUCT_DOCS:
        text = (ROOT / rel).read_text(encoding="utf-8").lower()
        assert "sentry" not in text, rel
