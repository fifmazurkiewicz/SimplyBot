"""Metadane profili bota: głos ElevenLabs, tempo, opcjonalny prompt głosowy."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from importlib import resources

_VOICE_ID = re.compile(r"^[A-Za-z0-9_-]{0,128}$")
_PROFILE_ID = re.compile(r"^[a-z][a-z0-9_]{0,63}$")

MIN_SPEECH_RATE = 0.5
MAX_SPEECH_RATE = 2.0
MAX_VOICE_PROMPT_CHARS = 50_000


@dataclass(frozen=True)
class BotProfile:
    id: str
    name: str
    elevenlabs_voice_id: str
    speech_rate: float
    voice_prompt: str | None
    default: bool = False
    # D-127: opcje Gemini Live ustawiane przez admina; wysyłane tylko, gdy model je wspiera.
    live_temperature: float | None = None
    live_affective_dialog: bool = False
    live_proactive_audio: bool | None = None


class BotProfileCatalog:
    def __init__(self, profiles: list[BotProfile]) -> None:
        if not profiles:
            raise ValueError("bot profile catalog must not be empty")
        defaults = [p for p in profiles if p.default]
        if len(defaults) != 1:
            raise ValueError("bot profile catalog must have exactly one default")
        self._by_id = {p.id: p for p in profiles}
        if len(self._by_id) != len(profiles):
            raise ValueError("bot profile ids must be unique")
        self._default = defaults[0]
        self._all = list(profiles)

    @property
    def default(self) -> BotProfile:
        return self._default

    def list(self) -> list[BotProfile]:
        return list(self._all)

    def get(self, profile_id: str) -> BotProfile | None:
        return self._by_id.get(profile_id)

    def resolve(self, profile_id: str | None) -> BotProfile | None:
        if profile_id is None:
            return self._default
        return self._by_id.get(profile_id)


def validate_profile_row(row: dict[str, object]) -> BotProfile:
    pid = str(row["id"])
    if not _PROFILE_ID.fullmatch(pid):
        raise ValueError("invalid profile id")
    name = str(row["name"]).strip()
    if not name or len(name) > 120:
        raise ValueError("invalid profile name")
    voice_id = str(row.get("elevenlabs_voice_id", "")).strip()
    if not _VOICE_ID.fullmatch(voice_id):
        raise ValueError("invalid elevenlabs voice id")
    rate = float(str(row["speech_rate"]))
    if not MIN_SPEECH_RATE <= rate <= MAX_SPEECH_RATE:
        raise ValueError("invalid speech_rate")
    raw_prompt = row.get("voice_prompt")
    voice_prompt: str | None
    if raw_prompt is None:
        voice_prompt = None
    else:
        text = str(raw_prompt).strip()
        voice_prompt = text or None
        if voice_prompt and len(voice_prompt) > MAX_VOICE_PROMPT_CHARS:
            raise ValueError("voice_prompt za długi")
    raw_temp = row.get("live_temperature")
    live_temperature = None if raw_temp is None else float(str(raw_temp))
    if live_temperature is not None and not 0.0 <= live_temperature <= 2.0:
        raise ValueError("invalid live_temperature")
    raw_proactive = row.get("live_proactive_audio")
    return BotProfile(
        id=pid,
        name=name,
        elevenlabs_voice_id=voice_id,
        speech_rate=rate,
        voice_prompt=voice_prompt,
        default=bool(row.get("default", False)),
        live_temperature=live_temperature,
        live_affective_dialog=bool(row.get("live_affective_dialog", False)),
        live_proactive_audio=None if raw_proactive is None else bool(raw_proactive),
    )


def profiles_from_json(text: str) -> list[BotProfile]:
    raw = json.loads(text)
    if not isinstance(raw, list):
        raise ValueError("profiles must be a list")
    profiles = [validate_profile_row(item) for item in raw]
    BotProfileCatalog(profiles)
    return profiles


def load_default_profiles() -> list[BotProfile]:
    body = resources.files("bot_core.fixtures").joinpath("bot_profiles.json").read_text("utf-8")
    return profiles_from_json(body)
