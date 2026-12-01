"""Admin: edytowalne ustawienia (prompty text/voice)."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from bot_core.accounts.deps import require_admin
from bot_core.accounts.store import Account
from bot_core.app_settings import MAX_PROMPT_CHARS, AppSettingsStore

router = APIRouter(prefix="/v1/admin/settings", tags=["admin-settings"])


def get_app_settings(request: Request) -> AppSettingsStore:
    store: AppSettingsStore = request.app.state.app_settings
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
