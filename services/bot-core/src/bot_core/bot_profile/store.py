"""Trwały katalog profili w SQLite (`app_settings`)."""

from __future__ import annotations

import json

from bot_core.accounts import db
from bot_core.bot_profile.catalog import (
    BotProfile,
    BotProfileCatalog,
    load_default_profiles,
    profiles_from_json,
)

KEY_BOT_PROFILES = "bot_profiles_v1"


class BotProfileStore:
    def __init__(self, database_path: str) -> None:
        self._path = database_path
        db.init_database(database_path)

    def _load_raw(self) -> list[BotProfile]:
        with db.connection(self._path) as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (KEY_BOT_PROFILES,),
            ).fetchone()
        if row is None:
            return load_default_profiles()
        return profiles_from_json(str(row["value"]))

    def catalog(self) -> BotProfileCatalog:
        return BotProfileCatalog(self._load_raw())

    def default_profiles(self) -> list[BotProfile]:
        return load_default_profiles()

    def replace_all(self, profiles: list[BotProfile]) -> None:
        BotProfileCatalog(profiles)
        payload = json.dumps(
            [
                {
                    "id": p.id,
                    "name": p.name,
                    "elevenlabs_voice_id": p.elevenlabs_voice_id,
                    "speech_rate": p.speech_rate,
                    "voice_prompt": p.voice_prompt,
                    "default": p.default,
                    "live_temperature": p.live_temperature,
                    "live_affective_dialog": p.live_affective_dialog,
                    "live_proactive_audio": p.live_proactive_audio,
                }
                for p in profiles
            ],
            ensure_ascii=False,
        )
        from datetime import UTC, datetime

        now = datetime.now(UTC).isoformat()
        with db.connection(self._path) as conn:
            conn.execute(
                "INSERT INTO app_settings (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                "updated_at = excluded.updated_at",
                (KEY_BOT_PROFILES, payload, now),
            )

    def reset_to_defaults(self) -> None:
        with db.connection(self._path) as conn:
            conn.execute("DELETE FROM app_settings WHERE key = ?", (KEY_BOT_PROFILES,))
