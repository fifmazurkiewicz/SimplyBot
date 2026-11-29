# Decisions — s2-core-09-escalation

| ID | Decyzja | Rationale |
|---|---|---|
| D1 | Fraud (`fraud_report`, `suspicious_transaction`) → natychmiastowa eskalacja bez narzędzi bankowych | Testy CORE-09; A-26/`protective_lock` dopiero w MB-02. D-87 pełne atomowe blokady później. |
| D2 | Złość = intent `caller_anger` (katalog P0) lub `route=escalation` (np. `human_agent`) | Etykieta w `docs/intents.md`; emisja LLM = CORE-02 (codex); `classifier.py` / Protocol bez zmian (`intent: str`). |
| D3 | Licznik `misunderstanding_count` w `Conversation`; `unclear` → max 2 dopytania, potem eskalacja | SC-05; reset tylko na ścieżce classify (nie-unclear); tury aktywnego flow **nie** ruszają licznika. |
| D4 | Twarde sygnały eskalacji wygrywają z aktywnym flow (clear store, brak commit) | Wymaganie testowe CORE-09 + ADR §4. |
| D5 | Magazyn in-memory `EscalationStore` + `GET /v1/escalations` (local/test, bez auth) | D-83; auth przed prod = CORE-14; UI = CORE-12. |
| D6 | Redakcja transkryptu przez `redact_for_search` (+ alias); imiona/adresy poza zakresem | Bez NER; PAN/NRB/IBAN/PIN/PESEL; CORE-10 na tożsamość. |
| D7 | Brak confidence → `caller_anger` zawsze kończy; ostra fraza z inną intencją nie eskaluje | Brak pola w `Classification`; próg = re-eval przy CORE-02; bez deeskalacji w S2. |
| D8 | `conversation.ended` monotoniczne; `escalate` idempotentne pod lockiem | REV-01 independent: wyścig knowledge vs fraud. |
| D9 | Peek classify przy flow: fail-open (awaria → kontynuuj flow) | REV-07; koszt LLM przy CORE-02 do ponownej oceny. |
| D10 | Jedyna ścieżka zapisu zgłoszenia = `escalate()` | REV-06: usunięty martwy `create` z `turns` po `dispatch`. |

**Zaakceptowane przez koordynatora** (2026-11-29; poprawki independent-review również).
