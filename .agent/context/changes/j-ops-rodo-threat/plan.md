# Plan — OPS-02 + OPS-01

**Goal:** Retencja/RODO (purge, eksport, usunięcie) + threat model STRIDE z testami abuse.

**Architecture:** TTL i eksport w bot-core na istniejącym magazynie RAM; dokumentacja ops; testy API/unit bez płatnych LLM.

## Tasks

1. **Retention core** — `retention.py`, metody store, settings, purge na ścieżkach admin/create.
2. **Admin RODO API** — delete, export, purge endpoint; api-reference + `.env.example`.
3. **Docs OPS-02** — `docs/ops-rodo-retention.md`, Q-56, D-107, roadmap In progress→Done.
4. **OPS-01** — `docs/threat-model.md` + ≥3 abuse tests.
5. **Verify** — pytest fokus; implementation-review; PR.

## Risks (testing-strategy)

| Scenariusz | Wpływ | Prawd. | Głębokość |
|---|---|---|---|
| Wygasła rozmowa nadal widoczna | wysoki (RODO) | średnie | test purge |
| Eksport zawiera cudze rozmowy | wysoki | niskie | test izolacji |
| Usunięcie zostawia eskalację/nagranie | średni | średnie | test kaskady |
| Abuse: vishing / poison doc / commit bez zgody | wysoki | średnie | ≥3 testy |
