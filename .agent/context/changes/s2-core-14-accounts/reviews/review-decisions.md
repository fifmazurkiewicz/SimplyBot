# Integration review decisions — CORE-14

## REV-I01 — Nieufny forwarded header
- Finding: implementation-review-integration.md
- Severity: high
- Impact: security/privacy/correctness
- Decision: Fix now
- Owner: agent integrujący w zakresie zleconego merge
- Rationale: ASGI peer zamiast raw XFF
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md — test_forged_forwarded_ips_do_not_bypass_peer_login_limit

## REV-I02 — Hasło tymczasowe omija wymuszenie zmiany
- Finding: implementation-review-integration.md
- Severity: high
- Impact: security/privacy/correctness
- Decision: Fix now
- Owner: agent integrujący w zakresie zleconego merge
- Rationale: API gate oraz istniejący ekran hasła po login i restore
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md — test_temporary_password_allows_only_replacement_or_logout; PasswordGate.test.tsx

## REV-I03 — Walidacja odbija sekret
- Finding: implementation-review-integration.md
- Severity: high
- Impact: security/privacy/correctness
- Decision: Fix now
- Owner: agent integrujący w zakresie zleconego merge
- Rationale: Odpowiedź walidacji bez input/context
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md — test_malformed_credentials_are_not_reflected_in_validation_errors

## REV-I04 — Równoczesne próby gubią licznik i kasują lockout
- Finding: implementation-review-integration.md
- Severity: high
- Impact: security/privacy/correctness
- Decision: Fix now
- Owner: agent integrujący w zakresie zleconego merge
- Rationale: BEGIN IMMEDIATE i zachowanie aktywnej blokady
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md — test_parallel_login_failures_preserve_lockout_counter

## REV-I05 — Rehash zmienia flagę wymuszenia
- Finding: implementation-review-integration.md
- Severity: medium
- Impact: security/privacy/correctness
- Decision: Fix now
- Owner: agent integrujący w zakresie zleconego merge
- Rationale: SQL zachowuje flagę bez explicit clear
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md — test_password_rehash_preserves_required_change_flag

## REV-I06 — Test IDOR z osobnymi aplikacjami
- Finding: implementation-review-integration.md
- Severity: high
- Impact: security/privacy/correctness
- Decision: Fix now
- Owner: agent integrujący w zakresie zleconego merge
- Rationale: Dwa zalogowane TestClients tego samego app
- Status: verified
- Follow-up: ../progress.md
- Evidence: ../evidence.md — test_user_cannot_read_or_append_foreign_conversation

