# Research — core-05-router

## Verified repo facts

| Fact | Source |
|---|---|
| `Classification`: `intent`, `route`, `search_query`; `Route` = action\|knowledge\|meta\|escalation | `classifier.py` |
| `StubClassifier` → tylko `meta` lub `knowledge` | `classifier.py` |
| `run_turn` kontynuuje aktywny flow; komentarz: start robi router | `turns.py` |
| `FlowEngine.start_flow` / `continue_flow` działają; FLOWS_BY_INTENT = card_lost_stolen | `flows/engine.py`, `definitions.py` |
| Knowledge tylko na trasie knowledge (D-84); FakeKnowledgeClient | ADR 0001 §3, `knowledge.py` |
| `final` SSE ma `escalation_reason` (dziś zawsze null) | `routers/conversations.py`, ADR §2 |
| CORE-06 IND-REV-02: brak wywołującego `start_flow` → CORE-05 | `core-06-state-machine/reviews/review-decisions.md` |
| Graft niedostępny | AGENTS.md fallback → `rg` |

## External / product

- D-04: transakcyjne → flow; Ragger tylko wiedza.
- D-84: meta i escalation bez Raggera.
- CORE-02 (równolegle): addytywne pola — nie edytować tu.

## Unknowns (out of scope)

- Pełny log eskalacji w dashboardzie → CORE-09.
- LLM consent / multi-intent list → CORE-02.
