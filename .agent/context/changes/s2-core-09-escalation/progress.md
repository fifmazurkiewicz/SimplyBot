# Progress — s2-core-09-escalation

- **Status:** done — independent-review Fix now REV-01…09; second-pass APPROVE
- **Branch:** `feat/s2-escalation`
- **Worktree:** `/Users/Filip/dev/SimplyBot/.worktrees/cursor`
- Spec/plan/poprawki review: **zaakceptowane przez koordynatora**

## Log

| When | What |
|---|---|
| 2026-11-29 | Branch z `origin/feat/s1-persona-flow`. Graft: Permission denied → rg. Frame/decisions/plan: **zaakceptowane przez koordynatora**. |
| 2026-11-29 | TDD: `test_escalation.py`; `escalation/*`; hook `turns.py`; GET `/v1/escalations`; PII. |
| 2026-11-29 | 128→130 pytest; deliberate fraud RED→GREEN; ruff/mypy OK. |
| 2026-11-29 | Implementation-review REVISE → Fix now REV-001…005 → re-review **APPROVE**. Roadmap CORE-09 Done; kanban. |
| 2026-11-29 | Commit `b027570`; draft PR #6 → main; CI run 46294580375: Python/UI/Gitleaks **pass**. |
| 2026-11-29 | Independent-review skopiowany → `reviews/independent-review.md`. Dyspozycje REV-01…09 Fix now (**zaakceptowane przez koordynatora**). |
| 2026-11-29 | Fix: monotonic `ended` + idempotent `escalate`+lock; `caller_anger` w `docs/intents.md`; PII; martwy create; testy race/reset/peek/redact; roadmap In progress; kanban. |

## Zadanie dla codexa (CORE-02 / klasyfikator) — REV-02

**Bez edycji `classifier.py` w tej zmianie** (Protocol/`intent: str` już przyjmują etykietę).

Po zmergowaniu / na branchu klasyfikatora OpenRouter:

1. Dodać `caller_anger` do promptu / zamkniętego katalogu etykiet (źródło: `docs/intents.md` § `caller_anger` — granice vs `complaint` / `human_agent`, kryterium false positive).
2. Routing docelowy: `escalation` (zgodnie z katalogiem).
3. Test klasyfikatora: wypowiedzi złości → `caller_anger`; ostra fraza + akcja → **nie** `caller_anger`.
4. Gdy pojawi się confidence: próg dla anger (re-eval REV-03).

## Otwarte

- Emisja `caller_anger` z LLM = zadanie powyżej (codex / CORE-02).
- Auth GET `/v1/escalations` = CORE-14; UI = CORE-12; NER imion = CORE-10.
- protective_lock przy fraud = MB-02.

## Integracja po #12 i #5 (2026-11-29)

- Konflikty cli/main/turns połączone: wspólny budżet kosztów klasyfikacji i odpowiedzi, KnowledgeAnswerer, async klasyfikacja/filler/timeout pozostają; wymagany EscalationStore oraz transcript i monotonic ended zachowane.
- Eskalacja zwraca lokalną route=escalation, bez podwójnego dopisywania wypowiedzi bota; unclear nie przechwytuje dopytania dla wielu intencji. Peek aktywnego flow ma timeout i bezpieczny log bez traceback.
- Brakujący caller_anger dodany do kontraktu/promptu LLM (zamknięto wcześniejsze zadanie CORE-02 w tym dokumencie). Ryzyko błędnej eskalacji high/medium wg docs/intents.md i R-12; brak zmniejszania głębokości.
- 4 czerwone testy nowego kontraktu → 39 zielonych testów klasyfikatora; całość 287 passed +30 subtests, ruff/format/mypy zielone. Realnej trafności semantycznej płatnego modelu nie zmierzono: brak autoryzacji nowego kosztu. Testy fake nie dowodzą trafności modelu.
- Main po #5 CI success (46314592160).

- REV-I02: niezależny review wykrył fałszywą eskalację po dwóch unclear i rozpoznaniu wielu tematów; nowy test RED→GREEN, guard polityki zachowuje D-90. Końcowe 288 passed +30 subtests, lint/format/mypy/build pass. Anger contract sprawdzony w drugim przebiegu rodzica (nie niezależnie).
