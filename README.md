# SimplyBot — bankowy voicebot (PL)

[![CI](https://github.com/fifmazurkiewicz/SimplyBot/actions/workflows/ci.yml/badge.svg?branch=rebuild%2Fbank-voicebot)](https://github.com/fifmazurkiewicz/SimplyBot/actions/workflows/ci.yml)

Ćwiczenie do nauki narzędzi voicebotowych: bot rozmów fikcyjnego banku, który
rozpoznaje sprawę klienta, załatwia proste akcje (np. zastrzeżenie karty),
odpowiada z dokumentów z podaniem źródła i przekazuje rozmowę konsultantowi.
Powstaje dwa razy, żeby porównać podejścia (raport A vs B):

- **Track A — własny stos:** bot-core (intencje, flowy, polityki) + Ragger
  (wiedza, osobne repo) + mock-bank; ElevenLabs tylko jako STT/TTS; rozmowa
  przyciskiem „Zadzwoń” w przeglądarce. Budowany najpierw (D-43).
- **Track B — całość w ElevenLabs Agents**, bez naszych serwisów (po MVP A).

Dane klientów są wyłącznie fikcyjne. To pokazówka, nie produkt dla banku.

## Stan

Przebudowa na gałęzi `rebuild/bank-voicebot`, w cienkich przyrostach
([roadmapa](docs/roadmap.md)). Teraz **S1**: klasyfikator intencji LLM OpenRouter (CORE-02/MIG-05)
za portem bot-core, dopytanie przy niepewności i wielu intencjach, fikcyjna
wiedza z cytatem oraz czat tekstowy przez SSE. Jawny stub pozostaje do smoke
offline; akcje i eskalacja czekają na CORE-05/06. Pomiar: datasets/intents/reports/.

## Szybki start

Wymagane: [uv](https://docs.astral.sh/uv/) (instaluje Pythona 3.12) oraz Node.js 22 dla UI.

```bash
uv sync                                        # środowisko całego workspace'u
uv run --package bot-core bot-core-chat        # rozmowa w terminalu
uv run --package bot-core uvicorn bot_core.main:app --port 8000   # API (SSE)
uv run pytest                                  # testy
cd ui && npm ci && npm run dev                 # czat w przeglądarce: http://127.0.0.1:5173
```

Szczegóły: [instalacja](docs/installation.md), [użycie](docs/usage.md),
[API](docs/api-reference.md), [rozwój](docs/development.md).

## Dokumentacja

| Dokument | Zawartość |
|---|---|
| [docs/vision.md](docs/vision.md) | cel, kontekst, rejestr decyzji D-xx |
| [docs/adr/0001-granice-kontrakty-latencja.md](docs/adr/0001-granice-kontrakty-latencja.md) | granice serwisów, kontrakty tury, wiedzy i akcji, budżet latencji |
| [docs/architecture.md](docs/architecture.md) | architektura i diagramy (`docs/architecture/*.html`) |
| [docs/roadmap.md](docs/roadmap.md) | przyrosty S0–S6 i zadania; tablica `docs/roadmap-kanban.html` |
| [docs/intents.md](docs/intents.md), [docs/actions.md](docs/actions.md) | katalog intencji i akcji |
| [docs/testing-strategy.md](docs/testing-strategy.md) | mapa ryzyk i praktyka testów |
| [docs/open-questions.md](docs/open-questions.md) | pytania do właściciela |

Proces zmian: [AGENTS.md](AGENTS.md) (agent-toolkit). Stary prototyp czatu RAG
leży w `legacy/simplybot/` tylko jako materiał referencyjny (usuwany w MIG-03).
