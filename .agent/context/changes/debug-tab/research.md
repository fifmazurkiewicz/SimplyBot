# Research — debug-tab

## Existing

- `StoredTurn` + `ConversationStore` (pamięć procesu, limit 1000) — retencja jak rozmowy
- Admin API CORE-12: `GET /v1/admin/conversations[/{id}]`, `require_admin` → 403
- `redact_pii` / `redact_for_search` (D-83); `prompt_version` w tracing
- `ShadowClassifier` loguje porównanie LLM↔Drex, wynik nie wraca do Classification
- Ragger: `HttpKnowledgeClient.search` → `/v1/search`; surowa odpowiedź w `raw_response`
- mock-bank: `FlowEngine` → `BankClient.call_tool` (PromptSafeResult)
- UI: nav admin (Rozmowy/Użytkownicy/Dokumenty); `RaggerDebugPanel` w czacie

## Gaps

- Brak trwałego śladu tury poza Langfuse (opcjonalny, zewnętrzny) i `ragger_response` na turze
- Drex status niedostępny dla admin API bez stash na ShadowClassifier
- `pending_clarification` dopiero w #211 — snapshot przez `getattr`

## Decision input

Zapis lokalny na `StoredTurn.debug_trace`; endpoint `GET …/debug`; UI zakładka; D-105.
