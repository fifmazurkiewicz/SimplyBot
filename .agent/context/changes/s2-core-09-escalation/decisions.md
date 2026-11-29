# Decisions — s2-core-09-escalation

| ID | Decyzja | Rationale |
|---|---|---|
| D1 | Fraud (`fraud_report`, `suspicious_transaction`) → natychmiastowa eskalacja bez narzędzi bankowych | Testy CORE-09; A-26/protective_lock = MB-02 (jeszcze Planned). D-87 pełne atomowe blokady później. |
| D2 | Złość = intent `caller_anger` lub `route=escalation` (np. `human_agent`) | Brak osobnej klasy w katalogu P0; sygnał z klasyfikatora (CORE-02), bez heurystyk w tekście. |
| D3 | Licznik `misunderstanding_count` w `Conversation`; `unclear` → max 2 dopytania, potem eskalacja | SC-05, intents.md; reset przy zrozumiałej intencji. |
| D4 | Twarde sygnały eskalacji wygrywają z aktywnym flow (clear store, brak commit) | Wymaganie testowe CORE-09 + ADR §4. |
| D5 | Magazyn in-memory `EscalationStore` + `GET /v1/escalations` (local/test) | Jak ConversationStore / mock-bank audit; CORE-12 UI później. |
| D6 | Redakcja transkryptu przez istniejące `redact_for_search` (+ alias) | Bez nowego silnika PII; classifier.py nietknięty. |

**Zaakceptowane przez koordynatora** (2026-11-29).
