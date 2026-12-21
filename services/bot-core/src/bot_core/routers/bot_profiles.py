"""Publiczny katalog profili bota i konfiguracja głosu dla gateway (CORE-13)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from bot_core.accounts.deps import get_current_account
from bot_core.accounts.store import Account
from bot_core.bot_profile import account_voice
from bot_core.bot_profile.store import BotProfileStore

router = APIRouter(prefix="/v1/bot-profiles", tags=["bot-profiles"])


class BotProfileOut(BaseModel):
    id: str
    name: str
    default: bool
    # Głos i tempo profilu: UI pokazuje je jako „z profilu” i dla „Przywróć z profilu”.
    elevenlabs_voice_id: str = ""
    speech_rate: float = 1.0


class BotProfilesResponse(BaseModel):
    profiles: list[BotProfileOut]
    default_profile_id: str


class BotProfileVoiceOut(BaseModel):
    elevenlabs_voice_id: str = ""
    speech_rate: float = Field(ge=0.5, le=2.0)


def get_bot_profiles(request: Request) -> BotProfileStore:
    store: BotProfileStore = request.app.state.bot_profiles
    return store


@router.get("")
def list_bot_profiles(
    request: Request,
    catalog: Annotated[BotProfileStore, Depends(get_bot_profiles)],
    account: Annotated[Account, Depends(get_current_account)],
) -> BotProfilesResponse:
    cat = catalog.catalog()
    # F3: UI preselektuje profil zapisany na koncie (fallback: domyślny katalogu).
    effective = account_voice.resolve(cat, request.app.state.account_voice.get(account.id), None)
    return BotProfilesResponse(
        profiles=[
            BotProfileOut(
                id=p.id,
                name=p.name,
                default=p.default,
                elevenlabs_voice_id=p.elevenlabs_voice_id,
                speech_rate=p.speech_rate,
            )
            for p in cat.list()
        ],
        default_profile_id=effective.profile.id if effective else cat.default.id,
    )


@router.get("/{profile_id}/voice")
def profile_voice(
    profile_id: str,
    store: Annotated[BotProfileStore, Depends(get_bot_profiles)],
    _account: Annotated[Account, Depends(get_current_account)],
) -> BotProfileVoiceOut:
    profile = store.catalog().get(profile_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="unknown profile_id")
    return BotProfileVoiceOut(
        elevenlabs_voice_id=profile.elevenlabs_voice_id,
        speech_rate=profile.speech_rate,
    )
