"""Admin: edytowalne ustawienia (prompty text/voice)."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from bot_core import gemini_live
from bot_core.accounts.deps import require_admin
from bot_core.accounts.store import Account
from bot_core.app_settings import MAX_PROMPT_CHARS, AppSettingsStore
from bot_core.bot_profile.catalog import (
    MAX_VOICE_PROMPT_CHARS,
    BotProfile,
    validate_profile_row,
)
from bot_core.bot_profile.store import BotProfileStore

router = APIRouter(prefix="/v1/admin/settings", tags=["admin-settings"])


def get_app_settings(request: Request) -> AppSettingsStore:
    store: AppSettingsStore = request.app.state.app_settings
    return store


def get_bot_profile_store(request: Request) -> BotProfileStore:
    store: BotProfileStore = request.app.state.bot_profiles
    return store


class PromptDefaultsOut(BaseModel):
    text: str
    voice: str


class PromptsOut(BaseModel):
    text: str
    voice: str
    text_is_custom: bool
    voice_is_custom: bool
    defaults: PromptDefaultsOut


class PromptsUpdate(BaseModel):
    text: str | None = Field(default=None, max_length=MAX_PROMPT_CHARS)
    voice: str | None = Field(default=None, max_length=MAX_PROMPT_CHARS)
    reset_text: bool = False
    reset_voice: bool = False


@router.get("/prompts", response_model=PromptsOut)
def get_prompts(
    _admin: Annotated[Account, Depends(require_admin)],
    store: Annotated[AppSettingsStore, Depends(get_app_settings)],
) -> PromptsOut:
    snap = store.prompts_snapshot()
    defaults = snap["defaults"]
    if not isinstance(defaults, dict):
        raise TypeError("prompts snapshot defaults must be a dict")
    return PromptsOut(
        text=str(snap["text"]),
        voice=str(snap["voice"]),
        text_is_custom=bool(snap["text_is_custom"]),
        voice_is_custom=bool(snap["voice_is_custom"]),
        defaults=PromptDefaultsOut(text=str(defaults["text"]), voice=str(defaults["voice"])),
    )


@router.put("/prompts", response_model=PromptsOut)
def put_prompts(
    body: PromptsUpdate,
    _admin: Annotated[Account, Depends(require_admin)],
    store: Annotated[AppSettingsStore, Depends(get_app_settings)],
) -> PromptsOut:
    if body.reset_text and body.text is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": {"code": "invalid_prompt_update"}},
        )
    if body.reset_voice and body.voice is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": {"code": "invalid_prompt_update"}},
        )
    if not (body.reset_text or body.reset_voice or body.text is not None or body.voice is not None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": {"code": "empty_prompt_update"}},
        )

    try:
        _apply_channel(store, "text", body.text, body.reset_text)
        _apply_channel(store, "voice", body.voice, body.reset_voice)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": {"code": "invalid_prompt", "message": str(exc)}},
        ) from exc

    return get_prompts(_admin, store)


def _apply_channel(
    store: AppSettingsStore,
    channel: Literal["text", "voice"],
    value: str | None,
    reset: bool,
) -> None:
    if reset:
        store.reset_prompt(channel)
    elif value is not None:
        store.set_prompt(channel, value)


class AdminBotProfileOut(BaseModel):
    id: str
    name: str
    elevenlabs_voice_id: str
    speech_rate: float = Field(ge=0.5, le=2.0)
    voice_prompt: str | None = Field(default=None, max_length=MAX_VOICE_PROMPT_CHARS)
    default: bool
    live_temperature: float | None = Field(default=None, ge=0.0, le=2.0, allow_inf_nan=False)
    live_affective_dialog: bool = False
    live_proactive_audio: bool | None = None


class AdminBotProfilesOut(BaseModel):
    profiles: list[AdminBotProfileOut]
    defaults: list[AdminBotProfileOut]
    # Co wspiera model z GEMINI_LIVE_MODEL (UI blokuje niewspierane opcje).
    live_capabilities: dict[str, bool] = Field(default_factory=dict)


class AdminBotProfilesUpdate(BaseModel):
    profiles: list[AdminBotProfileOut] | None = None
    reset: bool = False


def _profile_out(profile: BotProfile) -> AdminBotProfileOut:
    return AdminBotProfileOut(
        id=profile.id,
        name=profile.name,
        elevenlabs_voice_id=profile.elevenlabs_voice_id,
        speech_rate=profile.speech_rate,
        voice_prompt=profile.voice_prompt,
        default=profile.default,
        live_temperature=profile.live_temperature,
        live_affective_dialog=profile.live_affective_dialog,
        live_proactive_audio=profile.live_proactive_audio,
    )


@router.get("/bot-profiles", response_model=AdminBotProfilesOut)
def get_bot_profiles(
    request: Request,
    _admin: Annotated[Account, Depends(require_admin)],
    store: Annotated[BotProfileStore, Depends(get_bot_profile_store)],
) -> AdminBotProfilesOut:
    return AdminBotProfilesOut(
        profiles=[_profile_out(p) for p in store.catalog().list()],
        defaults=[_profile_out(p) for p in store.default_profiles()],
        live_capabilities=gemini_live.capabilities(request.app.state.settings.gemini_live_model),
    )


@router.put("/bot-profiles", response_model=AdminBotProfilesOut)
def put_bot_profiles(
    request: Request,
    body: AdminBotProfilesUpdate,
    _admin: Annotated[Account, Depends(require_admin)],
    store: Annotated[BotProfileStore, Depends(get_bot_profile_store)],
) -> AdminBotProfilesOut:
    if body.reset and body.profiles is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": {"code": "invalid_profile_update"}},
        )
    if not body.reset and body.profiles is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": {"code": "empty_profile_update"}},
        )
    try:
        if body.reset:
            store.reset_to_defaults()
        else:
            profile_rows = body.profiles
            if profile_rows is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail={"error": {"code": "empty_profile_update"}},
                )
            parsed = [
                validate_profile_row(
                    {
                        "id": row.id,
                        "name": row.name,
                        "elevenlabs_voice_id": row.elevenlabs_voice_id,
                        "speech_rate": row.speech_rate,
                        "voice_prompt": row.voice_prompt,
                        "default": row.default,
                        "live_temperature": row.live_temperature,
                        "live_affective_dialog": row.live_affective_dialog,
                        "live_proactive_audio": row.live_proactive_audio,
                    }
                )
                for row in profile_rows
            ]
            store.replace_all(parsed)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"error": {"code": "invalid_profile", "message": str(exc)}},
        ) from exc
    return get_bot_profiles(request, _admin, store)
