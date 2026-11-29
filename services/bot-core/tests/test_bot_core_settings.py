"""Konfiguracja i bezpieczny start: bez kont tylko lokalnie (D-83), wiedza tylko fake (D-85)."""

import os
import subprocess
import sys
from pathlib import Path
from typing import Literal

import pytest
from bot_core.config import Settings
from bot_core.main import create_app


def test_settings_are_read_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOT_CORE_TIMEOUT_KNOWLEDGE_S", "1.5")

    assert Settings(_env_file=None).timeout_knowledge_s == 1.5


def test_default_environment_is_local() -> None:
    assert Settings(_env_file=None).environment == "local"


def test_openrouter_key_alias_ignores_bot_core_prefix_and_hides_repr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic-key-for-alias")
    config = Settings(_env_file=None)
    assert config.openrouter_api_key.get_secret_value() == "synthetic-key-for-alias"
    assert "synthetic-key-for-alias" not in repr(config)


def test_openrouter_spend_limit_and_price_margin_are_configurable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("BOT_CORE_OPENROUTER_DAILY_SPEND_LIMIT_USD", "2.5")
    monkeypatch.setenv("BOT_CORE_OPENROUTER_PRICE_MARGIN", "1.5")
    config = Settings(_env_file=None)
    assert float(config.openrouter_daily_spend_limit_usd) == 2.5
    assert float(config.openrouter_price_margin) == 1.5


def test_server_process_exits_with_error_in_production(tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("BOT_CORE_")}
    env["BOT_CORE_ENVIRONMENT"] = "production"

    result = subprocess.run(
        [sys.executable, "-c", "import bot_core.main"],
        env=env,
        cwd=tmp_path,  # bez lokalnego .env
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode != 0
    assert "CORE-14" in result.stderr


@pytest.mark.parametrize("environment", ["local", "test"])
def test_service_starts_in_local_and_test(
    tmp_path: Path, environment: Literal["local", "test"]
) -> None:
    create_app(
        Settings(
            _env_file=None,
            environment=environment,
            accounts_db_path=str(tmp_path / "accounts.sqlite"),
        )
    )


def test_service_refuses_to_start_in_production_without_accounts(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="CORE-14"):
        create_app(
            Settings(
                _env_file=None,
                environment="production",
                accounts_db_path=str(tmp_path / "empty.sqlite"),
            )
        )


def test_real_ragger_client_is_not_available_before_s4(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="fake"):
        create_app(
            Settings(
                _env_file=None,
                environment="local",
                knowledge_client="http",
                accounts_db_path=str(tmp_path / "accounts.sqlite"),
            )
        )


def test_filler_must_come_before_the_first_sentence_deadline() -> None:
    with pytest.raises(ValueError, match="filler_after_s"):
        Settings(_env_file=None, filler_after_s=5, timeout_first_sentence_s=4)


def test_mock_bank_url_requires_token(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="MOCK_BANK_TOKEN"):
        create_app(
            Settings(
                _env_file=None,
                environment="test",
                mock_bank_url="http://127.0.0.1:8001",
                mock_bank_token="",
                accounts_db_path=str(tmp_path / "accounts.sqlite"),
            )
        )


def test_mock_bank_token_is_secret_str_in_repr() -> None:
    """REV-09: token nie wycieka w repr(Settings)."""
    settings = Settings(
        _env_file=None,
        environment="test",
        mock_bank_token="super-secret-token-value",
    )
    rendered = repr(settings)
    assert "super-secret-token-value" not in rendered
    assert settings.mock_bank_token.get_secret_value() == "super-secret-token-value"
