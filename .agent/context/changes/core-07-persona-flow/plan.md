# Plan — core-07-persona-flow (CORE-07)

> **For agentic workers:** Native execution w tej sesji (właściciel zlecił plan → implementacja → testy → review).

**Goal:** Persona „dzwonię jako” w bot-core: domyślna od razu, lista dla UI, klient mock-banku z `X-Persona-Id`, maskowanie wyników przed promptem bez PIN/hasła/CVV.

**Architecture:** `persona/` (katalog + maskowanie) i `bank_client/` (HTTP `/v1/tools/*`) jako osobne moduły; styku z istniejącym API tylko przy tworzeniu rozmowy i `GET /v1/personas`. Bez zmian klasyfikatora i `turns.py`.

**Tech Stack:** FastAPI, pydantic-settings, httpx, pytest, mock-bank (integracja ASGI).

**Spec:** `docs/roadmap.md` CORE-07; D-05, D-66, D-71; ADR 0001 §4–§5; MB-01 seed.

## Global Constraints

- Worktree: `/Users/Filip/dev/SimplyBot/.worktrees/cursor`, branch `feat/s1-persona-flow`.
- Nie ruszać `classifier.py`, `turns.py`, logiki routera tur poza create conversation.
- Nie merge do main; push tylko na swój branch.
- Test depth: R-06 podstawy (wysoki/wysokie) → behawioralne maskowanie; R-04 nagłówek persony.

## Review Focus

1. Pełny PAN w wyniku narzędzia wraca do promptu → test maskowania PAN.
2. Pola `pin`/`password`/`cvv` w JSON narzędzia → usunięte z tekstu promptu.
3. Brak `persona_id` przy create → domyślna, nie `null`.
4. Wywołanie narzędzia bez `X-Persona-Id` → nie przechodzi (klient zawsze ustawia).
5. Nieznana persona przy create → 422.

## Scenariusze ryzyka zmiany

| Scenariusz | Wpływ | Prawd. | Test |
|---|---|---|---|
| Prompt zawiera PIN/CVV/hasło z wyniku narzędzia | wysoki | średnie | T-mask-secrets |
| Pełny numer karty/konta w prompcie | wysoki | średnie | T-mask-pan-iban |
| Rozmowa bez persony / zła persona | średni | średnie | T-default, T-unknown |
| Klient nie wysyła X-Persona-Id | wysoki | niskie | T-headers + integracja list_cards |
| **Nadużycie:** persona obcej osoby w wyniku (cudze last4 w prompcie przez brak izolacji nagłówka) | wysoki | średnie | T-integration persona A ≠ karty B |

## Tasks

### Task 1: Katalog person + GET /v1/personas + default przy create

**Files:** `persona/catalog.py`, `fixtures/personas.json`, `routers/personas.py`, `routers/conversations.py`, `conversations` create path, docs api.

### Task 2: Maskowanie wyników narzędzi

**Files:** `persona/masking.py` + testy behawioralne.

### Task 3: Bank client HTTP

**Files:** `bank_client/client.py`, config Settings, `main.py` wiring, httpx dep, testy nagłówków + ASGI↔mock-bank `list_cards`.

### Task 4: Docs, roadmap, evidence, review

Roadmap CORE-07 → Done/In progress; `.env.example`; `api-reference.md`; kanban; implementation-review.
