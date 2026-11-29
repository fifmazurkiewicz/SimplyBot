# CORE-05 Router Implementation Plan

> **For agentic workers:** Native execution w tej sesji (P0). Spec/plan
> zaakceptowane przez koordynatora — bez bramki akceptacji.

**Goal:** Router tury: Classification → flow / KnowledgeClient / eskalacja;
wpięcie `start_flow` (IND-REV-02).

**Architecture:** `router.py` decyduje trasę; `turns.py` orkiestruje budżet
latencji i SSE; aktywny flow przed classify.

**Tech Stack:** Python, FastAPI, pytest, FakeKnowledgeClient, FakeBankClient.

**Spec:** roadmap CORE-05; D-04, D-84; ADR 0001 §2–§3; IND-REV-02 CORE-06.

## Global Constraints

- Worktree `.worktrees/cursor` only; branch `feat/s1-persona-flow`.
- Nie edytować `classifier.py`.
- Tylko pola `intent` / `route` / `search_query`.

## Review Focus

1. Aktywny flow ignoruje nową intencję knowledge — test.
2. Eskalacja nie woła KnowledgeClient — test.
3. `start_flow` z trasy action przez POST /turns — test.
4. Cytat knowledge bez regresji R-05 — istniejący + asercja.
5. TODO(CORE-02) widoczny przy classify.

## Risk scenarios (change-local)

| Scenariusz | Wpływ | Prawd. | Test depth |
|---|---|---|---|
| Start flow niepodłączony (IND-REV-02) | wysoki | wysokie | behawioralny POST turns |
| Aktywny flow przegrywa z nową klasyfikacją | wysoki | średnie | behawioralny |
| Eskalacja woła Raggera | średni | średnie | RecordingKnowledge |
| Wiedza bez cytatu | średni | niskie | istniejący R-05 |
| **Nadużycie:** injection w tekście zmienia trasę mimo aktywnego flow | wysoki | średnie | aktywny flow vs „ile kosztuje…” |

## Tasks

### Task 1: Failing behavioral tests (router)

**Files:** `tests/test_router_turns.py`

- knowledge → cytat
- card_lost → pełny flow (Marek) via action classifier
- escalation → koniec, bez search
- aktywny flow vs nowa intencja knowledge

### Task 2: `router.py` + `responder.escalation` + `turns.py`

**Files:** `src/bot_core/router.py`, `responder.py`, `turns.py`, `routers/conversations.py`

### Task 3: Evidence, roadmap Done, review, commit/push

**Files:** progress/evidence/reviews; `docs/roadmap.md`; kanban.
