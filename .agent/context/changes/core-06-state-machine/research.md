# Research — core-06-state-machine

## Sources

- `docs/roadmap.md` CORE-06; `docs/vision.md` D-12; `docs/actions.md` A-01;
  ADR 0001 §4; `docs/testing-strategy.md` R-04, R-10; `docs/intents.md`
  `card_lost_stolen`.
- Istniejące: `bank_client/client.py` (HttpBankClient + Fake), MB-01
  `block_card`/`list_cards`/`confirmations`, CORE-07 persona/masking.
- Graft: niedostępny (`Permission denied`).

## Facts

| Fakt | Dowód |
|---|---|
| `commit` tylko z maszyny stanów | ADR 0001 §4 |
| TTL confirmation 5 min (propozycja) | ADR 0001 §4; mock-bank `confirmation_ttl_s=300` |
| Idempotentny ponowny commit | MB-01 `test_block_card_commit_is_idempotent` |
| Błędy: not_owner, invalid_state, confirmation_expired | mock-bank `block_card.py` |
| BankClient ma tylko POST call_tool | CORE-07; GET confirmation trzeba dodać |
| turns.py nie zna akcji | S0 knowledge/meta only |

## Options

1. **Własny silnik + flow jako dane (dict/dataclass)** — zgodne z D-12, bez
   LangGraph; wystarczy na S1.
2. LangGraph — odrzucone (D-12, Q-04).
3. Logika tylko w turns bez osobnego modułu — łamie „flow jako dane”.

## Gaps

- Detektor zgody bez LLM (S1) — proste słowniki PL.
- Timeout commit + GET confirmation (R-10) — w zakresie podstawowym.
