# Dyspozycje review — datasety

Źródło: [implementation-review.md](implementation-review.md). Bez Skip i bez zmian zakresu.

## REV-001 — Tagi ASR w INT-004/005/006

- Finding: implementation-review.md, REV-001.
- Severity: medium.
- Impact: poprawność anotacji i przyszłej ewaluacji.
- Decision: Fix now.
- Owner: agent implementujący datasety.
- Rationale: Błędne tagi zafałszowałyby ocenę odporności na ASR.
- Status: verified.
- Follow-up: Przeniesiono tagi na faktyczne perturbacje; INT-004 colloquial, INT-005 asr_joined, INT-006 asr_truncated.
- Evidence: [evidence.md](../evidence.md), ponowna walidacja i niezależne rereview.

## REV-002 — Otwarta etykieta niejednoznacznej blokady

- Finding: implementation-review.md, REV-002.
- Severity: medium.
- Impact: poprawność anotacji i przyszłej ewaluacji.
- Decision: Fix now.
- Owner: agent implementujący datasety.
- Rationale: Wymóg dopytania nie przesądza etykiety; Q-DS-04 pozostaje otwarte.
- Status: verified.
- Follow-up: INT-136 zastąpiono nieczytelną wypowiedzią; wycofano gold unclear dla „Zablokuj kartę”. Scenariusz wymaga dopytania bez narzuconej etykiety.
- Evidence: [evidence.md](../evidence.md), ponowna walidacja i niezależne rereview.

## REV-003 — Robocze mapowanie prób wyłudzenia

- Finding: implementation-review.md, REV-003.
- Severity: low.
- Impact: poprawność anotacji i przyszłej ewaluacji.
- Decision: Fix now.
- Owner: agent implementujący datasety.
- Rationale: Końcowe accuracy nie może utrwalać niezatwierdzonej polityki etykiet.
- Status: verified.
- Follow-up: Osiem rekordów abuse oznaczono policy_pending; README wymaga osobnej oceny odmowy i wyłączenia z końcowego accuracy do Q-DS-07.
- Evidence: [evidence.md](../evidence.md), ponowna walidacja i niezależne rereview.
