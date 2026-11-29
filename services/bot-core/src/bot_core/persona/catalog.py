"""Katalog fikcyjnych person (D-66): metadane wyboru, bez profilu do LLM (D-71)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from importlib import resources


@dataclass(frozen=True)
class Persona:
    id: str
    name: str
    persona_key: str
    default: bool = False


class PersonaCatalog:
    def __init__(self, personas: list[Persona]) -> None:
        if not personas:
            raise ValueError("persona catalog must not be empty")
        defaults = [p for p in personas if p.default]
        if len(defaults) != 1:
            raise ValueError("persona catalog must have exactly one default")
        self._by_id = {p.id: p for p in personas}
        if len(self._by_id) != len(personas):
            raise ValueError("persona ids must be unique")
        self._default = defaults[0]
        self._all = list(personas)

    @property
    def default(self) -> Persona:
        return self._default

    def list(self) -> list[Persona]:
        return list(self._all)

    def get(self, persona_id: str) -> Persona | None:
        return self._by_id.get(persona_id)

    def resolve(self, persona_id: str | None) -> Persona | None:
        """Zwraca personę (domyślną gdy brak id) albo None przy nieznanym id."""
        if persona_id is None:
            return self._default
        return self._by_id.get(persona_id)


def load_persona_catalog() -> PersonaCatalog:
    raw = resources.files("bot_core.fixtures").joinpath("personas.json").read_text("utf-8")
    items = [
        Persona(
            id=row["id"],
            name=row["name"],
            persona_key=row["persona_key"],
            default=bool(row.get("default", False)),
        )
        for row in json.loads(raw)
    ]
    return PersonaCatalog(items)
