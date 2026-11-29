# CORE-08 progress
2026-11-29 — specyfikacja i plan: zaakceptowane przez koordynatora.
- Review Claude zabezpieczone w /tmp, zostanie przywrócone w commicie poprawek.
- Scalono zachowania classifier i persona-flow: timeouty, flow, persony, escalation_reason.
- Graft niedostępny (Permission denied); dokumentacja i rg.
- Etap 0 weryfikacja w toku. Pierwsze uruchomienie: 203 pass, 2 fail — TODO routera i test offline oczekujący starego domyślnego stuba. Naprawiane w etapach 0/1.

Etap 0/1 zakończony: 205 testów + 30 subtestów, ruff naprawiony. Commit/push 8492f2e.
Etap 2: czerwony test — brak bot_core.answer; implementacja generatora, nazwany tool, lokalny profil, cytaty i Q-48. Weryfikacja w toku.

Etap 2 zakończony: 216 pass + 30 subtestów, mypy 68 plików OK; generator w aplikacji i CLI. Etap 3: dwa czerwone testy REV-01/02 odtworzyły oba błędy.

Etap 3 zakończony (cursor, worktree `.worktrees/cursor`, branch lokalny `cursor/s1-answer` → push `feat/s1-answer`):
- Odtworzono czerwone REV-01/02 z worktree codexa; Fix now + CORE-02 Claude REV-01…04.
- PII na wire (`redact_for_search` w OpenRouterClient), drop nadmiarowych slotów, `ProcessSpendBudget`, price margin 1.2.
- conftest: blokada sync + async HTTPTransport.
- Weryfikacja: 221 passed + 30 subtests; ruff check/format; mypy 68 OK; `uv build --all-packages`.
- Roadmapa: CORE-08 Done; CORE-02 uzupełnione o follow-up REV.
- Implementation-review: drugi przebieg tej samej sesji (brak niezależnego agenta) — brak nowych findings poza Skip REV-06/07.
- Push `ae73ebe` → `origin/feat/s1-answer`; draft PR #12; CI run 46302164509 zielony (Gitleaks + Python + UI).
