# Decisions — core-05-router

| ID | Decision | Rationale |
|---|---|---|
| C05-D1 | Moduł `bot_core/router.py` (dialog), osobny od `routers/` (HTTP) | Jasna granica; CORE-05 = decyzja trasy |
| C05-D2 | Kolejność: `continue_flow` → classify → dispatch(`route`) | Aktywny flow > nowa intencja |
| C05-D3 | `action` → `start_flow(intent)`; brak engine → technical_problem | Zamyka IND-REV-02 |
| C05-D4 | `escalation` → szablon + `end_conversation` + `escalation_reason=intent` | D-84; bez Raggera; CORE-09 później |
| C05-D5 | Nie ruszać `classifier.py`; TODO(CORE-02) na addytywne pola | Równoległy branch Codex |
| C05-D6 | Testy z double klasyfikatora (action/escalation) | Stub nie zwraca tych tras |

Zaakceptowane przez koordynatora (upoważnienie właściciela).
