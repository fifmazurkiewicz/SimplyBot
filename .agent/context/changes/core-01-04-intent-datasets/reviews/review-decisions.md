# Dyspozycje review — datasety

Źródła: historyczny [implementation-review.md](implementation-review.md) oraz
[implementation-review-alignment.md](implementation-review-alignment.md). Bez Skip.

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

## REV-004 — Kolejność prepare/commit w rekomendacji Q-DS-03

- Finding: implementation-review-alignment.md, runda 1.
- Severity: medium.
- Impact: zgodność przyszłego flow potwierdzeń z ADR §4.
- Decision: Fix now.
- Owner: agent implementujący datasety.
- Rationale: effect z prepare musi poprzedzać pytanie, commit dopiero po zgodzie.
- Status: verified.
- Follow-up: Q-DS-03 i routing fraud: prepare → effect/pytanie → zgoda kolejnej tury → commit przez maszynę stanów → eskalacja.
- Evidence: ../evidence.md; poprawka potwierdzona przez niezależny rereview (approve).

## REV-005 — Fixture FakeKnowledgeClient a surowy router

- Finding: implementation-review-alignment.md, runda 1.
- Severity: low.
- Impact: poprawność przyszłych testów kontraktu wiedzy.
- Decision: Fix now.
- Owner: agent implementujący datasety.
- Rationale: clarify/refuse należą do routera HTTP, port zwraca status SearchResult.
- Status: verified.
- Follow-up: SC-03 i katalog wyjaśniają SearchResult.status=no_evidence w Fake; mapowanie clarify/refuse/0 hitów wyłącznie w adapterze.
- Evidence: ../evidence.md; poprawka potwierdzona przez niezależny rereview (approve).
