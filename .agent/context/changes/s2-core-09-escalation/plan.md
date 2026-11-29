# Plan — s2-core-09-escalation (CORE-09)

> **For agentic workers:** Native execution; **zaakceptowane przez koordynatora**.

**Goal:** Eskalacja w bot-core: fraud / złość / 2× unclear → koniec + zapis zgłoszenia + GET.

**Architecture:** Polityka sygnałów w `escalation/`; zapis `EscalationStore`; hook w `turns`/`router` (twarde sygnały > aktywny flow); transkrypt w `Conversation` z redakcją PII.

**Tech Stack:** FastAPI, pytest, dataclasses (jak CORE-05/06).

**Spec:** roadmap CORE-09; D-46; intents (fraud, human_agent, unclear); SC-04/05; ADR 0001.

## Risk scenarios

| Scenariusz | Wpływ | Prawd. | Test |
|---|---|---|---|
| Fraud uruchamia akcję bankową zamiast eskalacji | wysoki | średnie | T-fraud-no-bank |
| 2× unclear nie eskaluje / pętla | średni | wysokie | T-unclear-2x |
| Eskalacja robi commit aktywnego flow | wysoki | średnie | T-interrupt-no-commit |
| PII w zgłoszeniu | średni | średnie | T-transcript-redacted |
| **Nadużycie:** odczyt zgłoszeń bez ograniczenia env | wysoki | niskie | T-get-escalations-dev |

## Tasks

### Task 1: Magazyn + redakcja + GET
**Files:** `escalation/{__init__,store,policy}.py`, `conversations.py`, `routers/escalations.py`, `main.py`

### Task 2: Hook tur (sygnały, licznik, interrupt flow)
**Files:** `turns.py`, `router.py`, `responder.py`

### Task 3: Testy behawioralne + roadmap + review
**Files:** `tests/test_escalation.py`; `docs/roadmap.md`; evidence

## Verification
`uv run pytest services/bot-core/tests/test_escalation.py services/bot-core/tests/test_router_turns.py -q`
`uv run ruff check services/bot-core && uv run ruff format --check services/bot-core`
`uv run mypy services/bot-core/src`
