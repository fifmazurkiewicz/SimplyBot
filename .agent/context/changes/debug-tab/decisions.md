# Decisions — debug-tab

| ID | Choice | Why |
|---|---|---|
| D-105 | Zakładka Debug + ślad tury w bot-core (admin-only) | Wymóg właściciela 2026-12-06; D-103/D-104 zajęte w #209/#211 |
| Loc | `StoredTurn.debug_trace` + `GET /v1/admin/conversations/{id}/debug` | Ta sama retencja co rozmowy; osobny kontrakt bez puchnięcia detalu CORE-12 |
| PII | `redact_pii` na tekstach + maskowanie kluczy sekretów w JSON | Zgodność D-83/D-93 |
| Dialog | Snapshot `product_id` / `pending_clarification` przez getattr | Czyta stan; nie zmienia logiki (#211) |
| Drex | `ShadowClassifier.last_comparison` (best-effort) | Bez wpływu na routing |
| Bank | Wrapper ContextVar wokół `BankClient` | Bez zmian FlowEngine |
