# Progress — s0-02-ui-chat

| Krok | Status | Data | Notatka |
|---|---|---|---|
| Plan-review | Done | 2026-11-29 | Revise → F-01…F-13 w `reviews/review-decisions.md` (F-06 Fix differently) |
| P-1 scaffold + zależności | Done | 2026-11-29 | wersje z rejestru (`npm view --before` błędny), 0 paczek < 14 dni |
| P-2 TDD | Done | 2026-11-29 | czerwone → 17 passed |
| P-3 implementacja | Done | 2026-11-29 | sse.ts, api.ts, App.tsx (remount przez `key`), styles.css |
| P-4 weryfikacja | Done | 2026-11-29 | evidence.md; bez testu w prawdziwej przeglądarce |
| P-5 CI | Done | 2026-11-29 | job `ui` w ci.yml |
| P-6 docs | Done | 2026-11-29 | installation, usage, development, testing-strategy (R-14), README |
| P-7 review → commit → push → CI | Done | 2026-11-29 | implementation-review: R-01…R-12 poprawione (24 testy UI); commit + push na `rebuild/bank-voicebot`, CI — patrz evidence / handoff |

## Stan na wstrzymanie prac (2026-11-29, decyzja koordynatora: koszty)

- MIG-06 i SH-12 domknięte do bezpiecznego punktu; S0 walking skeleton działa end-to-end
  (UI → bot-core → FakeKnowledgeClient) lokalnie i w CI.
- Otwarte bez blokowania: ręczny przegląd UI w przeglądarce (W-5), akceptacja diagramów (W-1),
  oceny ryzyk (W-2), licencja (W-3), aktualizacja Archify (W-4) — `docs/roadmap.md` „Czeka na właściciela”.
- Następne zadania po wznowieniu: S1 (CORE-02 klasyfikator LLM na CORE-04/CORE-16, MB-01, CORE-06 jeden flow).
- Ta zmiana pozostaje w `changes/` do archiwizacji po wznowieniu (brak kanbana review).
