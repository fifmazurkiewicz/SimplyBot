"""Kontekst „dzwonię jako”: katalog person i maskowanie wyników narzędzi (CORE-07)."""

from bot_core.persona.catalog import Persona, PersonaCatalog, load_persona_catalog
from bot_core.persona.masking import tool_result_for_prompt

__all__ = [
    "Persona",
    "PersonaCatalog",
    "load_persona_catalog",
    "tool_result_for_prompt",
]
