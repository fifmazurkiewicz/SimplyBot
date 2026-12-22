# Review decisions

## REV-001 — Gałąź za main: po scaleniu 3 testy padały

- Finding: `implementation-review.md#ustalenia`
- Severity: high
- Impact: poprawność
- Decision: Fix now
- Owner: autor zmiany
- Rationale: Scalony origin/main (#280), test przeniesiony na atrapę Decisions.
- Status: verified
- Follow-up: Scalony origin/main (#280), test przeniesiony na atrapę Decisions.
- Evidence: pytest 1160 passed, ruff, mypy (2026-12-22)
- Re-evaluation trigger: —

## REV-002 — „bankomacie” nie rozpoznane jako bankomat

- Finding: `implementation-review.md#ustalenia`
- Severity: high
- Impact: zła opłata dla klienta
- Decision: Fix now
- Owner: autor zmiany
- Rationale: Wzorzec bankoma(t|c) + przypadki w test_decisions_classifier.py.
- Status: verified
- Follow-up: Wzorzec bankoma(t|c) + przypadki w test_decisions_classifier.py.
- Evidence: pytest 1160 passed, ruff, mypy (2026-12-22)
- Re-evaluation trigger: —

## REV-003 — Pierwotne pytanie wygrywało z nową czynnością

- Finding: `implementation-review.md#ustalenia`
- Severity: medium
- Impact: poprawność dialogu
- Decision: Fix now
- Owner: autor zmiany
- Rationale: Bieżąca wypowiedź ma pierwszeństwo; test całej tury.
- Status: verified
- Follow-up: Bieżąca wypowiedź ma pierwszeństwo; test całej tury.
- Evidence: pytest 1160 passed, ruff, mypy (2026-12-22)
- Re-evaluation trigger: —

## REV-004 — Niepewna krótka odpowiedź o logowaniu gubiła wątek

- Finding: `implementation-review.md#ustalenia`
- Severity: medium
- Impact: dialog
- Decision: Fix differently
- Owner: autor zmiany
- Rationale: Łączenie z oczekującym pytaniem dla login_problem; test całej tury. Zakres zawężony do logowania, jedynego dopytania spoza produktów nazwanego w zadaniu.
- Status: verified
- Follow-up: Łączenie z oczekującym pytaniem dla login_problem; test całej tury. Zakres zawężony do logowania, jedynego dopytania spoza produktów nazwanego w zadaniu.
- Evidence: pytest 1160 passed, ruff, mypy (2026-12-22)
- Re-evaluation trigger: —

## REV-005 — Zły klucz / brak środków wyglądał jak niezrozumienie klienta

- Finding: `implementation-review.md#ustalenia`
- Severity: medium
- Impact: operacje
- Decision: Fix now
- Owner: autor zmiany
- Rationale: HTTP 401/402/403 to błąd techniczny z logiem ERROR; test.
- Status: verified
- Follow-up: HTTP 401/402/403 to błąd techniczny z logiem ERROR; test.
- Evidence: pytest 1160 passed, ruff, mypy (2026-12-22)
- Re-evaluation trigger: —

## REV-006 — Eval liczył błędną decyzję jako trafienie unclear

- Finding: `implementation-review.md#ustalenia`
- Severity: medium
- Impact: wiarygodność pomiaru
- Decision: Fix now
- Owner: autor zmiany
- Rationale: confidence 0 i brak kosztu = błąd wiersza (bez osobnego testu).
- Status: verified
- Follow-up: confidence 0 i brak kosztu = błąd wiersza (bez osobnego testu).
- Evidence: pytest 1160 passed, ruff, mypy (2026-12-22)
- Re-evaluation trigger: —

## REV-007 — Zbyt szeroki wzorzec czynności opłaty

- Finding: `implementation-review.md#ustalenia`
- Severity: medium
- Impact: poprawność
- Decision: Fix now
- Owner: autor zmiany
- Rationale: Wpłata, zlecenie, zamknięcie konta itd. nie są „prowadzeniem konta”; usunięte „za za”; testy.
- Status: verified
- Follow-up: Wpłata, zlecenie, zamknięcie konta itd. nie są „prowadzeniem konta”; usunięte „za za”; testy.
- Evidence: pytest 1160 passed, ruff, mypy (2026-12-22)
- Re-evaluation trigger: —
