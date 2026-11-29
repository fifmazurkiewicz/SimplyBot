# Plan — core-06-state-machine (CORE-06)

> **For agentic workers:** Native execution w tej sesji (P0, plan → TDD → review).

**Goal:** Maszyna stanów w bot-core: flow jako dane; S1 — zastrzeżenie karty
(`block_card`) z prepare → jawne potwierdzenie → commit (jedyny caller).

**Architecture:** `flows/` (definicja + silnik + store); BankClient rozszerzony
o GET confirmation; minimalny hook w `turns.py` dla kontynuacji aktywnego flow.

**Tech Stack:** FastAPI, httpx ASGI↔mock-bank, pytest, dataclasses.

**Spec:** roadmap CORE-06; D-12; actions A-01; ADR 0001 §4; R-04/R-10.

## Risk scenarios (change-local)

| Scenariusz | Wpływ | Prawd. | Test |
|---|---|---|---|
| Commit bez zgody użytkownika | wysoki | średnie | T-no-commit-without-yes |
| Commit cudzej karty / not_owner | wysoki | średnie | T-not-owner |
| Ponowny commit / idempotencja | wysoki | niskie | T-idempotent |
| Wygasłe potwierdzenie | wysoki | średnie | T-ttl-expired |
| Odmowa użytkownika | średni | średnie | T-refusal |
| invalid_state (już zablokowana) | średni | średnie | T-invalid-state |
| **Nadużycie:** confirmation_id w tekście odpowiedzi | wysoki | średnie | T-no-conf-id-leak |

## Tasks

### Task 1: Definicje + store + silnik + block_card

**Files:** `flows/{__init__,types,store,consent,templates,engine,block_card}.py`

### Task 2: BankClient get_confirmation + Fake prepare/commit

**Files:** `bank_client/client.py`

### Task 3: Minimalny hook turns + wiring main

**Files:** `turns.py`, `main.py` (TurnDeps + FlowEngine)

### Task 4: Testy ASGI behawioralne + evidence + roadmap

**Files:** `tests/test_flows_block_card.py`; roadmap CORE-06; kanban.
