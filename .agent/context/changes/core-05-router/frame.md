# Frame — core-05-router (CORE-05)

## Observed problem

bot-core klasyfikuje turę (`Classification.route`) i ma silnik flow
(`start_flow` / `continue_flow`), ale brakuje produkcyjnego routera, który
kieruje trasę `action` → flow, `knowledge` → KnowledgeClient, `escalation` →
bezpieczna odpowiedź. `start_flow` nie jest wołany z ścieżki tury (IND-REV-02
CORE-06).

## Affected

- Użytkownik czatu S1: zastrzeżenie karty, pytania o opłaty, eskalacja.
- `bot_core` (nowy moduł routera + `turns.py` / `responder.py`).
- Zamknięcie IND-REV-02 CORE-06 przez wpięcie `start_flow`.

## Constraints

- Worktree `.worktrees/cursor`, branch `feat/s1-persona-flow`.
- Nie edytować `classifier.py` (równoległy CORE-02 na innym branchu).
- Tylko istniejące pola: `intent`, `route`, `search_query`.
- Aktywny flow ma pierwszeństwo przed nową klasyfikacją (D-04, D-84).
- Graft niedostępny → `rg` + docs.
- Spec/plan: zaakceptowane przez koordynatora.

## Success criteria

1. `route=action` → `start_flow(intent)` (np. `card_lost_stolen`).
2. Aktywny flow → `continue_flow` bez nowej klasyfikacji / bez Raggera.
3. `route=knowledge` → FakeKnowledgeClient + cytat (R-05).
4. `route=escalation` → bezpieczna odpowiedź, koniec rozmowy, bez search.
5. Testy behawioralne czterech scenariuszy tury.

## Assumptions

- StubClassifier nadal nie zwraca `action`/`escalation`; produkcyjna ścieżka
  jest gotowa, testy wstrzykują klasyfikator-double.
- Pełna eskalacja do dashboardu (CORE-09) poza zakresem — tu tylko odpowiedź
  i `escalation_reason` w `final`.
