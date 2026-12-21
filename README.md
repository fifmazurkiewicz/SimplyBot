# SimplyBot — bankowy voicebot (PL)

[![CI](https://github.com/fifmazurkiewicz/SimplyBot/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/fifmazurkiewicz/SimplyBot/actions/workflows/ci.yml)

Ćwiczenie do nauki narzędzi voicebotowych: bot rozmów fikcyjnego banku, który
rozpoznaje sprawę klienta, załatwia proste akcje (np. zastrzeżenie karty),
odpowiada z dokumentów z podaniem źródła i przekazuje rozmowę konsultantowi.
Architektura — własny stos:

- bot-core (intencje, flowy, polityki) + Ragger (wiedza, osobne repo) + mock-bank;
  ElevenLabs tylko jako STT/TTS; rozmowa przyciskiem „Zadzwoń” w przeglądarce.
- Admin: zakładka **Debug** (ślad tury, czasy etapów), retencja RODO, threat model; użytkownicy: **Moje grupy** dokumentów i wybór grupy w rozmowie.

Dane klientów są wyłącznie fikcyjne. To pokazówka, nie produkt dla banku.

## Stan

**MVP (S0–S4) Done** na `main`, potem F1–F5, G1–G3 oraz fazy **I/J**
(#209–#220): budżet wiedzy, Debug, H1/H2, OPS RODO/threat, harness EVAL-03,
usunięcie dual-provider, docs/głos (MIG-08, barge-in, VA-10).

Po nich fazy **F1–F3** (#221–#254): granica z Raggerem (ADR 0002, jeden klient
`ragger_client.py`, obsługa awarii), wspólny słownik produktów (D-118), jakość
zapytań i odpowiedzi (TOiPA, progi H4 w D-120), testy e2e Playwright czatu,
dostępność UI (360 px, cele 44 px), tryb Gemini Live z opisem RODO, uvicorn
`--factory`. **Sentry usunięty** (D-119): awarie widać w lokalnym logu bez treści
rozmów ([observability](docs/observability.md)) i w zakładce Debug.

Zmiany z 2026-12-21: jedyny klasyfikator to Gemini, hybrydowy z `gemini-decision-1`
(D-121, D-122; Drex Max usunięty z bota), rozmowy zapisują się trwale w SQLite z retencją
30 dni (D-123), Debug pokazuje czasy etapów i `timeout:<etap>`, upload PDF (DOCX za flagą)
do grup, ustawienia głosu ElevenLabs z odsłuchem, grupy dokumentów użytkowników
z wyborem grupy w rozmowie (D-125; klucz Raggera ze scope `groups`, patrz
[instalacja](docs/installation.md)). Pin kontraktu Raggera: 2.1.0 (bez pól `drex*`, z `title` i datami dokumentów)
(D-126, #270). Roadmapa: [docs/roadmap.md](docs/roadmap.md).

Lokalnie UI proxy `/v1` → bot-core **`:8080`** (Ragger zwykle zajmuje `:8000`).

## Szybki start lokalny

Zainstaluj uv i Node.js 22.22.2 lub nowszy. Przygotuj konfigurację według
[instrukcji instalacji](docs/installation.md). W katalogu repozytorium:

```bash
cp .env.example .env   # uzupełnij klucze lokalnie; nie commituj `.env`
uv sync
uv run --package bot-core uvicorn bot_core.main:create_app --factory --host 127.0.0.1 --port 8080
uv run --package mock-bank uvicorn mock_bank.main:app --host 127.0.0.1 --port 8001
uv run python -m voice_gateway
cd ui && npm ci && npm run dev
```

Otwórz http://127.0.0.1:5173 i zaloguj się. Do rozmowy głosowej wybierz
**Zadzwoń** i zezwól na mikrofon. Konfigurację STT/TTS, tokenu serwisowego i
Raggera opisują [gateway](docs/voice-gateway.md) oraz
[lokalne demo wiedzy](docs/demo-ragger.md). Harness TOiPA:
[docs/eval/README.md](docs/eval/README.md).

Szczegóły: [instalacja](docs/installation.md), [użycie](docs/usage.md),
[API](docs/api-reference.md), [rozwój](docs/development.md) (lint, typy, testy, e2e).

## Dokumentacja

| Dokument | Zawartość |
|---|---|
| [docs/vision.md](docs/vision.md) | cel, kontekst, rejestr decyzji D-xx |
| [docs/adr/0001-granice-kontrakty-latencja.md](docs/adr/0001-granice-kontrakty-latencja.md) | granice serwisów, kontrakty, budżet latencji |
| [docs/architecture.md](docs/architecture.md) | architektura i diagramy (`docs/architecture/*.html`) |
| [docs/voice-gateway.md](docs/voice-gateway.md) | protokół WS, PCM, VAD, barge-in, VA-10 |
| [docs/roadmap.md](docs/roadmap.md) | przyrosty i fazy; tablica `docs/roadmap-kanban.html` |
| [docs/ops-rodo-retention.md](docs/ops-rodo-retention.md) · [docs/threat-model.md](docs/threat-model.md) · [docs/observability.md](docs/observability.md) | OPS-02 / OPS-01 / logi bez treści rozmów (D-119) |
| [docs/eval/README.md](docs/eval/README.md) | TOiPA G1–G3 + harness H4/EVAL-03, progi jakości (D-120) |
| [docs/testing-strategy.md](docs/testing-strategy.md) | mapa ryzyk i praktyka testów |
| [docs/open-questions.md](docs/open-questions.md) | pytania do właściciela |

Proces zmian: [AGENTS.md](AGENTS.md) (agent-toolkit).
