"""Tekstowy CLI rozmawia z botem w procesie (CORE-11)."""

import io
import os
import subprocess
import sys
from pathlib import Path

from bot_core.cli import main
from bot_core.config import Settings

TEST_SETTINGS = Settings(
    _env_file=None, environment="test", knowledge_client="fake", classifier_backend="stub"
)


def clean_env(**extra: str) -> dict[str, str]:
    """Środowisko procesu bez zmiennych BOT_CORE_* programisty."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("BOT_CORE_")}
    return {**env, **extra}


def test_cli_answers_question_from_stdin_with_source() -> None:
    stdin = io.StringIO("Ile kosztuje wypłata z bankomatu za granicą?\n")
    stdout = io.StringIO()

    exit_code = main(TEST_SETTINGS, stdin=stdin, stdout=stdout)

    out = stdout.getvalue()
    assert exit_code == 0
    assert "W czym mogę pomóc?" in out
    assert "3 procent" in out
    assert "dokument" in out and "Źródło:" not in out


def test_cli_stops_after_goodbye() -> None:
    stdin = io.StringIO("Do widzenia\nIle kosztuje wypłata z bankomatu za granicą?\n")
    stdout = io.StringIO()

    main(TEST_SETTINGS, stdin=stdin, stdout=stdout)

    assert "3 procent" not in stdout.getvalue()


def test_cli_runs_as_a_real_process(tmp_path: Path) -> None:
    env = clean_env(
        BOT_CORE_ENVIRONMENT="local",
        BOT_CORE_CLASSIFIER_BACKEND="stub",
        BOT_CORE_KNOWLEDGE_CLIENT="fake",
    )

    result = subprocess.run(
        [sys.executable, "-m", "bot_core.cli"],
        input="Ile kosztuje wypłata z bankomatu za granicą?\nDo widzenia\n",
        env=env,
        cwd=tmp_path,  # bez lokalnego .env
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0
    assert "3 procent" in result.stdout
    assert "Do widzenia" in result.stdout
