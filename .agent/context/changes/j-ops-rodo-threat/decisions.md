# Decisions — j-ops-rodo-threat

| ID | Decyzja | Rationale |
|---|---|---|
| L-1 | Retencja w `ConversationStore`/`EscalationStore` + ustawienia `BOT_CORE_RETENTION_*` | Magazyn już w RAM; bez SQLite w OPS-02 |
| L-2 | Domyślnie 90 dni transkrypt/Debug/eskalacja, 30 dni nagranie; `0` = wyłącz TTL | Propozycja z Q-39 (rekomendowana) vs historyczne D-72; właściciel potwierdza w Q-56 → D-107 |
| L-3 | Purge przy list/get/create admin oraz `POST /v1/admin/retention/purge` | Lazy + jawny endpoint |
| L-4 | Eksport `GET /v1/admin/accounts/{id}/data-export` tylko rozmów `owner_account_id` | RODO subject access; bez cudzych danych |
| L-5 | `DELETE` rozmowy kasuje eskalację + flow state + nagranie | Kaskada |
| L-6 | Threat model w `docs/threat-model.md`; ≥3 nowe testy abuse (OPS-01) | Nie duplikować całej siatki CORE-10 — domknąć luki STRIDE |
| L-7 | CORE-17 / MCP bez zmian; bez wzmianek dual-provider w docs OPS | Faza J / decyzja właściciela |
