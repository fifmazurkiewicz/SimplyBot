# Progress — sh-09-sentry

- **Status:** done (po CI)
- **Branch:** `feat/s2-sentry` (z `origin/feat/s1-persona-flow`)

| When | What |
|---|---|
| 2026-11-29 | Frame/plan; zaakceptowane przez koordynatora. Graft MCP niedostępny (connection closed) → `rg`. |
| 2026-11-29 | Implementacja: `monitoring.py` ×2, ustawienia DSN/release, `main.py` ×2, capture w `turns.py` i `bank_client`. |
| 2026-11-29 | Testy: 6 (bot-core) + 2 (mock-bank); celowe wyłączenie `_scrub` → 2 testy PII padają (zweryfikowane). |
| 2026-11-29 | Docs: `docs/monitoring.md`, `.env.example`, installation, architecture, roadmap SH-09 Done + kanban. |
| 2026-11-29 | Lokalnie: ruff, format, mypy strict, pytest 159 zielone. Implementation-review: druga runda własna. |

Brak prawdziwych wysyłek do Sentry: wszystkie testy na przechwyconym transporcie.
