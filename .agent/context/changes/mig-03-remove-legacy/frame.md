# Frame — mig-03-remove-legacy

## Problem

Katalog `legacy/simplybot/` trzyma stary prototyp (upload, Qdrant, embeddingi,
stary SDK ElevenLabs, Streamlit). Nowe ścieżki `services/` i `ui/` go nie używają;
trzymanie go w repo myli dokumentację i narzędzia (ruff/mypy exclude).

## Outcome

`legacy/` usunięty w całości; odwołania w pyproject, README i docs zaktualizowane;
krótka notka historyczna z SHA commita sprzed usunięcia; MIG-03 Done w roadmapie.

## Non-goals

- Nie migrujemy kodu z legacy do bot-core.
- Nie czekamy na CORE-08 / MIG-05 (koordynator dopuszcza teraz).
- Nie zmieniamy innych katalogów agentów ani `main`.
