# Implementation review — h2-turn-stability

Reviewed by: niezależny agent (subagent, świeży kontekst; bez edycji kodu produktu).
Base / scope: worktree `.worktrees/cursor`, branch `feat/h2-turn-stability` (baza z merged `feat/debug-tab` + poprawki H2) vs intencja `origin/main`.
Graft MCP wskazywał nieaktualne symbole względem worktree — weryfikacja przez bezpośredni odczyt plików i testów w worktree.
Testy nie były ponownie uruchamiane w tej sesji (ograniczenie środowiska); przyjęto dowody autora.

## Outcome

**Approve** — kryteria akceptacji H2 (1–4) są spełnione w kodzie i pokryciu testowym wskazanym przez autora. Brak findings non-informational → brak `review-decisions.md`.

Roadmapowy smoke F4-REV-02 (płatny) **nie** jest jeszcze dowodem zamknięcia H2 jako Done — to jawna luka weryfikacji, nie blocker samego diffu względem AC 1–4.

## Kryteria H2

| # | Kryterium | Werdykt | Dowód |
|---|---|---|---|
| 1 | Redakcja logów: nie `args=None`; redakcja sformatowanej wiadomości; `uvicorn.access` rozpakowywalny; regresja | **Met** | `logging_redaction.py`: non-access → `getMessage()` + `args=()`; access → `_redact_args` z zachowaniem krotki; failure path też `()`. Testy `test_percent_format_args_are_not_nulled_after_redaction`, `test_uvicorn_access_args_tuple_stays_unpackable` (+ PII / traceback). |
| 2 | `turn failed` + bezpieczny reason; Debug `technical:<code>`; UI z `(code)` | **Met** | `_turn_failure_reason` + `logger.warning(..., failure_reason=..., exc_info=True)`; `technical_problem(reason=…)`; `outcome_reason` → `technical:…`; zdanie UI z kodem. Testy ValueError (UI + Debug outcome) i timeout (UI + `failure_reason`); flow_continue sprawdza `(flow_continue)` w UI. |
| 3 | Final `knowledge_answer` autorytatywny dla kwot (UI + testy) | **Met** | `botTextFromFinalAnswer` + użycie w `App.tsx` przy `final`; `finalAnswerText.test.ts`; backend `test_final_knowledge_answer_frame_is_authoritative_for_amounts`. |
| 4 | Rozmowy → Debug dla tur bota | **Met** | `onOpenDebugTurn` w `ConversationsView` / `App` / `DebugView` (`initialConversationId` + `focusTurnIndex`); Vitest „z detalu Rozmowy otwiera turę w zakładce Debug”. |
| Scope | Bez Track B / CORE-17 / MCP | **Met (w zakresie H2)** | Dotknięte ścieżki: bot-core turn/log/answer/debug + UI final/Conversations/Debug. Brak zmian ontologii produktów ani MCP w przeglądanych plikach H2. |

## Plan coverage

Plan (log redaction, turn failure reason, final answer, Conversations→Debug) jest zaimplementowany. `progress.md` nadal ma odhaczone checkboxy mimo istniejącej implementacji — dryf procesu (info), nie wada behawioralna. Roadmap H2 = In progress — spójne ze smoke jeszcze nieodpalonym.

## Findings

### Informational

1. **`_emit` / `record_bot` na ścieżce aktywnego flow nie przekazują `knowledge_answer`** (`turns.py`). Przy `technical_problem` z flow (`flow_continue` / start) UI i Debug outcome i tak mają kod (zdania + `_finish_debug` czyta reply przed emisją), ale final SSE i zapisany transcript nie dostają `failure_reason` — niesymetria względem ścieżki `except` w `run_turn`. Rekomendacja przed Done: dołożyć `knowledge_answer` do `_emit` i `record_bot` + asercja w teście flow.

2. **`failure_reason` przy `turn failed` jest w `extra=`, nie w treści `msg`.** Typ wyjątku jest w zredagowanym stacku; grepowanie samego napisu „turn failed” nie pokaże kodu bez formattera `extra`. Opcjonalnie: `turn failed reason=%s`.

3. **Brak testu App, że przy rozjeździe stream vs `knowledge_answer.sentences` dymek nadpisuje kwotę.** Helper jest przetestowany; wiring w `App.tsx` jest prosty. Luka regresji UI-end-to-end jest niska.

4. **Ścieżka timeout:** assert UI + `failure_answer`, bez assertu Debug `technical:timeout` (ValueError ma pełny łańcuch).

5. **Live paid smoke F4-REV-02** — nieodpalony przez autora; wymagany do zamknięcia H2 w roadmapie, poza AC 1–4 tej recenzji.

6. **`progress.md` nieodświeżony** względem stanu implementacji.

## Security / privacy

- Redakcja PII na sformatowanym logu i `exc_text` / `stack_info`; brak `args=None`.
- Kody awarii to sanitized type/name (`alnum` + `_`/`-`), bez `str(exc)`.
- `capture_technical_error("turn", exc)` bez zmiany kontraktu monitoringu w tym przeglądzie.
- Link Rozmowy→Debug tylko przy admin wiring (`onOpenDebugTurn`).

## Convention alignment

- Keyword-only `technical_problem(*, reason=…)`; `RoutedReply.knowledge_answer` przy awariach flow.
- UI: wspólny helper indeksu tur; Debug focus przez props.
- Track B / CORE-17 / MCP poza zakresem — bez regresji w przeglądanych plikach.

## Test evidence (autor; nie re-run w tej sesji)

| Check | Result |
|---|---|
| pytest log_redaction + turn failure + answer amount | PASS (autor) |
| vitest finalAnswerText + ConversationsView + DebugView | PASS (autor) |
| ruff/mypy (touched bot-core) | PASS (autor) |
| biome format | PASS (autor) |
| Live paid smoke | **NOT RUN** |

## Verdict

**Approve** względem AC H2 1–4. Przed oznaczeniem H2 Done: odświeżyć `progress.md`, rozważyć plumbing `knowledge_answer` na `_emit`/flow `record_bot`, odpalić smoke F4-REV-02.
