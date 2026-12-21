"""F3: ustawienia głosu per konto + efektywna konfiguracja dla voice gateway."""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field

from bot_core import gemini_live
from bot_core.accounts.deps import get_current_account
from bot_core.accounts.store import Account
from bot_core.bot_profile.account_voice import (
    AccountVoiceSettings,
    AccountVoiceStore,
    resolve,
    validate,
)
from bot_core.bot_profile.catalog import MAX_SPEECH_RATE, MIN_SPEECH_RATE
from bot_core.bot_profile.store import BotProfileStore
from bot_core.gateway_auth import require_gateway

router = APIRouter(prefix="/v1/me/voice-settings", tags=["voice-settings"])


def get_account_voice(request: Request) -> AccountVoiceStore:
    store: AccountVoiceStore = request.app.state.account_voice
    return store


def get_bot_profiles(request: Request) -> BotProfileStore:
    store: BotProfileStore = request.app.state.bot_profiles
    return store


class LiveSettingsBody(BaseModel):
    """Biała lista ustawień Gemini Live; nieznane pola (model, instrukcja, narzędzia) → 422."""

    model_config = ConfigDict(extra="forbid")

    voice_name: str | None = Field(default=None, max_length=32)
    language_code: str | None = Field(default=None, max_length=8)
    silence_ms: int | None = Field(default=None, ge=200, le=2000)
    start_sensitivity: Literal["low", "high"] | None = None
    end_sensitivity: Literal["low", "high"] | None = None
    pace: Literal["slow", "normal", "fast"] | None = None

    def to_settings(self) -> gemini_live.LiveSettings:
        return gemini_live.LiveSettings(**self.model_dump())


class VoiceSettingsBody(BaseModel):
    """`null` = dziedzicz z profilu bota."""

    profile_id: str | None = Field(default=None, max_length=64)
    elevenlabs_voice_id: str | None = Field(default=None, max_length=128)
    speech_rate: float | None = Field(
        default=None, ge=MIN_SPEECH_RATE, le=MAX_SPEECH_RATE, allow_inf_nan=False
    )
    # D-109: tryb rozmowy; brak pola w żądaniu = domyślny chained_elevenlabs.
    voice_mode: Literal["chained_elevenlabs", "gemini_live"] = "chained_elevenlabs"
    # D-127: ustawienia Gemini Live (null/brak = domyślne).
    live: LiveSettingsBody = Field(default_factory=LiveSettingsBody)


class EffectiveVoiceOut(BaseModel):
    profile_id: str
    elevenlabs_voice_id: str
    speech_rate: float
    voice_mode: str


def _out(s: AccountVoiceSettings) -> VoiceSettingsBody:
    return VoiceSettingsBody(
        profile_id=s.profile_id,
        elevenlabs_voice_id=s.elevenlabs_voice_id,
        speech_rate=s.speech_rate,
        voice_mode=s.voice_mode,
        live=LiveSettingsBody(**asdict(s.live)),
    )


@router.get("")
def get_voice_settings(
    account: Annotated[Account, Depends(get_current_account)],
    store: Annotated[AccountVoiceStore, Depends(get_account_voice)],
    profiles: Annotated[BotProfileStore, Depends(get_bot_profiles)],
) -> VoiceSettingsBody:
    saved = store.get(account.id)
    if saved.profile_id is not None and profiles.catalog().get(saved.profile_id) is None:
        # Profil usunięty przez admina → null, żeby formularz load+save nie dostał 422.
        saved = AccountVoiceSettings(
            None, saved.elevenlabs_voice_id, saved.speech_rate, saved.voice_mode, saved.live
        )
    return _out(saved)


@router.put("")
def put_voice_settings(
    body: VoiceSettingsBody,
    account: Annotated[Account, Depends(get_current_account)],
    store: Annotated[AccountVoiceStore, Depends(get_account_voice)],
    profiles: Annotated[BotProfileStore, Depends(get_bot_profiles)],
) -> VoiceSettingsBody:
    voice_id = (body.elevenlabs_voice_id or "").strip() or None
    settings = AccountVoiceSettings(
        body.profile_id, voice_id, body.speech_rate, body.voice_mode, body.live.to_settings()
    )
    try:
        validate(settings, profiles.catalog())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": {"code": "invalid_voice_settings", "message": str(exc)}},
        ) from exc
    store.put(account.id, settings)
    return _out(settings)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def reset_voice_settings(
    account: Annotated[Account, Depends(get_current_account)],
    store: Annotated[AccountVoiceStore, Depends(get_account_voice)],
) -> Response:
    store.delete(account.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/effective", dependencies=[Depends(require_gateway)])
def effective_voice(
    account: Annotated[Account, Depends(get_current_account)],
    store: Annotated[AccountVoiceStore, Depends(get_account_voice)],
    profiles: Annotated[BotProfileStore, Depends(get_bot_profiles)],
    profile_id: Annotated[str | None, Query(max_length=64)] = None,
) -> EffectiveVoiceOut:
    """Jedno źródło prawdy dla gateway: profil + głos + tempo po nadpisaniach konta."""
    effective = resolve(profiles.catalog(), store.get(account.id), profile_id)
    if effective is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown profile_id")
    return EffectiveVoiceOut(
        profile_id=effective.profile.id,
        elevenlabs_voice_id=effective.elevenlabs_voice_id,
        speech_rate=effective.speech_rate,
        voice_mode=store.get(account.id).voice_mode,
    )
