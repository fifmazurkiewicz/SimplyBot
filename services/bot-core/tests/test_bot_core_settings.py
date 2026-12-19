"""Konfiguracja i bezpieczny start: bez kont tylko lokalnie (D-83); http wymaga RAGGER_*."""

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


def test_default_knowledge_client_is_http() -> None:
    assert Settings(_env_file=None).knowledge_client == "http"


def test_admin_env_aliases(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_LOGIN", "env-admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "env-admin-pass1")
    config = Settings(_env_file=None)
    assert config.admin_login == "env-admin"
    assert config.admin_password.get_secret_value() == "env-admin-pass1"
    assert "env-admin-pass1" not in repr(config)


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
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("BOT_CORE_") and k not in ("ADMIN_LOGIN", "ADMIN_PASSWORD")
    }
    env["BOT_CORE_ENVIRONMENT"] = "production"
    env["BOT_CORE_KNOWLEDGE_CLIENT"] = "fake"

    result = subprocess.run(
        [sys.executable, "-c", "from bot_core.main import create_app; create_app()"],
        env=env,
        cwd=tmp_path,  # bez lokalnego .env
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode != 0
    assert "CORE-14" in result.stderr


def test_import_main_does_not_expose_or_create_an_app(tmp_path: Path) -> None:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("BOT_CORE_") and k not in ("ADMIN_LOGIN", "ADMIN_PASSWORD")
    }
    env["BOT_CORE_ENVIRONMENT"] = "production"
    env["BOT_CORE_KNOWLEDGE_CLIENT"] = "fake"

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from bot_core import main; "
            "assert 'app' not in vars(main); "
            "assert not hasattr(main, '__getattr__')",
        ],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr


def test_uvicorn_factory_loads_create_app_in_a_process(tmp_path: Path) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("BOT_CORE_")}
    env.update(
        BOT_CORE_ENVIRONMENT="test",
        BOT_CORE_KNOWLEDGE_CLIENT="fake",
        BOT_CORE_CLASSIFIER_BACKEND="stub",
        BOT_CORE_ACCOUNTS_DB_PATH=str(tmp_path / "factory.sqlite"),
    )

    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from uvicorn import Config; "
            "config = Config('bot_core.main:create_app', factory=True); "
            "config.load(); assert config.loaded_app is not None",
        ],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("environment", ["local", "test"])
def test_service_starts_in_local_and_test(
    tmp_path: Path, environment: Literal["local", "test"]
) -> None:
    create_app(
        Settings(
            _env_file=None,
            environment=environment,
            knowledge_client="fake",
            accounts_db_path=str(tmp_path / "accounts.sqlite"),
        )
    )


def test_service_refuses_to_start_in_production_without_accounts(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="CORE-14"):
        create_app(
            Settings(
                _env_file=None,
                environment="production",
                knowledge_client="fake",
                accounts_db_path=str(tmp_path / "empty.sqlite"),
            )
        )


SYNTH_KEY = "QA24synth-" + "a" * 12


def _http_settings(tmp_path: Path, **kw: object) -> Settings:
    return Settings(
        _env_file=None,
        environment="local",
        knowledge_client="http",
        accounts_db_path=str(tmp_path / "accounts.sqlite"),
        **kw,  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    "kw",
    [
        {},
        {"ragger_base_url": "https://ragger.invalid"},
        {"ragger_api_key": SYNTH_KEY},
        {"ragger_base_url": "ftp://ragger.invalid", "ragger_api_key": SYNTH_KEY},
    ],
)
def test_http_knowledge_requires_base_url_and_key(tmp_path: Path, kw: dict[str, str]) -> None:
    with pytest.raises(RuntimeError, match="RAGGER"):
        create_app(_http_settings(tmp_path, **kw))


def test_production_requires_https_ragger(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        knowledge_client="http",
        ragger_base_url="http://ragger.invalid",
        ragger_api_key=SYNTH_KEY,
        bootstrap_admin_login="admin",
        bootstrap_admin_password_hash="synthetic-hash",
        accounts_db_path=str(tmp_path / "accounts.sqlite"),
    )
    with pytest.raises(RuntimeError, match="https"):
        create_app(settings)


def test_filler_must_come_before_the_first_sentence_deadline() -> None:
    with pytest.raises(ValueError, match="filler_after_s"):
        Settings(_env_file=None, filler_after_s=5, timeout_first_sentence_s=4)


def test_mock_bank_url_requires_token(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match="MOCK_BANK_TOKEN"):
        create_app(
            Settings(
                _env_file=None,
                environment="test",
                knowledge_client="fake",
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


def test_knowledge_budget_is_soft_and_hard_timeout_only_guards_against_hangs() -> None:
    # D-103: live Ragger 1,9–3,8 s; twardy limit musi to mieścić z dużym zapasem.
    settings = Settings(_env_file=None)

    assert settings.budget_knowledge_s == 2.0
    assert 10 <= settings.timeout_knowledge_s <= 20
    assert settings.timeout_knowledge_s < settings.timeout_first_sentence_s
