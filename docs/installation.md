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

```bash
cp .env.example .env   # potem uzupełnij lokalnie; .env jest w .gitignore
```

| Zmienna | Przyrost | Opis |
|---|---|---|
| `BOT_CORE_ENVIRONMENT` | S0 | `local` / `test` / `production`; tryb deweloperski bez kont tylko w `local` |
| `BOT_CORE_KNOWLEDGE_CLIENT` | S0 | `fake` (MVP, D-85) albo `http` (S4) |
| `BOT_CORE_TIMEOUT_*`, `BOT_CORE_FILLER_AFTER_S` | S0 | timeouty etapów w sekundach (ADR 0001 §5) |
| `BOT_CORE_MOCK_BANK_URL` | S1 | adres mock-banku, domyślnie `http://127.0.0.1:8001` |
| `MOCK_BANK_TOKEN` | S1 | token serwisowy bot-core ↔ mock-bank; lokalnie losowy ciąg |
| `OPENROUTER_API_KEY` | S1 | klucz OpenRouter (sekret — tylko w `.env`) |
| `OPENROUTER_MODEL` | S1 | model LLM, domyślnie `google/gemini-3.8-flash` |

Klucze ElevenLabs (S3), Langfuse i Sentry (S2) oraz Raggera (S4) dochodzą
razem ze swoimi przyrostami. Sekretów nie wklejaj do czatu ani do commitów.

## Stary prototyp

Poprzednia wersja (FastAPI + langchain 0.0.x + Qdrant + Streamlit) leży w
`legacy/simplybot/` jako materiał referencyjny. Nie jest częścią workspace'u
i nie da się jej zainstalować na Pythonie 3.12; jest usuwana stopniowo w
MIG-02…MIG-05.
