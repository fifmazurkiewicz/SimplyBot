# CORE-08 progress
2026-11-29 — specyfikacja i plan: zaakceptowane przez koordynatora.
- Review Claude zabezpieczone w /tmp, zostanie przywrócone w commicie poprawek.
- Scalono zachowania classifier i persona-flow: timeouty, flow, persony, escalation_reason.
- Graft niedostępny (Permission denied); dokumentacja i rg.
- Etap 0 weryfikacja w toku. Pierwsze uruchomienie: 203 pass, 2 fail — TODO routera i test offline oczekujący starego domyślnego stuba. Naprawiane w etapach 0/1.

Etap 0/1 zakończony: 205 testów + 30 subtestów, ruff naprawiony. Commit/push 8492f2e.
Etap 2: czerwony test — brak bot_core.answer; implementacja generatora, nazwany tool, lokalny profil, cytaty i Q-48. Weryfikacja w toku.

Etap 2 zakończony: 216 pass + 30 subtestów, mypy 68 plików OK; generator w aplikacji i CLI. Etap 3: dwa czerwone testy REV-01/02 odtworzyły oba błędy.
