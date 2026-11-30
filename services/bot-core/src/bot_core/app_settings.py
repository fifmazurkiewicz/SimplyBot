"""Trwałe ustawienia aplikacji w SQLite kont (prompty answerera itd.)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from bot_core.accounts import db
from bot_core.prompts import ANSWER_TEXT, ANSWER_VOICE

Channel = Literal["text", "voice"]

KEY_ANSWER_TEXT = "answer_prompt_text"
KEY_ANSWER_VOICE = "answer_prompt_voice"

_PROMPT_KEYS: dict[Channel, str] = {
    "text": KEY_ANSWER_TEXT,
    "voice": KEY_ANSWER_VOICE,
}

_DEFAULTS: dict[Channel, str] = {
    "text": ANSWER_TEXT,
    "voice": ANSWER_VOICE,
}

MAX_PROMPT_CHARS = 50_000


def _utcnow_iso() -> str:
    return datetime.now(UTC).isoformat()


class AppSettingsStore:
    """Klucz/wartość w tej samej bazie co konta (`BOT_CORE_ACCOUNTS_DB_PATH`)."""

    def __init__(self, database_path: str) -> None:
        self._path = database_path
        db.init_database(database_path)

    def get_prompt(self, channel: Channel) -> tuple[str, bool]:
        """Zwraca (treść, is_custom). Brak wiersza → spakowany default."""
        key = _PROMPT_KEYS[channel]
        with db.connection(self._path) as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return _DEFAULTS[channel], False
        return str(row["value"]), True

    def set_prompt(self, channel: Channel, value: str) -> None:
        text = value.strip()
        if not text:
            raise ValueError("pusty prompt")
        if len(text) > MAX_PROMPT_CHARS:
            raise ValueError("prompt za długi")
        key = _PROMPT_KEYS[channel]
        now = _utcnow_iso()
        with db.connection(self._path) as conn:
            conn.execute(
                "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                "updated_at = excluded.updated_at",
                (key, text, now),
            )

    def reset_prompt(self, channel: Channel) -> None:
        key = _PROMPT_KEYS[channel]
        with db.connection(self._path) as conn:
            conn.execute("DELETE FROM app_settings WHERE key = ?", (key,))

    def prompts_snapshot(self) -> dict[str, object]:
        text, text_custom = self.get_prompt("text")
        voice, voice_custom = self.get_prompt("voice")
        return {
            "text": text,
            "voice": voice,
            "text_is_custom": text_custom,
            "voice_is_custom": voice_custom,
            "defaults": {"text": ANSWER_TEXT, "voice": ANSWER_VOICE},
        }
