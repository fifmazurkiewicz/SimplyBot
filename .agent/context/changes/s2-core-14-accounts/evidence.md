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

## Regresje integracji

| Test | Regresja / źródło | Zmiana powodująca błąd |
|---|---|---|
| test_forged_forwarded_ips_do_not_bypass_peer_login_limit | Nieufny forwarded header; plan CORE-14/spec §5/R-08 | cofnięcie: ASGI peer zamiast raw XFF |
| test_temporary_password_allows_only_replacement_or_logout; PasswordGate.test.tsx | Hasło tymczasowe omija wymuszenie zmiany; plan CORE-14/spec §5/R-08 | cofnięcie: API gate oraz istniejący ekran hasła po login i restore |
| test_malformed_credentials_are_not_reflected_in_validation_errors | Walidacja odbija sekret; plan CORE-14/spec §5/R-08 | cofnięcie: Odpowiedź walidacji bez input/context |
| test_parallel_login_failures_preserve_lockout_counter | Równoczesne próby gubią licznik i kasują lockout; plan CORE-14/spec §5/R-08 | cofnięcie: BEGIN IMMEDIATE i zachowanie aktywnej blokady |
| test_password_rehash_preserves_required_change_flag | Rehash zmienia flagę wymuszenia; plan CORE-14/spec §5/R-08 | cofnięcie: SQL zachowuje flagę bez explicit clear |
| test_user_cannot_read_or_append_foreign_conversation | Test IDOR z osobnymi aplikacjami; plan CORE-14/spec §5/R-08 | cofnięcie: Dwa zalogowane TestClients tego samego app |

Testy API bezpieczeństwa: 10 passed po fixach. UI gate: 2 RED → GREEN; całość UI26/lint/types/build pass. Testy same-app ownership są rzeczywistym testem dostępu. Brak połączeń z prawdziwymi dostawcami.
