# Evidence — s2-core-14-accounts

## Testy

| Test | Zachowanie | Regresja |
|---|---|---|
| `test_user_cannot_read_or_append_foreign_conversation` | IDOR → 404 | brak owner check |
| `test_user_cannot_list_escalations` | user → 403 | brak require_admin |
| `test_admin_can_list_escalations` | admin → 200 | |
| `test_login_lockout_after_max_failures` | 429 + Retry-After | wyłączony limiter |
| `test_password_never_appears_in_logs` | brak haseł w caplog | logowanie body |
| `test_mutation_without_csrf_is_rejected` | 403 bez CSRF | |
| `test_admin_creates_user_and_user_can_login` | admin create + login | |
| `test_change_own_password` | zmiana hasła | |
| `test_production_starts_with_bootstrap_hash` | bootstrap env | |

Lokalnie (2026-11-29):
- `uv run pytest services/bot-core/tests -q` → 139 passed
- `uv run ruff check/format` + `mypy services/bot-core/src` → OK
- `cd ui && npm test && npm run lint && npm run typecheck` → OK

## Graft
Niedostępny (`Permission denied` na npx graft) — orientacja przez `rg` + docs.
