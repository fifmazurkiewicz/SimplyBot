# SimplyBot — bankowy voicebot (PL)

[![CI](https://github.com/fifmazurkiewicz/SimplyBot/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/fifmazurkiewicz/SimplyBot/actions/workflows/ci.yml)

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

Na `main` działają czat, akcje mock-banku, eskalacja, wyszukiwanie w grupie
`simplybot` Raggera i zakładka **Debug** dla administratora. Głos Track A
korzysta z tej samej logiki rozmowy. Stan weryfikacji live opisuje [roadmapa](docs/roadmap.md).

## Szybki start lokalny

Zainstaluj uv i Node.js 22.22.2 lub nowszy. Przygotuj konfigurację konta i backendów
według [instrukcji instalacji](docs/installation.md). W katalogu repozytorium wykonaj
`uv sync`, a następnie uruchom usługi w osobnych terminalach:

```bash
uv run --package bot-core uvicorn bot_core.main:app --port 8080
uv run --package mock-bank uvicorn mock_bank.main:app --port 8001
uv run python -m voice_gateway
cd ui && npm ci && npm run dev
```

Otwórz http://127.0.0.1:5173 i zaloguj się. Do rozmowy głosowej wybierz
**Zadzwoń (Track A)** i zezwól na mikrofon. Konfigurację STT/TTS, tokenu
serwisowego i Raggera opisują [gateway](docs/voice-gateway.md)
i [lokalne demo wiedzy](docs/demo-ragger.md).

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

Proces zmian: [AGENTS.md](AGENTS.md) (agent-toolkit).
