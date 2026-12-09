# SimplyBot — bankowy voicebot (PL)

[![CI](https://github.com/fifmazurkiewicz/SimplyBot/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/fifmazurkiewicz/SimplyBot/actions/workflows/ci.yml)

Ćwiczenie do nauki narzędzi voicebotowych: bot rozmów fikcyjnego banku, który
rozpoznaje sprawę klienta, załatwia proste akcje (np. zastrzeżenie karty),
odpowiada z dokumentów z podaniem źródła i przekazuje rozmowę konsultantowi.
Architektura — własny stos:

- bot-core (intencje, flowy, polityki) + Ragger (wiedza, osobne repo) + mock-bank;
  ElevenLabs tylko jako STT/TTS; rozmowa przyciskiem „Zadzwoń” w przeglądarce.
- Admin: zakładka **Debug** (ślad tury), retencja RODO, threat model — fazy I/J na `main`.

Dane klientów są wyłącznie fikcyjne. To pokazówka, nie produkt dla banku.

## Stan

**MVP (S0–S4) Done** na `main`, potem F1–F5, G1–G3 oraz fazy **I/J**
(#209–#219): budżet wiedzy, Debug, H1/H2, OPS RODO/threat, harness EVAL-03,
usunięcie dual-provider. Roadmapa: [docs/roadmap.md](docs/roadmap.md).

Lokalnie UI proxy `/v1` → bot-core **`:8080`** (Ragger zwykle zajmuje `:8000`).

## Szybki start

Wymagane: [uv](https://docs.astral.sh/uv/) (instaluje Pythona 3.12) oraz Node.js 22 dla UI.

```bash
cp .env.example .env   # uzupełnij klucze lokalnie; nie commituj `.env`
uv sync
uv run --package bot-core bot-core-chat
uv run --package bot-core uvicorn bot_core.main:app --host 127.0.0.1 --port 8080
uv run --package mock-bank uvicorn mock_bank.main:app --host 127.0.0.1 --port 8001
uv run pytest
cd ui && npm ci && npm run dev   # http://127.0.0.1:5173
```

Głos (opcjonalnie): voice gateway na `:8002` — szczegóły w
[docs/voice-gateway.md](docs/voice-gateway.md) (aktualizacja w toku: PR #220).
Harness TOiPA: [docs/eval/README.md](docs/eval/README.md).

Szczegóły: [instalacja](docs/installation.md), [użycie](docs/usage.md),
[API](docs/api-reference.md), [rozwój](docs/development.md).

## Dokumentacja

| Dokument | Zawartość |
|---|---|
| [docs/vision.md](docs/vision.md) | cel, kontekst, rejestr decyzji D-xx |
| [docs/adr/0001-granice-kontrakty-latencja.md](docs/adr/0001-granice-kontrakty-latencja.md) | granice serwisów, kontrakty, budżet latencji |
| [docs/architecture.md](docs/architecture.md) | architektura i diagramy (`docs/architecture/*.html`) |
| [docs/roadmap.md](docs/roadmap.md) | przyrosty i fazy; tablica `docs/roadmap-kanban.html` |
| [docs/ops-rodo-retention.md](docs/ops-rodo-retention.md) · [docs/threat-model.md](docs/threat-model.md) | OPS-02 / OPS-01 |
| [docs/eval/README.md](docs/eval/README.md) | TOiPA G1–G3 + harness H4/EVAL-03 |
| [docs/testing-strategy.md](docs/testing-strategy.md) | mapa ryzyk i praktyka testów |
| [docs/open-questions.md](docs/open-questions.md) | pytania do właściciela |

Proces zmian: [AGENTS.md](AGENTS.md) (agent-toolkit).
