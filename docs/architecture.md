# Architektura SimplyBot

Źródło prawdy o granicach i kontraktach: [ADR 0001](adr/0001-granice-kontrakty-latencja.md).
Diagramy (edytowalne źródło `*.architecture.json` + zwalidowany HTML):

- [System: Track A i Track B](architecture/overview.html)
- [Track A — własny stos](architecture/track-a.html)
- [Track B — ElevenLabs Agents](architecture/track-b.html)
- [CORE-02 — klasyfikacja i odpowiedź](architecture/core-02-classification.html)
  ([edytowalne źródło](architecture/core-02-classification.json)); workflow
  zweryfikowany przez Archify, w tym browser-check. Bez osobnej oceny wizualnej.
- [CORE-14 — konta i dostęp do API](architecture/core-14-accounts.html)
  ([edytowalne źródło](architecture/core-14-accounts.json)); logowanie, sesja,
  CSRF, wymuszona zmiana hasła oraz kontrola właściciela i roli. Stałe kontrolki
  przeglądarki diagramu są angielskie. Walidacja, kontrola artefaktu i browser-check
  przeszły; bez osobnej oceny wizualnej.

## Komponenty (Track A)

| Komponent | Odpowiada za | Stan |
|---|---|---|
| UI SimplyBot (React + Vite, port 5173) | czat tekstowy, „Zadzwoń”, wybór persony i profilu | MIG-06 (S0: czat), reszta S2–S3 |
| voice gateway (`voice/gateway`, port 8002) | audio WebSocket, ElevenLabs STT/TTS, turn-taking, barge-in | S3 |
| **bot-core** (`services/bot-core`, port 8000) | intencje, trasy `knowledge` / `action` / `meta` / `escalation`, flowy, potwierdzenia, odpowiedzi z cytatem | **S1: klasyfikator LLM, D-90, kontrakt tury, fake wiedzy; wykonanie flow w CORE-05/06** |
| mock-bank (`services/mock-bank`, port 8001) | fikcyjne persony i akcje przez narzędzia `prepare` / `commit`, `audit_log` | S1 (teraz `/health`) |
| Ragger (osobne repo) | fragmenty z dokumentów z cytatami (`/search`, grupa „simplybot”) | S4: `HttpKnowledgeClient` na `main` (`BOT_CORE_KNOWLEDGE_CLIENT=http`); domyślnie `FakeKnowledgeClient` (D-85) |
| OpenRouter, Langfuse | LLM (S1), trace'y (S2, EVAL-04: `bot_core/tracing.py`, redakcja w `redaction.py`) | Langfuse Cloud: wysyłka w tle, wyłączony bez kluczy |
| Sentry (bot-core, mock-bank) | błędy techniczne bez treści rozmów (SH-09, `docs/monitoring.md`) | wycofany z zakresu; kod do usunięcia osobną zmianą |

## Przebieg tury (CORE-02, S1)

```
UI / CLI ──POST /v1/conversations/{id}/turns──► bot-core
   klasyfikacja (OpenRouter, Gemini 3.8 Flash, structured function tool)
     ├─ wiele intencji / confidence < 0.75 → pytanie lokalne, bez wiedzy i akcji
     ├─ meta (powitanie, podziękowanie, pożegnanie) → zdanie z szablonu, bez wiedzy (D-84)
     ├─ action / escalation → komunikat przejściowy, bez wiedzy i wykonania (do CORE-05/06)
     └─ knowledge → bezpieczny search_query → KnowledgeClient.search (fake w MVP)
           ├─ fragmenty → zdanie + „Źródło: …” + cytaty w `final`
           ├─ brak dowodów → „nie mam tej informacji” + propozycja konsultanta
           └─ timeout / błąd → przeprosiny
   filler po 0,7 s obejmuje klasyfikację i wiedzę; błąd klasyfikacji nie odpytuje wiedzy
   ◄── SSE: [filler] · sentence… · final
```

Docelowa trasa `action` (CORE-05/06): LLM wybiera odczyt lub `prepare`; `commit` woła
wyłącznie maszyna stanów bot-core po „tak” w kolejnej turze (ADR 0001 §4).
Trasa `escalation` (S2): koniec rozmowy i wpis w podglądzie rozmów (D-46).

## Zasady

- Decyzje biznesowe tylko w bot-core; gateway bez logiki; Ragger bez kontekstu
  rozmowy; mock-bank bez dialogu (D-77).
- Bot nigdy nie pyta o PIN, hasło, CVV ani pełny numer karty (D-05).
- LLM widzi tylko zamaskowane wyniki narzędzi z bieżącej tury (D-71).
- Bez celu latencji w MVP — mierzymy etapy; timeouty w ADR 0001 §5 (D-35, D-81).
