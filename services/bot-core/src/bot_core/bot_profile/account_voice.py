"""Ustawienia głosu per konto (F3): nadpisania profilu, głosu ElevenLabs i tempa mowy.

`None` w polu = dziedzicz z profilu bota (CORE-13). Prompt pochodzi wyłącznie z profilu
ustawianego przez admina — konto wybiera profil, ale nie pisze własnego promptu systemowego.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime

from bot_core.accounts import db
from bot_core.bot_profile.catalog import (
    MAX_SPEECH_RATE,
    MIN_SPEECH_RATE,
    BotProfile,
    BotProfileCatalog,
)
from bot_core.gemini_live import LiveSettings, validate_settings

_VOICE_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

# Tryb rozmowy głosowej (D-109): `chained_elevenlabs` = ElevenLabs STT → bot-core → TTS (domyślny),
# `gemini_live` = speech-to-speech Gemini Live z wiedzą wyłącznie przez narzędzie bot-core.
VOICE_MODES = ("chained_elevenlabs", "gemini_live")
DEFAULT_VOICE_MODE = "chained_elevenlabs"


@dataclass(frozen=True)
class AccountVoiceSettings:
    profile_id: str | None = None
    elevenlabs_voice_id: str | None = None
    speech_rate: float | None = None
    voice_mode: str = DEFAULT_VOICE_MODE
    live: LiveSettings = field(default_factory=LiveSettings)


@dataclass(frozen=True)
class EffectiveVoice:
    profile: BotProfile
    elevenlabs_voice_id: str
    speech_rate: float


def validate(settings: AccountVoiceSettings, catalog: BotProfileCatalog) -> None:
    if settings.profile_id is not None and catalog.get(settings.profile_id) is None:
        raise ValueError("unknown profile_id")
    if settings.elevenlabs_voice_id is not None and not _VOICE_ID.fullmatch(
        settings.elevenlabs_voice_id
    ):
        raise ValueError("invalid elevenlabs voice id")
    if settings.voice_mode not in VOICE_MODES:
        raise ValueError("invalid voice_mode")
    validate_settings(settings.live)
    if settings.speech_rate is not None and not (
        MIN_SPEECH_RATE <= settings.speech_rate <= MAX_SPEECH_RATE
    ):
        raise ValueError("invalid speech_rate")


def resolve(
    catalog: BotProfileCatalog,
    settings: AccountVoiceSettings,
    requested_profile_id: str | None,
) -> EffectiveVoice | None:
    """Profil: jawny wybór z rozmowy > zapisany na koncie > domyślny. `None` = nieznany profil."""
    profile_id = requested_profile_id or settings.profile_id
    profile = catalog.resolve(profile_id)
    if profile is None and requested_profile_id is None:
        # Zapisany profil zniknął z katalogu (admin go usunął) → domyślny, nie błąd.
        profile = catalog.default
    if profile is None:
        return None
    return EffectiveVoice(
        profile=profile,
        elevenlabs_voice_id=settings.elevenlabs_voice_id or profile.elevenlabs_voice_id,
        speech_rate=(
            settings.speech_rate if settings.speech_rate is not None else profile.speech_rate
        ),
    )


def _load_live(raw: str | None) -> LiveSettings:
    """Uszkodzony lub nieaktualny JSON (np. usunięty głos) → domyślne, nie błąd odczytu."""
    try:
        live = LiveSettings(**json.loads(raw)) if raw else LiveSettings()
        validate_settings(live)
    except (ValueError, TypeError):
        return LiveSettings()
    return live


class AccountVoiceStore:
    def __init__(self, database_path: str) -> None:
        self._path = database_path
        db.init_database(database_path)

    def get(self, account_id: str) -> AccountVoiceSettings:
        with db.connection(self._path) as conn:
            row = conn.execute(
                "SELECT profile_id, elevenlabs_voice_id, speech_rate, voice_mode, live_settings "
                "FROM account_voice_settings WHERE account_id = ?",
                (account_id,),
            ).fetchone()
        if row is None:
            return AccountVoiceSettings()
        rate = row["speech_rate"]
        return AccountVoiceSettings(
            profile_id=row["profile_id"],
            elevenlabs_voice_id=row["elevenlabs_voice_id"],
            speech_rate=float(rate) if rate is not None else None,
            voice_mode=row["voice_mode"]
            if row["voice_mode"] in VOICE_MODES
            else DEFAULT_VOICE_MODE,
            live=_load_live(row["live_settings"]),
        )

    def put(self, account_id: str, settings: AccountVoiceSettings) -> None:
        now = datetime.now(UTC).isoformat()
        with db.connection(self._path) as conn:
            conn.execute(
                "INSERT INTO account_voice_settings "
                "(account_id, profile_id, elevenlabs_voice_id, speech_rate, voice_mode, "
                "live_settings, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(account_id) DO UPDATE SET "
                "profile_id = excluded.profile_id, "
                "elevenlabs_voice_id = excluded.elevenlabs_voice_id, "
                "speech_rate = excluded.speech_rate, voice_mode = excluded.voice_mode, "
                "live_settings = excluded.live_settings, "
                "updated_at = excluded.updated_at",
                (
                    account_id,
                    settings.profile_id,
                    settings.elevenlabs_voice_id,
                    settings.speech_rate,
                    settings.voice_mode,
                    json.dumps(asdict(settings.live)),
                    now,
                ),
            )

    def delete(self, account_id: str) -> None:
        with db.connection(self._path) as conn:
            conn.execute("DELETE FROM account_voice_settings WHERE account_id = ?", (account_id,))
