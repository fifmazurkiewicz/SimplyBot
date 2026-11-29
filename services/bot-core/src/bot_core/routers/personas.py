"""Endpoint wyboru persony dla UI (D-28, D-66, CORE-07) — bez UI w tym zadaniu."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from bot_core.persona import PersonaCatalog

router = APIRouter(prefix="/v1/personas", tags=["personas"])


class PersonaOut(BaseModel):
    id: str
    name: str
    persona_key: str
    default: bool


class PersonasResponse(BaseModel):
    personas: list[PersonaOut]
    default_persona_id: str


def get_personas(request: Request) -> PersonaCatalog:
    catalog: PersonaCatalog = request.app.state.personas
    return catalog


@router.get("")
def list_personas(
    catalog: Annotated[PersonaCatalog, Depends(get_personas)],
) -> PersonasResponse:
    return PersonasResponse(
        personas=[
            PersonaOut(id=p.id, name=p.name, persona_key=p.persona_key, default=p.default)
            for p in catalog.list()
        ],
        default_persona_id=catalog.default.id,
    )
