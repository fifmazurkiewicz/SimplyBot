# Instalacja SimplyBot

Przebudowa na bankowego voicebota (branch `rebuild/bank-voicebot`). Kontekst:
[vision](vision.md), granice i kontrakty: [ADR 0001](adr/0001-granice-kontrakty-latencja.md).

## Wymagania

- [uv](https://docs.astral.sh/uv/) 0.12+ (instaluje też Pythona 3.12, jeśli go brak)
- Git
- Docker nie jest wymagany

## Instalacja

```bash
git clone <adres-repozytorium> SimplyBot
cd SimplyBot
uv sync            # Python 3.12 + wszystkie serwisy workspace'u + narzędzia dev
uv sync --group docs   # opcjonalnie: MkDocs (kolejne zwykłe `uv sync` usuwa tę grupę)
```

## Uruchomienie serwisów

```bash
uv run --package bot-core  uvicorn bot_core.main:app  --reload --port 8000
uv run --package mock-bank uvicorn mock_bank.main:app --reload --port 8001
```

Sprawdzenie: `curl localhost:8000/health` i `curl localhost:8001/health` →
`{"status": "ok", ...}`.

## Zmienne środowiskowe

Na tym etapie serwisy nie potrzebują żadnych zmiennych. Lista zmiennych i plik
`.env.example` powstają w SH-10; sekrety trzymasz wyłącznie lokalnie w `.env`
(plik jest w `.gitignore`).

## Stary prototyp

Poprzednia wersja (FastAPI + langchain 0.0.x + Qdrant + Streamlit) leży w
`legacy/simplybot/` jako materiał referencyjny. Nie jest częścią workspace'u
i nie da się jej zainstalować na Pythonie 3.12; jest usuwana stopniowo w
MIG-02…MIG-05.
