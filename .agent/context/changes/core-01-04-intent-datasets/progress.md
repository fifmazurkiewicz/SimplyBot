# Postęp — core-01-04-intent-datasets

Kanoniczny zapis statusu. Plan/evidence/reviews przeniesione z datasets/.

| Krok | Status | Dowód |
|---|---|---|
| Rebase na rebuild/bank-voicebot | Done | 89dd656; dataset po rebase 362b37d |
| Plan i walidacja planu | Done | plan.md; reviews/plan-review.md |
| Routing/persona/scenariusze | Done | ADR 0001, D-28/79/80/84/85 |
| Kontekst lifecycle | Done | ten katalog zastępuje datasets/{plan,progress,evidence,reviews} |
| Root dev/test/lint | Done | 11 pytest PASS, ruff/format/mypy PASS, 150/15/0 |
| Niezależny review | Done | approve po poprawkach REV-004/005 |
| Commit | Done | commit zawierający ten zapis w historii feat/intent-datasets; bez push/merge |

Graft check ponowiony po eskalacji: Permission denied, runtime niedostępny.
Użyto focused rg i dokumentacji. Bez instalacji ani deep build.
Poprzedni pakiet miał 150 rekordów, 8 testów CLI PASS i approve po poprawkach;
historia wyników i review zachowana w evidence.md i reviews/.

Pozostałe pytania: Q-DS-01/03/04/05/06/07/08 z rekomendacjami w docs/intents.md;
Q-DS-02 zamknięte D-84 i usunięte z otwartej listy. Etykiety korpusu bez zmian,
8 policy_pending pozostaje poza końcowym accuracy do akceptacji Q-DS-07.
Chronione vision/roadmap/open-questions/services bez zmian. Oceny ryzyk w nowej
strategii są szkicem; nie obniżono test depth. Brak rozmów z botem/realnym Raggerem.
