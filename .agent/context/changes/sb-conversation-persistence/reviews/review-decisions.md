# Review decisions

## REV-001 — callback może wskrzesić usuniętą rozmowę

- Finding: `implementation-review.md#rev-001`
- Severity: high
- Impact: privacy/correctness
- Decision: Fix now
- Owner: implementation agent
- Rationale: delete/retencja RODO musi być nieodwracalna przez trwającą turę.
- Status: verified
- Follow-up: odłączenie callbacków + identity guard w `_save`.
- Evidence: `evidence.md` — test mutacji po delete.

## REV-002 — Gemini Live zapisuje PII przed redakcją

- Finding: `implementation-review.md#rev-002`
- Severity: high
- Impact: privacy
- Decision: Fix now
- Owner: implementation agent
- Rationale: trwały magazyn przyjmuje wyłącznie transkrypt po redakcji.
- Status: verified
- Follow-up: `redact()` na obu rolach endpointu transcript.
- Evidence: `evidence.md` — test SQLite po restarcie.

## REV-003 — brak okresowego purge

- Finding: `implementation-review.md#rev-003`
- Severity: high
- Impact: privacy/operations
- Decision: Fix now
- Owner: implementation agent
- Rationale: startup i lazy nie egzekwują TTL w bezczynnym procesie.
- Status: verified
- Follow-up: godzinne zadanie lifespan, anulowane przy shutdown.
- Evidence: `evidence.md` — test cyklu bez requestu.

## REV-004 — cache nie synchronizuje kilku workerów

- Finding: `implementation-review.md#rev-004`
- Severity: medium
- Impact: operations
- Decision: Fix differently
- Owner: implementation agent
- Rationale: wymaganie dotyczy restartu; zachowujemy istniejący kontrakt jednego workera
  zamiast rozszerzać zakres o koordynację wielu procesów.
- Status: verified
- Follow-up: jawna dokumentacja jednego workera i korekta planu.
- Evidence: `docs/installation.md`, `docs/api-reference.md`.

## REV-005 — połączenie SQLite nie jest zamykane

- Finding: `implementation-review.md#rev-005`
- Severity: low
- Impact: operations
- Decision: Fix now
- Owner: implementation agent
- Rationale: reload/shutdown nie może zostawiać deskryptora i WAL locka.
- Status: verified
- Follow-up: `store.close()` w `lifespan.finally`.
- Evidence: kod lifespan i pełne testy.
