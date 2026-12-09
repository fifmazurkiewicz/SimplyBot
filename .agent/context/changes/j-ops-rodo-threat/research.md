# Research — j-ops-rodo-threat

## Magazyn danych (stan)

| Dane | Gdzie | Dziś |
|---|---|---|
| Transkrypt + tury (+ Debug na turze bota) | `ConversationStore` (RAM) | Limit 1000 rozmów FIFO; bez TTL |
| Nagranie audio | `Conversation.recording` | VA-08; bez TTL (D-72) |
| Eskalacje | `EscalationStore` | Limit 1000; kopia transcriptu |
| Flow state | `FlowStateStore` | TTL monotoniczny |
| Konta/sesje | SQLite | Osobna retencja sesji |
| Langfuse | zewnętrzny | Redakcja PII (D-83); retencja konta LF |
| Logi | stdout | Redakcja; brak magazynu PII |

## Istniejące zabezpieczenia (OPS-01)

- CORE-10 guardrails: injection, sekrety, inwestycje, out-of-scope (`test_guardrails.py`).
- R-07: injection w wypowiedzi / fragmencie wiedzy / podczas confirmation → brak commit.
- R-04/mock-bank: `not_owner`, prepare/commit, TTL confirmation.
- R-08: cudze `conversation_id` → 404.

## Luki

- Brak purge/export/delete admin RODO.
- Brak dokumentu STRIDE łączącego zagrożenia z testami.
- Social engineering „pracownik banku” opisany w roadmapie, ale bez osobnego testu OPS-01 w katalogu threat.

## Graft

Lokalny `graft build` (wiring); deep nie uruchamiany.
