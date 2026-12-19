# Review decisions — SB-sentry-usuniecie

## REV-001 — kolizja numeru D-117

- Finding: `implementation-review.md` H-1
- Severity: high
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: D-117 na `origin/main` to granica Raggera; Sentry dostaje D-119.
- Status: verified
- Follow-up: `docs/vision.md` D-119
- Evidence: rebase na `b70b7e5`, konflikt `docs/vision.md` rozwiązany
- Re-evaluation trigger: n/d

## REV-002 — gałąź za origin/main

- Finding: `implementation-review.md` H-2
- Severity: high
- Impact: plan fidelity
- Decision: Fix now
- Owner: cursor
- Rationale: karta ma iść od aktualnego `origin/main`.
- Status: verified
- Follow-up: rebase
- Evidence: `git merge-base HEAD origin/main` = `b70b7e5`
- Re-evaluation trigger: n/d

## REV-003 — test docs bez ADR 0001

- Finding: `implementation-review.md` M-1
- Severity: medium
- Impact: correctness
- Decision: Fix now
- Owner: cursor
- Rationale: ADR 0001 to bieżąca dokumentacja produktu.
- Status: verified
- Follow-up: `datasets/tests/test_sentry_removed.py`
- Evidence: test zielony po rebase
- Re-evaluation trigger: n/d

## REV-004 — log bez typu wyjątku

- Finding: `implementation-review.md` L-1
- Severity: low
- Impact: operations
- Decision: Fix differently
- Owner: cursor
- Rationale: karta usuwa Sentry; lokalne warningi wiedzy i mock-banku zostają jak przed zmianą. Nowe `exc_info` to osobna zmiana diagnostyki.
- Status: verified
- Follow-up: brak w tej karcie
- Evidence: `turns.py` nadal loguje `knowledge search failed`
- Re-evaluation trigger: karta SB-observability-f3

## REV-005 — brak testu caplog

- Finding: `implementation-review.md` L-2
- Severity: low
- Impact: correctness
- Decision: Fix differently
- Owner: cursor
- Rationale: istniejące testy tury i niedostępnego Raggera pilnują, że rozmowa kończy się odpowiedzią; nowy test braku SDK pilnuje usunięcia.
- Status: verified
- Follow-up: brak
- Evidence: pytest 900 passed
- Re-evaluation trigger: regresja komunikatu technicznego
